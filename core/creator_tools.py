from uuid import uuid4

from django.contrib import messages
from django.core import signing
from django.db import transaction
from django.db.models import Case, Count, Exists, OuterRef, Q, Value, When
from django.shortcuts import redirect

from . import whatsapp
from .models import Clip, Event, Profile, WhatsAppConfig

FILTERS = {
    "photo": "بدون صورة",
    "video": "بدون فيديوهات",
    "neither": "بدون صورة وبدون فيديوهات",
    "both": "عندهم صورة وفيديوهات",
    "social": "بدون سوشيال ميديا",
    "complete": "بروفايل مكتمل",
    "incomplete": "بروفايل غير مكتمل",
    "ready": "مؤهلات للظهور في الرئيسية",
    "featured": "اختيارات الرئيسية",
}
ACTIONS = {
    "notice": "إرسال إشعار داخل الموقع",
    "remind": "تذكير باستكمال البروفايل",
    "wa": "إرسال واتساب عبر ArabyBot",
    "verify": "تفعيل التوثيق",
    "unverify": "إلغاء التوثيق",
    "activate": "تفعيل الحسابات",
    "block": "إيقاف الحسابات",
    "feature": "اختيار للرئيسية",
    "remove": "إزالة من الرئيسية",
}
UPDATES = {
    "verify": dict(verified=True),
    "unverify": dict(verified=False),
    "activate": dict(state="active"),
    "block": dict(state="blocked"),
    "feature": dict(featured=True),
    "remove": dict(featured=False),
}


def progress(qs):
    def points(q):
        return Case(When(q, then=Value(20)), default=Value(0))

    videos = Clip.objects.filter(creator_id=OuterRef("pk"))
    return qs.annotate(
        has_video=Exists(videos), has_visible=Exists(videos.filter(visible=True))
    ).annotate(
        percent=points(~Q(phone="") & ~Q(name=""))
        + points(~Q(photo=""))
        + points(~Q(bio__regex=r"^\s*$"))
        + points(~Q(city__regex=r"^\s*$"))
        + points(Q(has_video=True))
    )


READY = Q(percent=100, has_visible=True, state="active", showcase_ok=True)
CONDITIONS = {
    "photo": Q(photo=""),
    "video": Q(has_video=False),
    "neither": Q(photo="", has_video=False),
    "both": ~Q(photo="") & Q(has_video=True),
    "social": Q(social_links={}),
    "complete": Q(percent=100),
    "incomplete": Q(percent__lt=100),
    "ready": READY,
    "featured": Q(featured=True),
}


def filters(r, qs, context):
    stats = progress(Profile.objects.filter(role="creator")).aggregate(
        total=Count("pk"),
        complete=Count("pk", filter=CONDITIONS["complete"]),
        photo=Count("pk", filter=CONDITIONS["photo"]),
        video=Count("pk", filter=CONDITIONS["video"]),
        unverified=Count("pk", filter=Q(verified=False)),
    )
    context.update(
        creator_stats=stats,
        filters=FILTERS.items(),
        levels=range(0, 101, 20),
        actions=ACTIONS.items(),
    )
    qs = progress(qs)
    if r.GET.get("missing") in CONDITIONS:
        qs = qs.filter(CONDITIONS[r.GET["missing"]])
    if r.GET.get("verified") in ("yes", "no"):
        qs = qs.filter(verified=r.GET["verified"] == "yes")
    if r.GET.get("percent") in ("0", "20", "40", "60", "80", "100"):
        qs = qs.filter(percent=int(r.GET["percent"]))
    return qs


def eligible(qs, action):
    if action == "feature":
        qs = qs.filter(READY)
    if action == "remind":
        qs = qs.filter(percent__lt=100)
    if action in UPDATES:
        qs = qs.exclude(**UPDATES[action])
    return qs


def missing(p):
    return "، ".join(
        label
        for label, ok in [
            ("الاسم ورقم واتساب", p.name and p.phone),
            ("الصورة الشخصية", p.photo),
            ("نبذة عنك", p.bio.strip()),
            ("المحافظة", p.city.strip()),
            ("فيديو من شغلك", p.has_video),
        ]
        if not ok
    )


def expand(value, p):
    return value.replace(
        "{name}", p.name.split()[0] if p.name.strip() else "يا موهبة"
    ).replace("{missing}", missing(p))


def notice(data, p):
    return Event(
        target=p,
        title=expand(data["title"], p)[:255],
        message=expand(data["body"], p)[:1500],
        kind="notice",
    )


