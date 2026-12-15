import base64
import hmac
import json
from datetime import timedelta
from uuid import uuid4
from urllib.parse import quote

import requests
from cryptography.fernet import Fernet, InvalidToken
from django import forms
from django.conf import settings
from django.contrib import messages
from django.core import signing
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone

from .models import Event, Profile, WhatsAppConfig, WhatsAppJob

BASE = "https://app.arabybot.com/api/v1"
AUDIENCES = {"all": "كل الحسابات", "creator": "صانعات المحتوى", "brand": "البراندات"}
STATES = {
    "pending": "في الانتظار",
    "sending": "جاري الإرسال",
    "queued": "في طابور عربي بوت",
    "accepted": "قبلها واتساب",
    "sent": "تم الإرسال",
    "delivered": "وصلت",
    "read": "اتقرت",
    "failed": "فشلت",
    "skipped": "تم التخطي",
    "cancelled": "ملغاة",
    "uncertain": "غير مؤكدة",
}


def vault():
    key = hmac.digest(settings.SECRET_KEY.encode(), b"talla/arabybot/v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def fingerprint(value):
    return hmac.digest(settings.SECRET_KEY.encode(), value.encode(), "sha256").hex()


def api(cfg, path, data=None):
    try:
        key = vault().decrypt(bytes(cfg.sealed)).decode()
        response = requests.request(
            "GET" if data is None else "POST",
            BASE + path,
            headers={"Authorization": "Bearer " + key},
            json=data,
            timeout=(4, 12),
            allow_redirects=False,
        )
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError
        if not response.ok or result.get("success") is False:
            result["error_code"] = str(
                result.get("error_code") or f"HTTP_{response.status_code}"
            )[:80]
        return result
    except InvalidToken:
        return {"error_code": "INVALID_KEY"}
    except (requests.RequestException, ValueError):
        return {"error_code": "NETWORK"}


class ConfigForm(forms.ModelForm):
    secret = forms.RegexField(
        regex=r"^[!-~]+$",
        required=False,
        max_length=600,
        label="مفتاح ArabyBot API",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="سيبه فاضي للاحتفاظ بالمفتاح المحفوظ.",
    )

    class Meta:
        model = WhatsAppConfig
        fields = (
            "secret",
            "sender",
            "enabled",
            "automatic",
            "template",
            "language",
            "variables",
        )
        widgets = {"variables": forms.Textarea(attrs={"rows": 3})}

    def clean(self):
        d = super().clean()
        if d.get("enabled") and not (self.instance.sealed or d.get("secret")):
            self.add_error("secret", "أدخل المفتاح الأول.")
        if d.get("automatic") and not d.get("template"):
            self.add_error("template", "اكتب اسم قالب الدعوة المعتمد.")
        return d


class Broadcast(forms.Form):
    audience = forms.ChoiceField(choices=list(AUDIENCES.items()), label="المستلمين")
    mode = forms.ChoiceField(
        choices=[("template", "قالب معتمد"), ("text", "نص حر خلال نافذة ٢٤ ساعة فقط")],
        label="نوع الرسالة",
    )
    template = forms.CharField(
        required=False, max_length=160, label="اسم القالب المعتمد"
    )
    language = forms.CharField(
        required=False, max_length=15, initial="ar", label="لغة القالب"
    )
    body = forms.CharField(
        required=False,
        max_length=4096,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="متغيّرات القالب بالترتيب، كل قيمة في سطر، أو نص الرسالة الحرة",
    )

    def clean(self):
        d = super().clean()
        if d.get("mode") == "template" and not d.get("template"):
            self.add_error("template", "اسم القالب مطلوب.")
        if d.get("mode") == "text" and not d.get("body"):
            self.add_error("body", "اكتب الرسالة.")
        return d


def content(data, p, deal=None):
    link = "https://" + settings.HOST + "/panel/" + (f"deal/{deal.pk}/" if deal else "")
    if data.get("profile_link"):
        link += "profile/"

    def expand(value):
        return value.replace("{link}", link).replace(
            "{name}", p.name.split()[0] if p.name.strip() else "أهلًا"
        )

    if data["mode"] == "text":
        return {"text": expand(data["body"])}
    payload = {"template": data["template"], "language": data["language"] or "ar"}
    if data["body"].strip():
        payload["variables"] = [
            expand(line.strip()) for line in data["body"].splitlines()
        ]
    return payload


def invite(deal):
    cfg = WhatsAppConfig.objects.filter(pk=1, enabled=True, automatic=True).first()
    p = deal.creator
    if not (
        cfg
        and cfg.sealed
        and cfg.template
        and p.wa_invites
        and p.phone
        and p.state == "active"
        and deal.campaign.direct
    ):
        return
    data = dict(
        mode="template",
        template=cfg.template,
        language=cfg.language,
        body=cfg.variables,
    )
    ref = "talla-invite-" + str(deal.pk)
    WhatsAppJob.objects.get_or_create(
        deal=deal,
        defaults=dict(
            reference=ref,
            batch=ref,
            audience="invite",
            recipient=p,
            destination=fingerprint(p.phone),
            content=content(data, p, deal),
        ),
    )


def recipients(group, selection=None):
    rows = (
        Profile.objects.filter(state="active", wa_updates=True)
        .exclude(phone="")
        .order_by("phone", "pk")
    )
    if selection is not None:
        rows = rows.filter(pk__in=selection)
    if group != "all":
        rows = rows.filter(role=group)
    return list(rows.distinct("phone"))


def digest(rows):
    return fingerprint(json.dumps([(p.pk, p.phone, p.name) for p in rows]))


@transaction.atomic
def enqueue(r, token):
    try:
        preview = signing.loads(token, salt="wa-preview", max_age=600)
    except signing.BadSignature:
        messages.error(r, "انتهت المعاينة. اعمل معاينة جديدة.")
        return
    cfg = WhatsAppConfig.objects.select_for_update().get(pk=1)
    data = preview["data"]
    batch = preview["batch"]
    if (
        preview["admin"] != r.user.pk
        or not cfg.enabled
        or not cfg.sealed
        or preview["sender"] != cfg.sender
    ):
        messages.error(r, "راجع إعدادات الربط واعمل معاينة جديدة.")
        return
    if WhatsAppJob.objects.filter(batch=batch).exists():
        messages.info(r, "الدفعة دي اتسجلت بالفعل.")
        return
    rows = recipients(data["audience"], preview.get("selection"))
    if digest(rows) != preview["digest"]:
        messages.error(r, "قائمة المستلمين اتغيرت. اعمل معاينة جديدة.")
        return
    WhatsAppJob.objects.bulk_create(
        [
            WhatsAppJob(
                reference=f"talla-{batch}-{p.pk}",
                batch=batch,
                recipient=p,
                audience=data["audience"],
                destination=fingerprint(p.phone),
                content=content(data, p),
            )
            for p in rows
        ]
    )
    Event.objects.create(
        actor=r.user,
        kind="log",
        title=f"جدولة واتساب • {AUDIENCES[data['audience']]} • {len(rows)}",
    )
    messages.success(r, f"اتضافت {len(rows)} رسالة لطابور الإرسال.")


def panel(r, show):
    cfg, _ = WhatsAppConfig.objects.get_or_create(pk=1)
    config_form = ConfigForm(instance=cfg)
    form = Broadcast(auto_id="broadcast_%s")
    preview = None
    if r.method == "POST":
        action = r.POST.get("wa_action")
        if action == "save":
            config_form = ConfigForm(r.POST, instance=cfg)
            if config_form.is_valid():
                if config_form.cleaned_data["secret"]:
                    cfg.sealed = vault().encrypt(
                        config_form.cleaned_data["secret"].encode()
                    )
                cfg.save()
                Event.objects.create(
                    actor=r.user, kind="log", title="تعديل إعدادات واتساب"
                )
                messages.success(r, "اتحفظت الإعدادات.")
                return redirect(r.path)
        elif action == "check" and cfg.sealed:
            result = api(cfg, "/me")
            if result.get("error_code"):
                messages.error(r, "تعذر التحقق • " + result["error_code"])
            else:
                messages.success(
                    r, "تم الاتصال بعربي بوت. الاختبار ده ما بعتش أي رسالة."
                )
            return redirect(r.path)
        elif action == "preview":
            form = Broadcast(r.POST, auto_id="broadcast_%s")
            if form.is_valid():
                data = form.cleaned_data
                rows = recipients(data["audience"])
                if not cfg.enabled or not cfg.sealed:
                    form.add_error(None, "فعّل الربط واحفظ المفتاح الأول.")
                elif not rows:
                    form.add_error(
                        None, "مفيش حسابات نشطة موافقة على الرسائل في الفئة دي."
                    )
                else:
                    token = signing.dumps(
                        dict(
                            admin=r.user.pk,
                            data=data,
                            batch=uuid4().hex,
                            digest=digest(rows),
                            sender=cfg.sender,
                        ),
                        salt="wa-preview",
                        compress=True,
                    )
                    preview = dict(
                        token=token,
                        count=len(rows),
                        audience=AUDIENCES[data["audience"]],
                        sample=content(data, rows[0]),
                    )
        elif action == "send" and r.POST.get("confirm") == "yes":
            enqueue(r, r.POST.get("preview", ""))
            return redirect(r.path)
        elif action == "cancel":
            n = WhatsAppJob.objects.filter(
                batch=r.POST.get("batch"), status="pending"
            ).update(status="cancelled")
            messages.info(r, f"اتلغت {n} رسالة منتظرة.")
            return redirect(r.path)
        elif action == "refresh" and cfg.sealed:
            job = get_object_or_404(WhatsAppJob, pk=r.POST.get("job"))
            if job.remote_id:
                result = api(cfg, "/messages/" + quote(job.remote_id, safe=""))
                status = result.get("status")
                if status in (
                    "queued",
                    "accepted",
                    "sent",
                    "delivered",
                    "read",
                    "failed",
                ):
                    job.status = status
                    job.error = str(result.get("error_code", ""))[:80]
                    job.save(update_fields=["status", "error"])
                else:
                    messages.error(r, "تعذّر تحديث الحالة.")
            return redirect(r.get_full_path())
    jobs = WhatsAppJob.objects.select_related("recipient").order_by("-pk")
    if r.GET.get("batch"):
        jobs = jobs.filter(batch=r.GET["batch"])
    stats = [
        (STATES.get(item["status"]), item["n"])
        for item in jobs.order_by().values("status").annotate(n=Count("pk"))
    ]
    page = Paginator(jobs, 30).get_page(r.GET.get("logs"))
    for job in page:
        job.label = STATES[job.status]
        job.group = AUDIENCES.get(job.audience, "دعوة مباشرة")
    return show(
        wa_config=config_form,
        wa_form=form,
        linked=bool(cfg.sealed),
        preview=preview,
        jobs=page,
        stats=stats,
    )


@transaction.atomic
def claim():
    cfg = WhatsAppConfig.objects.filter(pk=1, enabled=True).first()
    if not cfg or not cfg.sealed:
        return
    now = timezone.now()
    job = (
        WhatsAppJob.objects.select_for_update(skip_locked=True)
        .filter(status__in=("pending", "sending"), next_run__lte=now)
        .order_by("next_run", "pk")
        .first()
    )
    if not job:
        return
    p = job.recipient
    eligible = (
        p.state == "active" and p.phone and job.destination == fingerprint(p.phone)
    )
    if job.deal_id:
        eligible = (
            eligible
            and cfg.automatic
            and p.wa_invites
            and job.deal.status == 0
            and job.deal.campaign.available
        )
    else:
        eligible = eligible and p.wa_updates and job.audience in ("all", p.role)
    if not eligible:
        job.status = "skipped"
        job.save(update_fields=["status"])
        return False
    job.status = "sending"
    job.attempts += 1
    job.next_run = now + timedelta(minutes=3)
    job.save(update_fields=["status", "attempts", "next_run"])
    return cfg, job, p.phone


def deliver():
    task = claim()
    if not task:
        return task is False
    cfg, job, phone = task
    data = dict(job.content, to=phone, reference=job.reference)
    if cfg.sender:
        data["from"] = cfg.sender
    result = api(
        cfg, "/messages/template" if "template" in data else "/messages/text", data
    )
    code = str(result.get("error_code", ""))[:80]
    remote_id = str(result.get("id") or result.get("message_id") or "")[:200]
    status = result.get("status")
    if code == "UNCERTAIN":
        status = "uncertain"
    elif code in ("TRY_AGAIN", "NETWORK", "HTTP_429", "RATE_LIMIT"):
        status = "pending" if job.attempts < 4 else "uncertain"
    elif code:
        status = "failed"
    elif status not in ("queued", "accepted", "sent", "delivered", "read", "failed"):
        status = "uncertain"
    WhatsAppJob.objects.filter(
        pk=job.pk, status="sending", attempts=job.attempts
    ).update(
        status=status,
        remote_id=remote_id,
        error=code,
        next_run=timezone.now() + timedelta(minutes=job.attempts),
    )
    return True
