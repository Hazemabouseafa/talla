import re
import unicodedata
from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from .models import Entry, Pack, Profile, Chat, Event, Deal
from . import moderation


def balance(p):
    return p.ledger.aggregate(total=Sum("delta"))["total"] or 0


def connected(d):
    return Entry.objects.filter(brand=d.campaign.brand, creator=d.creator).exists()


def contact(text):
    text = unicodedata.normalize("NFKC", text).lower()
    return bool(
        re.search(
            r"@|https?[:/]|www\.|(?:wa|t)\.me|(?:instagram|facebook|tiktok|snapchat|telegram)\s*[.:/]|[a-z0-9-]+\.(?:com|net|org|cc|eg|io)\b",
            text,
        )
        or re.search(r"(?:\d[\W_]*){7}", text)
    )


@transaction.atomic
def welcome(p, cfg):
    key = f"welcome:{p.pk}"
    if p.verified and cfg.welcome and not Entry.objects.filter(key=key).exists():
        locked = Profile.objects.select_for_update().get(pk=p.pk)
        if locked.verified:
            Entry.objects.get_or_create(
                key=key,
                defaults=dict(brand=p, delta=cfg.welcome, reason="هدية التوثيق"),
            )


def expire():
    overdue = Deal.objects.filter(status=7, until__lte=timezone.now())
    if overdue.exists():
        with transaction.atomic():
            for x in overdue.select_for_update().order_by("pk"):
                x.status = 5
                x.save(update_fields=["status"])
                for target in (x.creator, x.campaign.brand):
                    Event.objects.create(
                        target=target,
                        kind="notice",
                        title="انتهت مهلة فتح التواصل • " + x.campaign.title,
                    )


@transaction.atomic
def unlock(r, p, pk):
    x = get_object_or_404(Deal.objects.select_for_update(), pk=pk, campaign__brand=p)
    brand = Profile.objects.select_for_update().get(pk=p.pk)
    if x.status == 3:
        return redirect(r.path)
    if (
        x.status != 7
        or not x.until
        or x.until <= timezone.now()
        or brand.state != "active"
        or x.creator.state != "active"
        or not brand.phone
        or not x.creator.phone
        or x.campaign.state != "published"
        or x.campaign.delivery < timezone.localdate()
    ):
        messages.error(r, "التعاون غير متاح حاليًا.")
        return redirect(r.path)
    if not connected(x):
        cost = 0 if brand.subscribed else 1
        if cost and r.POST.get("cost") != "1":
            messages.error(r, "راجع تكلفة فتح التواصل.")
            return redirect(r.path)
        if balance(brand) < cost:
            messages.info(r, "اشترِ رصيد تواصل وارجع للطلب بعد تأكيد الدفع.")
            return redirect("/panel/plans/")
        Entry.objects.create(
            brand=brand,
            creator=x.creator,
            actor=r.user,
            delta=-cost,
            reason=f"فتح التواصل • طلب {pk}",
        )
    x.status = 3
    x.save()
    Event.objects.create(
        actor=r.user,
        target=x.creator,
        kind="notice",
        title="تم فتح التواصل • " + x.campaign.title,
    )
    return redirect(r.path)


@transaction.atomic
def chat_action(r, p, pk, manager, cfg):
    x = get_object_or_404(Deal.objects.select_for_update(), pk=pk)
    if manager:
        if "mute" in r.POST:
            x.muted = not x.muted
            x.save(update_fields=["muted"])
        else:
            m = get_object_or_404(Chat, deal=x, pk=r.POST.get("hide"))
            m.hidden = not m.hidden
            m.save(update_fields=["hidden"])
        Event.objects.create(actor=r.user, title=f"إشراف على المحادثة {pk}", kind="log")
    else:
        if (
            not cfg.chatting
            or x.muted
            or x.status in (4, 5)
            or x.completed
            or p not in (x.creator, x.campaign.brand)
            or x.creator.state != "active"
            or x.campaign.brand.state != "active"
        ):
            raise PermissionDenied
        body = r.POST.get("chat", "").strip()
        if not 0 < len(body) <= 1000:
            messages.error(r, "اكتب رسالة من ١ إلى ١٠٠٠ حرف.")
        elif (
            cfg.filter_chat
            and x.status != 3
            and not connected(x)
            and moderation.blocked(r, p, x, body, cfg)
        ):
            return redirect(r.path + "#chat")
        else:
            Chat.objects.create(deal=x, sender=p, body=body)
            peer = x.creator if p == x.campaign.brand else x.campaign.brand
            Event.objects.create(
                actor=r.user,
                target=peer,
                kind="notice",
                title="رسالة جديدة • " + x.campaign.title,
                message=f"افتح المحادثات • طلب {pk}",
            )
    return redirect(r.path + "#chat")


class PackForm(forms.ModelForm):
    class Meta:
        model = Pack
        fields = ["units", "price", "enabled", "code", "end"]
        widgets = {"end": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


@transaction.atomic
def manage(r, brands):
    if "adjust" in r.POST:
        p = get_object_or_404(brands.select_for_update(), pk=r.POST.get("brand"))
        reason = r.POST.get("reason", "").strip()[:180]
        try:
            n = forms.IntegerField(min_value=-100000, max_value=100000).clean(
                r.POST.get("delta")
            )
        except forms.ValidationError:
            n = 0
        if not reason or not n or balance(p) + n < 0:
            messages.error(r, "راجع السبب والعدد والرصيد المتاح.")
        else:
            Entry.objects.create(brand=p, actor=r.user, delta=n, reason=reason)
            Event.objects.create(
                actor=r.user,
                target=p,
                title=f"تعديل رصيد التواصل {n:+}",
                message=reason,
                kind="notice",
            )
            messages.success(r, "تم تعديل الرصيد.")
    else:
        pack = (
            get_object_or_404(Pack, pk=r.POST["pack"]) if r.POST.get("pack") else None
        )
        form = PackForm(r.POST, instance=pack)
        if form.is_valid():
            item = form.save()
            Event.objects.create(
                actor=r.user,
                title=f"تعديل باقة {item.pk} • {item.units} مقابل {item.price}",
                kind="log",
            )
            messages.success(r, "اتحفظت الباقة.")
        else:
            messages.error(r, "راجع عدد التواصلات وسعر الباقة.")
    return redirect(r.path)