def signature(rows):
    return whatsapp.fingerprint(
        str(
            [
                (p.pk, p.state, p.verified, p.featured, p.percent, p.name, missing(p))
                for p in rows
            ]
        )
    )


@transaction.atomic
def bulk(r, qs, show):
    def error(text):
        messages.error(r, text)
        return redirect(r.get_full_path())

    if "approval" in r.POST:
        try:
            data = signing.loads(r.POST["approval"], salt="creator-tools", max_age=600)
        except signing.BadSignature:
            return error("المعاينة انتهت. اختار الحسابات من جديد.")
        if data["admin"] != r.user.pk or r.POST.get("confirm") != "yes":
            return error("راجع الاختيار وأكد العملية.")
        action = data["action"]
        rows = list(
            eligible(qs.filter(pk__in=data["ids"]), action)
            .select_for_update()
            .order_by("pk")
        )
        if signature(rows) != data["signature"]:
            return error("النتائج اتغيرت. راجع الحسابات قبل التنفيذ.")
        if action == "wa":
            whatsapp.enqueue(r, data["token"])
            return redirect(r.get_full_path())
        log, created = Event.objects.get_or_create(
            batch_key=data["batch"],
            defaults=dict(
                actor=r.user,
                title=f"{ACTIONS[action]} • {len(rows)}",
                message=", ".join(str(p.pk) for p in rows),
            ),
        )
        if not created:
            return error("الطلب ده اتنفّذ قبل كده.")
        if action in UPDATES:
            Profile.objects.filter(pk__in=data["ids"]).update(**UPDATES[action])
        if action in ("remind", "notice", "activate"):
            events = [notice(data, p) for p in rows]
            for item in events:
                item.actor = r.user
            Event.objects.bulk_create(events)
        messages.success(r, f"تم تنفيذ الإجراء على {len(rows)} حساب.")
        return redirect(r.get_full_path())

    action = r.POST.get("bulk_action")
    if action not in ACTIONS:
        return error("اختار إجراء.")
    selected = [
        int(v)
        for v in r.POST.getlist("creator_selection")
        if v.isdecimal() and len(v) < 19
    ]
    source = qs if r.POST.get("all_results") == "yes" else qs.filter(pk__in=selected)
    rows = list(eligible(source, action).order_by("pk"))
    if not rows:
        return error("مفيش حسابات محددة ينطبق عليها الإجراء.")
    ids = [p.pk for p in rows]
    data = dict(
        admin=r.user.pk,
        action=action,
        ids=ids,
        signature=signature(rows),
        batch=uuid4().hex,
    )
    sample = ""
    targets = rows
    if action == "wa":
        cfg = WhatsAppConfig.objects.filter(pk=1, enabled=True).first()
        if not cfg or not cfg.sealed:
            return error("فعّل الربط من واتساب · ArabyBot الأول.")
        form = whatsapp.Broadcast({**r.POST.dict(), "audience": "creator"})
        if not form.is_valid():
            return error("راجع اسم القالب أو نص رسالة واتساب.")
        targets = whatsapp.recipients("creator", ids)
        if not targets:
            return error("مفيش أرقام نشطة وافقت على رسائل الإدارة ضمن الاختيار.")
        body = form.cleaned_data
        body["profile_link"] = True
        sample = whatsapp.content(body, targets[0])
        data["token"] = signing.dumps(
            dict(
                admin=r.user.pk,
                data=body,
                selection=ids,
                batch=data["batch"],
                digest=whatsapp.digest(targets),
                sender=cfg.sender,
            ),
            salt="wa-preview",
            compress=True,
        )
    if action in ("notice", "remind", "activate"):
        if action == "activate":
            title, body = (
                "تم تفعيل حسابك على طلّة",
                "تقدري دلوقتي تقدّمي على الحملات وتستقبلي دعوات البراندات.",
            )
        elif action == "remind":
            title, body = (
                "كمّلي بروفايلك على طلّة",
                "أهلًا {name}، ناقصك {missing}. كمّلي بياناتك عشان البراندات تشوف شغلك.",
            )
        else:
            title, body = (
                r.POST.get("title", "").strip(),
                r.POST.get("body", "").strip(),
            )
        if not title or not body or len(title) > 180 or len(body) > 1300:
            return error("اكتب عنوان ورسالة للإشعار في حدود ١٣٠٠ حرف.")
        data.update(title=title, body=body)
        sample = notice(data, targets[0])
    return show(
        confirmation=signing.dumps(data, salt="creator-tools", compress=True),
        selected_count=source.count(),
        target_count=len(targets),
        targets=targets[:12],
        operation=ACTIONS[action],
        action=action,
        sample=sample,
    )
