from calendar import monthrange
from datetime import timedelta
from . import credits
from . import moderation
from . import whatsapp
from . import creator_tools, landing, showreel
from .models import Pack, Entry, Offer, ChatGuard

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, models, transaction
from django.db.models import Q, Sum
from django.forms import DateInput, modelform_factory
from django.http import (
    FileResponse,
    HttpResponse,
    Http404,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .google import enabled, google_context, owner
from .governorates import GOVERNORATES, GovernorateField, GovernorateFilter
from .phones import PhoneField
from .social import NETWORKS, SocialLink
from .models import (
    CATEGORIES,
    STATES,
    Campaign,
    Clip,
    Deal,
    Event,
    Impression,
    Rating,
    Payment,
    Profile,
    Site,
    User,
)


class Transfer(forms.Form):
    package = forms.TypedChoiceField(coerce=int, choices=[], label="الباقة")
    reference = forms.CharField(max_length=65, label="الرقم المرجعي للتحويل")
    receipt = forms.ImageField(label="صورة الإيصال • PNG أو JPEG حتى ٥ ميجا")

    def clean_receipt(self):
        f = self.cleaned_data["receipt"]
        if f.size > 5 * 1024 * 1024 or f.image.format not in ("JPEG", "PNG"):
            raise forms.ValidationError("اختار صورة PNG أو JPEG بحجم لا يتجاوز ٥ ميجا.")
        return f


def admin(u):
    return bool(owner() and verified_email(u) == owner())


def verified_email(u):
    a = u.socialaccount_set.filter(provider="google").first()
    if a and (
        a.extra_data.get("email_verified") is True
        or a.extra_data.get("verified_email") is True
    ):
        return a.extra_data.get("email", "").lower()
    return ""


@transaction.atomic
def billing(r, p, context):
    code = (
        (r.POST if r.method == "POST" else r.GET).get("code", "").strip().upper()[:30]
    )
    active = Pack.objects.filter(enabled=True).filter(
        Q(end=None) | Q(end__gte=timezone.localdate())
    )
    if code and not active.filter(code=code).exists():
        messages.error(r, "الكود غير متاح أو انتهت مدته.")
    packs = list(active.filter(code__in=["", code]).order_by("-code", "units", "price"))
    plans = {item.pk: item for item in packs}
    form = Transfer(r.POST or None, r.FILES or None)
    form.fields["package"].choices = [(item.pk, item.units) for item in packs]
    if p.role == "brand" and r.method == "POST" and form.is_valid():
        d = form.cleaned_data
        Profile.objects.select_for_update().get(pk=p.pk)
        ref = "".join(d["reference"].split()).upper()
        if (
            Payment.objects.filter(profile=p, reference=ref)
            .exclude(status="rejected")
            .exists()
        ):
            form.add_error("reference", "سجلت نفس الرقم قبل كده.")
        else:
            event(r, "طلب دفع • " + p.name)
            messages.success(r, "وصل الإيصال للإدارة. هتلاقي حالة طلبك في سجل الدفع.")
            Payment.objects.create(
                profile=p,
                months=0,
                credits=plans[d["package"]].units,
                egp=plans[d["package"]].price,
                reference=ref,
                receipt=d["receipt"],
            )
            return redirect("/panel/plans/")
    return render(
        r,
        "dashboard.html",
        dict(
            context,
            code=code,
            transfer=form,
            packs=packs,
            ipa=settings.IPA,
            rows=p.payment_set.order_by("-created"),
        ),
    )


@login_required
@never_cache
def payment_updates(r):
    check(admin(r.user))
    info = Payment.objects.filter(status="pending").aggregate(
        count=models.Count("pk"), last=models.Max("pk")
    )
    return JsonResponse(info)


@login_required
def proof(r, pk):
    q = Payment.objects.all()
    if not admin(r.user):
        q = q.filter(profile__user=r.user).exclude(profile__state="blocked")
    pay = get_object_or_404(q, pk=pk)
    if not pay.receipt:
        raise Http404
    stream = pay.receipt.open()
    ext = "png" if stream.read(4) == b"\x89PNG" else "jpg"
    stream.seek(0)
    response = FileResponse(
        stream,
        as_attachment=r.GET.get("inline") != "1",
        filename=f"receipt-{pk}.{ext}",
        content_type=("image/png" if ext == "png" else "image/jpeg")
        if r.GET.get("inline") == "1"
        else "application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def review(r, pk):
    if not admin(r.user):
        return HttpResponseForbidden()
    accept = r.POST.get("decision") == "approve"
    if accept and r.POST.get("confirmed") != "yes":
        messages.error(r, "أكد استلام المبلغ في الحساب الأول.")
        return redirect("/panel/plans/")
    if not accept and r.POST.get("decision") != "reject":
        return HttpResponseForbidden()
    try:
        with transaction.atomic():
            payment = get_object_or_404(Payment.objects.select_for_update(), pk=pk)
            if payment.status != "pending":
                return redirect("/panel/plans/")
            if accept and payment.credits:
                p = Profile.objects.select_for_update().get(pk=payment.profile_id)
                Entry.objects.create(
                    brand=p,
                    delta=payment.credits,
                    key=f"payment:{pk}",
                    actor=r.user,
                    reason=f"شراء • طلب {pk}",
                )
            elif accept:
                p = Profile.objects.select_for_update().get(pk=payment.profile_id)
                today = timezone.localdate()
                start = max(today, p.expiry or today)
                year, m = divmod(start.month - 1 + payment.months, 12)
                y = start.year + year
                p.expiry = start.replace(
                    year=y, month=m + 1, day=min(start.day, monthrange(y, m + 1)[1])
                )
                p.save()
            payment.status = "approved" if accept else "rejected"
            payment.reason = "" if accept else r.POST.get("reason", "").strip()[:240]
            payment.reviewer = r.user
            payment.reviewed = timezone.now()
            payment.save()
            event(
                r,
                "التحويل " + payment.get_status_display(),
                p if accept else payment.profile,
                message=payment.reason,
            )
        messages.success(
            r, "تم اعتماد الدفعة." if accept else "تم رفض الطلب وإبلاغ صاحب الحساب."
        )
    except IntegrityError:
        messages.error(r, "تعذر التفعيل. راجع إذا كان الرقم المرجعي استخدم قبل كده.")
    return redirect("/panel/plans/")


def site():
    return Site.objects.get_or_create(pk=1)[0]


def event(r, title, target=None, message="", kind=None, audience=""):
    return Event.objects.create(
        actor=r.user,
        title=title[:255],
        target=target,
        message=message,
        kind=kind or ("notice" if target else "log"),
        audience=audience,
    )


def ctx(r):
    return dict(site=site(), google_ready=enabled())


def policy(r, page):
    return render(r, "policy.html", dict(ctx(r), page=page))


@never_cache
def home(r):
    context = ctx(r)
    context.update(
        canonical="https://talla.cc/",
        seo_title="طلّة | صانعات محتوى UGC في مصر",
        description=context["site"].intro,
    )
    return render(r, "home.html", {**context, **landing.context(context["site"])})


def check(ok):
    if not ok:
        raise PermissionDenied


def back(r, url, title, peer=None):
    event(r, title, peer)
    messages.success(r, title)
    return redirect("/panel/" + url)


def actions(p, x, current, cfg):
    if x.status == 7:
        return [5]
    if x.status in (3, 4, 5):
        return []
    own = (p == x.creator) == current.by_creator
    if own and (x.status == 6 or x.campaign.direct):
        return [5]
    options = [5] if own else [3, 4]
    if not own and not x.campaign.direct and x.status < 3:
        options = [i for i in (1, 2) if i > x.status] + options
    if (
        cfg.negotiate
        and (cfg.change_price or cfg.change_delivery or cfg.change_videos)
        and x.offers.count() <= cfg.rounds
    ):
        options.append(6)
    return options


def proposal(r, p, x, current, cfg):
    def value(key, field, original, enabled):
        if not enabled or key not in r.POST:
            return original
        return field.clean(r.POST[key])

    price = value(
        "counter",
        forms.IntegerField(min_value=1, max_value=999999),
        current.price,
        cfg.change_price,
    )
    videos = value(
        "videos",
        forms.IntegerField(min_value=1, max_value=cfg.video_limit),
        current.videos,
        cfg.change_videos,
    )
    delivery = value(
        "delivery",
        forms.DateField(input_formats=["%Y-%m-%d"]),
        current.delivery,
        cfg.change_delivery,
    )
    if delivery < timezone.localdate():
        raise forms.ValidationError("راجع موعد التسليم.")
    if (price, videos, delivery) == (current.price, current.videos, current.delivery):
        raise forms.ValidationError("غيّر بند واحد على الأقل قبل إرسال العرض.")
    return Offer.objects.create(
        deal=x, by_creator=p == x.creator, price=price, videos=videos, delivery=delivery
    )


def unverified_members():
    return Profile.objects.filter(
        verified=False, reserved_email__isnull=True, role__in=["brand", "creator"]
    ).order_by("pk")


def verification_summary(user):
    rows = list(unverified_members().values_list("pk", "role", "state"))
    return {
        "total": len(rows),
        "brands": sum(role == "brand" for _, role, _ in rows),
        "creators": sum(role == "creator" for _, role, _ in rows),
        "inactive": sum(state != "active" for _, _, state in rows),
        "snapshot": signing.dumps(
            [pk for pk, _, _ in rows], salt=f"verify-all:{user.pk}", compress=True
        ),
    }


@login_required
@require_POST
@transaction.atomic
def verify_all(r):
    check(admin(r.user) and r.POST.get("confirm") == "yes")
    try:
        selected = signing.loads(
            r.POST.get("snapshot", ""), salt=f"verify-all:{r.user.pk}", max_age=900
        )
    except signing.BadSignature:
        messages.error(r, "انتهت صلاحية التأكيد. راجع العدد وأعد المحاولة.")
        return redirect("/panel/")
    ids = list(
        unverified_members()
        .filter(pk__in=selected)
        .select_for_update()
        .values_list("pk", flat=True)
    )
    if not ids:
        messages.info(r, "مفيش حسابات جديدة محتاجة توثيق.")
        return redirect("/panel/")
    Profile.objects.filter(pk__in=ids).update(verified=True)
    cfg = site()
    for brand in Profile.objects.filter(pk__in=ids, role="brand"):
        credits.welcome(brand, cfg)
    Event.objects.bulk_create(
        [
            Event(
                actor=r.user,
                target_id=pk,
                kind="notice",
                title="تم توثيق حسابك على طلّة",
                message="الإدارة أضافت شارة التوثيق لبروفايلك.",
            )
            for pk in ids
        ],
        batch_size=500,
    )
    event(r, f"توثيق جماعي • {len(ids)} حساب", message=", ".join(map(str, ids)))
    messages.success(r, f"تم توثيق {len(ids)} حساب من غير تغيير حالة التفعيل.")
    return redirect("/panel/")


@transaction.atomic
def activate_creators(r, filtered):
    check(admin(r.user) and r.POST.get("confirm_activation") == "yes")
    allowed = {"pending"}
    if r.POST.get("include_inactive") == "yes":
        allowed.update(("hidden", "blocked"))
    requested = {}
    for item in r.POST.getlist("creator_selection"):
        status, _, number = item.partition(":")
        if (
            status in allowed
            and number.isascii()
            and number.isdigit()
            and len(number) < 19
        ):
            requested[int(number)] = status
    rows = (
        filtered.filter(role="creator", pk__in=requested, state__in=allowed)
        .order_by("pk")
        .select_for_update()
    )
    ids = [
        pk for pk, state in rows.values_list("pk", "state") if requested[pk] == state
    ]
    if ids:
        Profile.objects.filter(pk__in=ids).update(state="active")
        Event.objects.bulk_create(
            [
                Event(
                    actor=r.user,
                    target_id=pk,
                    kind="notice",
                    title="تم تفعيل حسابك على طلّة",
                    message="تقدري دلوقتي تقدّمي على الحملات وتستقبلي دعوات البراندات.",
                )
                for pk in ids
            ]
        )
        event(
            r,
            f"تفعيل جماعي • {len(ids)} حساب",
            message=", ".join(str(pk) for pk in ids),
        )
        messages.success(r, f"تم تفعيل {len(ids)} حساب وإرسال إشعار لكل صانعة محتوى.")
    else:
        messages.info(r, "مفيش حسابات مطابقة محتاجة تفعيل.")
    return redirect(r.get_full_path())


def with_scores(qs):
    return qs.annotate(
        score=models.Avg("ratings__stars"), score_count=models.Count("ratings")
    )


def insights(profile):
    return profile.impressions.aggregate(
        visits=models.Count("id", filter=Q(clip=None)),
        plays=models.Count("id", filter=Q(clip__isnull=False)),
    )


def suggestions(people, campaign):
    if not campaign:
        return []
    matched = (
        people.filter(category=campaign.category, role="creator", state="active")
        .exclude(pk__in=campaign.deal_set.values("creator_id"))
        .filter(Q(price__lte=campaign.price) | Q(price__isnull=True))
    )
    if campaign.city:
        matched = matched.annotate(
            local=models.Case(models.When(city=campaign.city, then=1), default=0)
        )
    return with_scores(matched).order_by(
        *(["-local"] if campaign.city else []),
        models.F("price").asc(nulls_last=True),
        "-verified",
        "pk",
    )[:3]


@login_required
@never_cache
def live_notices(r):
    p = get_object_or_404(Profile, user=r.user)
    check(p.state != "blocked")
    notices = Event.objects.filter(
        Q(target=p) | Q(audience__in=["all", p.role]), closed=False, kind="notice"
    )
    after = r.GET.get("after", "")
    check(after.isdecimal() and len(after) < 19)
    latest = list(notices.filter(pk__gt=int(after)).values("id", "title")[:4])
    return JsonResponse({"notices": latest})


@login_required
@require_POST
def record_play(r, pk):
    viewer = get_object_or_404(Profile, user=r.user, role="brand", state="active")
    clip = get_object_or_404(Clip, pk=pk, visible=True, creator__state="active")
    Impression.objects.get_or_create(
        viewer=viewer, creator=clip.creator, clip=clip, day=timezone.localdate()
    )
    return JsonResponse({"ok": True})


@transaction.atomic
def finish_deal(r, p, pk):
    x = get_object_or_404(Deal.objects.select_for_update(), pk=pk, status=3)
    creator = p == x.creator
    check(creator or p == x.campaign.brand)
    peer = x.campaign.brand if creator else x.creator
    if "finish" in r.POST:
        field = "creator_done" if creator else "brand_done"
        if not getattr(x, field):
            setattr(x, field, True)
            x.save(update_fields=[field])
            event(
                r,
                (
                    "اكتمل التعاون، قيّم التجربة"
                    if x.completed
                    else "الطرف التاني أكد انتهاء التعاون"
                )
                + " • "
                + x.campaign.title,
                peer,
            )
    else:
        check(x.completed and r.POST.get("stars") in list("12345"))
        Rating.objects.get_or_create(
            deal=x,
            author=p,
            defaults={"stars": int(r.POST["stars"]), "recipient": peer},
        )
    return redirect(r.path + "#completion")


@transaction.atomic
def decide(r, p, pk, manager):
    x = get_object_or_404(Deal.objects.select_for_update(), pk=pk)
    d = Campaign.objects.select_for_update().get(pk=x.campaign_id)
    n = int(r.POST.get("status", "-1")) if r.POST.get("status", "").isdigit() else -1
    cfg = site()
    current = x.offers.latest("pk")
    check(
        n in (actions(p, x, current, cfg) if not manager else [4, 5])
        and x.status not in (3, 4, 5)
    )
    if (x.status == 6 or "version" in r.POST) and r.POST.get("version") != str(
        current.pk
    ):
        messages.error(r, "العرض اتغير. راجع آخر نسخة قبل التأكيد.")
        return redirect(r.path)
    if n == 4:
        reason = r.POST.get("reason", "")
        if reason not in cfg.reasons.splitlines():
            messages.error(r, "اختار سبب الرفض من القائمة.")
            return redirect(r.path)
        x.rejected_for = reason
    if n in (3, 6) and (
        d.state != "published"
        or d.brand.state != "active"
        or x.creator.state != "active"
        or not d.brand.phone
        or not x.creator.phone
        or (n == 3 and current.delivery < timezone.localdate())
        or d.deal_set.filter(status__in=[3, 7]).count() >= d.quantity
    ):
        messages.error(r, "التعاون غير متاح حاليًا أو اكتمل العدد.")
        return redirect(r.path)
    if n == 6:
        g = ChatGuard.objects.filter(member=p).first()
        if cfg.filter_chat and g and g.restricted:
            messages.error(
                r, "إرسال العروض المعدّلة موقوف لحسابك. تقدر تتواصل مع الإدارة."
            )
            return redirect(r.path)
        try:
            proposal(r, p, x, current, cfg)
        except forms.ValidationError as exc:
            messages.error(r, exc.messages[0])
            return redirect(r.path)
    if n == 3 and not credits.connected(x):
        n = 7
        x.until = timezone.now() + timedelta(hours=site().hours)
    x.status = n
    x.save()
    msg = d.title + " • " + x.label + (" • " + x.rejected_for if n == 4 else "")
    if manager:
        event(r, msg, x.creator)
    return back(
        r,
        f"deal/{pk}/"
        + (
            "?guide=creator"
            if p == x.creator and r.GET.get("guide") == "creator"
            else "?guide=brand"
            if p == d.brand and r.GET.get("guide") == "brand"
            else ""
        ),
        msg,
        d.brand if p == x.creator or manager else x.creator,
    )


LABELS = dict(
    name="الاسم",
    role="نوع الحساب",
    category="التخصص",
    city="المحافظة",
    bio="نبذة",
    phone="رقم واتساب",
    photo="الصورة",
    experience="مستوى الخبرة",
    state="الحالة",
    expiry="انتهاء الاشتراك",
    price="أجر الفيديو بالجنيه",
    description="تفاصيل المنتج والمحتوى والشروط",
    title="العنوان",
    quantity="عدد صانعات المحتوى",
    delivery="تاريخ التسليم",
    deadline="آخر يوم للتقديم",
    kind="نوع المحتوى",
    video="فيديو MP4 أو WebM بحد أقصى ٢٠٠ ميجا",
    headline="العنوان الرئيسي",
    accent="الجزء الملوّن",
    intro="وصف المنصة",
    registration="السماح بالتسجيل",
    moderation="مراجعة الحملات قبل النشر",
)


def editor(r, model, fields, obj=None, *, default_city="", files=None):
    files = r.FILES if files is None else files
    form = modelform_factory(
        model,
        fields=fields.split(),
        labels=LABELS,
        widgets={
            k: DateInput(format="%Y-%m-%d", attrs={"type": "date"})
            for k in ["delivery", "deadline", "expiry"]
        },
    )
    f = form(r.POST or None, files or None, instance=obj)
    if model is Profile and "city" in f.fields:
        f.fields["city"] = GovernorateField(obj.city if obj else "")
        for key in NETWORKS:
            f.fields[key] = SocialLink(key)
            f.initial[key] = obj.social_links.get(key, "") if obj else ""
    if model is Campaign and "videos" in f.fields:
        if f.is_bound and "videos" not in f.data:
            f.data = f.data.copy()
            f.data["videos"] = obj.videos if obj else 1
        f.fields["videos"].required = True
    if model is Campaign and "city" in f.fields:
        f.fields["city"] = GovernorateField(
            obj.city if obj else default_city, empty="كل المحافظات"
        )
    if "phone" in f.fields:
        f.fields["phone"] = PhoneField(
            region=r.POST.get("phone_region"),
            saved=obj.phone if obj else "",
            required=obj is None or not admin(r.user),
        )
    if "photo" in f.fields:
        if obj and obj.photo:
            f.fields["photo"].help_text = "اختيار صورة جديدة هيستبدل القديمة بعد الحفظ."
        f.fields["photo"].widget = forms.FileInput(
            attrs={"accept": "image/png,image/jpeg,image/webp"}
        )
    if f.is_valid():
        if model in (Profile, Campaign):
            cfg = site()
            keys = (
                ("name", "bio", "city")
                if model is Profile
                else ("title", "description", "kind", "city")
            )
            issues = moderation.public_issues(
                {k: f.cleaned_data.get(k) for k in keys}, cfg
            )
            for k, reason in issues.items():
                f.add_error(
                    k, reason + " — احذف بيانات التواصل أو الكلمات الممنوعة من النص."
                )
            if issues and not admin(r.user):
                source = (
                    "البروفايل"
                    if model is Profile
                    else ("دعوة مباشرة" if "/invite/" in r.path else "حملة")
                )
                moderation.public_attempt(r, cfg, source, next(iter(issues.values())))
        if model is Profile and "instagram" in f.fields:
            links = dict(f.instance.social_links)
            for key in NETWORKS:
                if key in r.POST:
                    if f.cleaned_data[key]:
                        links[key] = f.cleaned_data[key]
                    else:
                        links.pop(key, None)
            f.instance.social_links = links
        for k in ["photo", "video"]:
            if k in files and files[k].size > (
                Clip.MAX_BYTES if k == "video" else 5 * 1024**2
            ):
                f.add_error(
                    k,
                    "حجم الفيديو أكبر من ٢٠٠ ميجا."
                    if k == "video"
                    else "حجم الصورة أكبر من ٥ ميجا.",
                )
        if (
            "photo" in files
            and f.cleaned_data.get("photo")
            and f.cleaned_data["photo"].image.format not in ("PNG", "JPEG", "WEBP")
        ):
            f.add_error("photo", "اختار صورة PNG أو JPEG أو WebP.")
        if "photo" in files and "photo" in f.cleaned_data and "photo" not in f.errors:
            from .operations import compress_photo

            f.instance.photo = compress_photo(files["photo"])
        if "video" in files and model == Clip:
            v = files["video"]
            header = v.read(16)
            v.seek(0)
            if not (
                header[4:8] == b"ftyp"
                if v.name.lower().endswith(".mp4")
                else header.startswith(bytes.fromhex("1a45dfa3"))
            ):
                f.add_error("video", "ملف الفيديو غير صالح.")
        if model == Campaign:
            d = f.instance
            if d.deadline and d.deadline > d.delivery:
                f.add_error("deadline", "آخر يوم للتقديم لازم يكون قبل التسليم.")
            if d.delivery < timezone.localdate() and d.state not in (
                "closed",
                "paused",
            ):
                f.add_error("delivery", "التاريخ فات.")
    return f


@xframe_options_sameorigin
@login_required
def media(r, kind, pk):
    m = admin(r.user)
    p = Profile.objects.filter(user=r.user).first()
    check(m or (p and p.state != "blocked"))
    if kind == "clip":
        clip = get_object_or_404(Clip, pk=pk)
        check(
            m
            or clip.creator == p
            or (clip.visible and clip.creator.state == "active" and p.role == "brand")
        )
        f = clip.video
    elif kind == "profile":
        o = get_object_or_404(Profile, pk=pk)
        check(m or o == p or o.state == "active")
        f = o.photo
    elif kind == "campaign":
        d = get_object_or_404(Campaign, pk=pk)
        check(
            m
            or d.brand == p
            or (not d.direct and d.state == "published")
            or d.deal_set.filter(creator=p).exists()
        )
        f = d.photo
    else:
        raise Http404
    if not f:
        raise Http404
    if kind == "clip":
        from .stream import clip_response

        return clip_response(r, f)
    return FileResponse(
        f.open(),
        content_type={
            "mp4": "video/mp4",
            "webm": "video/webm",
            "png": "image/png",
            "webp": "image/webp",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
        }.get(f.name.split(".")[-1], "application/octet-stream"),
    )


COMMON = [
    ("", "لوحة التحكم", 0),
    ("people", "اكتشف المواهب", 1),
    ("campaigns", "حملاتي", 2),
    ("direct", "الدعوات المرسلة", 3),
    ("applications", "طلبات التقديم", 4),
    ("won", "التعاونات", 5),
    ("profile", "الملف الشخصي", 6),
    ("plans", "رصيد التواصل", 7),
    ("contacts", "جهات اتصالي", 6),
]
CREATOR = [
    COMMON[0],
    ("campaigns", "الحملات المفتوحة", 2),
    ("direct", "الدعوات الواردة", 3),
    ("applications", "تقديماتي", 4),
    *COMMON[5:7],
]
ADMIN = [
    ("", "نظرة عامة", 0),
    ("insights", "التحليلات", 4),
    ("people", "صانعات المحتوى", 6),
    ("brands", "البراندات", 13),
    ("campaigns", "الحملات", 2),
    ("direct", "الدعوات المباشرة", 3),
    ("applications", "طلبات التقديم", 4),
    ("plans", "الباقات والمدفوعات", 7),
    ("reports", "البلاغات", 8),
    ("alerts", "الإشعارات", 3),
    ("storage", "التخزين والنسخ", 7),
    ("settings", "إعدادات الموقع", 12),
    ("google", "تسجيل Google", 6),
    ("history", "سجل النشاط", 4),
]
EXTRA = dict(
    deal="تفاصيل الطلب",
    campaign="تفاصيل الحملة",
    person="ملف الحساب",
    new="حملة جديدة",
    invite="دعوة مباشرة",
    alerts="الإشعارات",
    reports="إبلاغ الإدارة",
    favorites="المفضلات",
    edit="تعديل الحملة",
    addbrand="إضافة براند",
)


@login_required
@never_cache
@sensitive_post_parameters("secret", "code")
def dashboard(r, page="", pk=None):
    manager = admin(r.user)
    p = Profile.objects.filter(user=r.user).first()
    context = ctx(r)
    cfg = context["site"]
    post = r.method == "POST"
    if not manager and not p:
        if (
            not cfg.registration
            and not Profile.objects.filter(
                user__username__startswith="reserved_",
                reserved_email__iexact=verified_email(r.user),
            ).exists()
        ):
            return render(r, "panel.html", dict(ctx(r), locked="التسجيل مغلق مؤقتًا"))
        form = editor(r, Profile, "name role phone")
        form.fields["role"].label = "هتسجّل كبراند ولا صانعة محتوى؟"
        form.fields["role"].required = True
        if not post:
            form.initial["name"] = r.user.get_full_name()
            desired = r.session.get("requested_role")
            if desired in ("brand", "creator"):
                form.initial["role"] = desired
        if form.is_valid():
            new = form.save(commit=False)
            new.user = r.user
            new.state = "pending" if new.role == "creator" else "active"
            # A reserved brand entry is linked only to the matching verified Google address.
            mail = verified_email(r.user)
            reserved = (
                Profile.objects.filter(
                    user__username__startswith="reserved_", reserved_email__iexact=mail
                ).first()
                if mail
                else None
            )
            if reserved:
                reserved.phone = new.phone
                reserved.user = r.user
                reserved.reserved_email = None
                reserved.save()
            else:
                new.save()
            r.session.pop("requested_role", None)
            if not reserved and new.role == "creator":
                r.session["creator_guide"] = "start"
                return back(r, "profile/", "تم إنشاء الحساب")
            from .insights import track

            track(r, "signup", reserved or new)
            r.session["brand_setup"] = (reserved or new).pk
            return back(r, "profile/", "تم إنشاء الحساب")
        return render(r, "panel.html", dict(ctx(r), signup=form))
    if not manager and p.state == "blocked":
        return render(r, "panel.html", dict(ctx(r), locked="الحساب موقوف حاليًا"))
    c = not manager and p.role == "creator"
    b = not manager and not c
    if (
        not page
        and not post
        and b
        and not r.session.get("brand_setup")
        and "discover_category" in r.session
    ):
        return redirect(
            "/panel/people/?category=" + str(r.session.pop("discover_category"))
        )
    nav = (
        ADMIN if manager else CREATOR if c else COMMON + [("favorites", "المفضلات", 5)]
    )
    nav = nav + [("offers", "التفاوض", 3)]
    if manager:
        nav = nav + [
            ("credits", "إدارة الرصيد", 7),
            ("whatsapp", "واتساب · ArabyBot", 3),
            ("landing", "الواجهة الرئيسية", 13),
            ("moderation", "التفاوض والفلتر", 8),
        ]
    titles = {**EXTRA, **{k: t for k, t, i in nav}}
    if c and page == "people":
        messages.info(r, "تصفح حسابات صانعات المحتوى متاح للبراندات.")
        return redirect("/panel/")
    if page not in titles:
        raise Http404
    credits.expire()
    if b:
        credits.welcome(p, cfg)
        context.update(
            balance=credits.balance(p),
            unlocked=set(
                p.ledger.exclude(creator=None).values_list("creator_id", flat=True)
            ),
        )
    people = Profile.objects.filter(role="creator")
    brands = Profile.objects.filter(role="brand")
    camps = Campaign.objects.filter(direct=False).prefetch_related(
        models.Prefetch("brand", queryset=with_scores(Profile.objects.all()))
    )
    deals = Deal.objects.select_related("campaign__brand", "creator")
    if c:
        deals = deals.filter(creator=p)
        camps = camps.filter(state="published", brand__state="active")
    elif b:
        people = people.filter(state="active")
        camps = camps.filter(brand=p)
        deals = deals.filter(campaign__brand=p)
    direct = deals.filter(campaign__direct=True)
    apps = deals.filter(campaign__direct=False)
    won = deals.filter(status=3)
    income = (
        (Payment.objects.filter(status="approved").aggregate(n=Sum("egp"))["n"] or 0)
        if manager and not page
        else 0
    )
    reports = Event.objects.filter(kind="report").select_related("actor__profile")
    payments = Payment.objects.select_related("profile__user").order_by(
        models.Case(models.When(status="pending", then=0), default=1), "-created"
    )
    q = r.GET.get("q", "").strip()
    if manager:
        unread = reports.filter(closed=False).exists()
    else:
        latest = (
            Event.objects.filter(
                Q(target=p) | Q(audience__in=["all", p.role]),
                closed=False,
                kind="notice",
            ).aggregate(n=models.Max("pk"))["n"]
            or 0
        )
        if page == "alerts":
            r.session["read_notice"] = latest
        unread = latest > r.session.get("read_notice", 0)
    context.update(
        manager=manager,
        clear_draft=r.session.pop("clear_draft", ""),
        unread=unread,
        pending_count=payments.filter(status="pending").count() if manager else 0,
        last_request=(
            payments.filter(status="pending").aggregate(top=models.Max("pk"))["top"]
            or 0
        )
        if manager
        else 0,
        profile=p,
        c=c,
        b=b,
        nav=nav,
        page=page,
        title=titles[page],
        cats=CATEGORIES,
        q=q,
        states=STATES,
    )

    if not manager and page in ("", "profile"):
        tasks = [
            ("phone", bool(p.name and p.phone)),
            ("photo", bool(p.photo)),
            ("bio", bool(p.bio.strip())),
        ]
        if c:
            tasks.extend(
                [("city", bool(p.city.strip())), ("portfolio", p.clip_set.exists())]
            )
        context.update(
            completed=sum(done for _, done in tasks),
            total=len(tasks),
            next_field=next((key for key, done in tasks if not done), ""),
        )

    if c:
        context["creator_choice"] = not page and r.GET.get("guide") == "choose"
        context["creator_walk"] = (
            page in ("campaigns", "campaign", "direct", "deal", "applications")
            and r.GET.get("guide") == "creator"
        )
    if b:
        context["brand_choice"] = not page and r.GET.get("guide") == "choose"
        context["brand_follow"] = page in (
            "campaigns",
            "campaign",
            "direct",
            "applications",
            "deal",
        )
        context["brand_walk"] = (
            context["brand_follow"]
            or page in ("people", "person", "new", "invite", "plans")
        ) and r.GET.get("guide") == "brand"

    if not manager and not page and r.GET.get("guide") != "choose":
        context["latest_accepted"] = won.first()

    if not manager:
        context["last_notice"] = latest
    if b and not page:
        context["suggestions"] = suggestions(people, camps.first())
    if c and not page:
        context["insights"] = insights(p)

    def show(**kw):
        return render(r, "dashboard.html", {**context, **kw})

    if page == "insights":
        check(manager)
        from .insights import report

        return show(**report(r))
    if page == "contacts":
        check(b)
        return show(entries=p.ledger.select_related("creator").order_by("-pk"))
    if page == "moderation":
        check(manager)
        return moderation.panel(r, cfg, show)
    if page == "credits":
        check(manager)
        if post:
            return credits.manage(r, brands)
        ledger = Entry.objects.select_related("brand", "creator", "actor").order_by(
            "-pk"
        )
        if q:
            ledger = ledger.filter(
                Q(brand__name__icontains=q)
                | Q(creator__name__icontains=q)
                | Q(reason__icontains=q)
            )
        return show(
            entries=ledger,
            brands=brands.annotate(total=Sum("ledger__delta")),
            packforms=[
                credits.PackForm(instance=item, auto_id=f"pack{item.pk}_%s")
                for item in Pack.objects.order_by("units")
            ]
            + [credits.PackForm()],
        )
    if page == "landing":
        check(manager)
        if post and "curate" in r.POST:
            return showreel.curate(r)
        editor_form = landing.LandingForm(cfg, r.POST if post else None)
        if post and editor_form.is_valid():
            editor_form.save(cfg)
            return back(r, "landing/", "اتحفظت إعدادات الصفحة الرئيسية")
        return show(
            home_form=editor_form, featured=landing.featured(cfg), **showreel.editor(r)
        )
    if page == "whatsapp":
        check(manager)
        return whatsapp.panel(r, show)
    if page == "offers":
        return show(rows=deals.filter(status__in=[6, 7]).order_by("-updated"))
    if page == "google":
        check(manager)
        details = google_context(r)
        if details["google_form"].is_valid():
            details["google_form"].store()
            return back(
                r, "google/", "تم حفظ إعدادات Google. جرّب الدخول من نافذة خاصة."
            )
        return show(**details)
    if not page:
        if manager:
            context["verification"] = verification_summary(r.user)
            total = deals.count()
            good = won.count()
            lost = deals.filter(status__in=[4, 5]).count()
            return show(
                metrics=[
                    ("people", 6, "صانعات المحتوى", people.count()),
                    ("brands", 13, "البراندات", brands.count()),
                    (
                        "campaigns",
                        2,
                        "حملات نشطة",
                        camps.filter(state="published", brand__state="active").count(),
                    ),
                    ("plans", 7, "المحصّل بالجنيه", f"{income:,}"),
                ],
                total=total,
                good=good,
                lost=lost,
                other=total - good - lost,
                angle=round(100 * good / (total or 1)),
                angle2=round(100 * (total - lost) / (total or 1)),
                reviews=people.filter(state="pending")[:3],
                pending=camps.filter(state="pending")[:3],
                tasks=reports.filter(closed=False)[:2],
                dues=payments.filter(status="pending")[:2],
                fresh=apps.filter(status=0)[:2],
                camps=camps[:3],
                people=people[:3],
            )
        count = (
            sum(d.available for d in camps.exclude(deal__creator=p))
            if c
            else camps.filter(state="published").count()
        )
        return show(
            metrics=[
                ("campaigns", 2, "فرص متاحة" if c else "حملات منشورة", count),
                ("direct", 3, "دعوات مباشرة", direct.count()),
                ("applications", 4, "تقديماتي" if c else "طلبات التقديم", apps.count()),
                ("won", 5, "تعاونات مقبولة", won.count()),
            ],
            recent=(direct if c else apps)[:4],
            apps=apps[:3],
            camps=camps[:3],
        )
    if page == "storage":
        check(manager)
        from .operations import storage_report

        return show(storage=storage_report())
    if page in ("people", "favorites", "brands"):
        check(not c and (page != "brands" or manager))
        a = brands if page == "brands" else people
        if page == "favorites":
            check(b)
            a = a.filter(pk__in=p.favorites.all())
        if q:
            a = a.filter(Q(name__icontains=q) | Q(city__icontains=q))
        location = GovernorateFilter(r.GET)
        if location.is_valid() and location.cleaned_data["city"]:
            city = location.cleaned_data["city"]
            match = Q(city__icontains=city)
            for alias in GOVERNORATES[city].split("|"):
                match |= Q(city__iexact=alias)
            match |= Q(city__iexact=city.replace("إ", "ا").replace("أ", "ا"))
            a = a.filter(match)
        elif r.GET.get("city"):
            # Keep previously bookmarked free-text filters working.
            a = a.filter(city__icontains=r.GET["city"])
        for k in ("category", "experience", "state"):
            if r.GET.get(k) and (k != "category" or r.GET[k].isdigit()):
                a = a.filter(**{k: r.GET[k]})
        if r.GET.get("price", "").isdigit() and len(r.GET["price"]) < 11:
            a = a.filter(price__lte=int(r.GET["price"]))
        if manager and page == "people":
            a = creator_tools.filters(r, a, context)
            if post and "confirm_activation" not in r.POST:
                return creator_tools.bulk(r, a, show)
        if post:
            check(manager and page == "people")
            return activate_creators(r, a)
        return show(
            people=with_scores(a),
            location=location,
            profile_states=Profile._meta.get_field("state").choices,
        )
    if page in ("profile", "person"):
        if c and page == "person" and pk != p.pk:
            messages.info(r, "تصفح حسابات صانعات المحتوى متاح للبراندات.")
            return redirect("/panel/")
        o = (
            p
            if page == "profile" and not manager
            else get_object_or_404(Profile, pk=pk)
        )
        check(manager or o == p or (b and o.role == "creator" and o.state == "active"))
        if b and page == "person" and not post and o != p:
            Impression.objects.get_or_create(
                viewer=p, creator=o, clip=None, day=timezone.localdate()
            )
        if manager and post and "verify" in r.POST:
            o.verified = r.POST["verify"] == "yes"
            o.save(update_fields=["verified"])
            if o.role == "brand":
                credits.welcome(o, cfg)
            return back(
                r,
                r.path[7:],
                "تم توثيق الحساب" if o.verified else "تم إلغاء التوثيق",
                o,
            )
        editing = manager or page == "profile"
        fields = "name phone photo bio " + (
            "city category experience price" if o.role == "creator" else ""
        )
        if manager:
            fields += " state"
        else:
            fields += " wa_updates" + (" wa_invites" if c else "")
        form = editor(r, Profile, fields, o) if editing else None
        onboarding = ""
        brand_setup = b and page == "profile" and r.session.get("brand_setup") == p.pk
        if brand_setup:
            onboarding = "correct" if post else "start"
        if c and page == "profile":
            if not post:
                onboarding = r.session.pop("creator_guide", "")
            elif r.POST.get("creator_guide") == "1":
                onboarding = "correct"
        if editing and not manager:
            form.fields["name"].label = (
                "اسم البراند" if b else "اسمك زي ما هيظهر للبراندات"
            )
            form.fields["bio"].widget.attrs.update(
                rows=3,
                placeholder=(
                    "مثال: بصوّر مراجعات لمنتجات العناية بالبشرة باللهجة المصرية."
                    if c
                    else "مثال: براند ملابس مصري بندوّر على فيديوهات لتنسيق اللبس."
                ),
            )
            form.fields["bio"].label = "نبذة عنك" if c else "نبذة عن البراند"
            form.fields["photo"].label = "صورتك" if c else "لوجو البراند"

            if c:
                form.fields["price"].label = "سعر الفيديو بالجنيه (اختياري)"
        if post:
            if "favorite" in r.POST:
                check(b and o != p)
                (
                    p.favorites.remove
                    if p.favorites.filter(pk=pk).exists()
                    else p.favorites.add
                )(o)
                return redirect(r.path)
            check(editing)
            if "clip" in r.POST:
                v = get_object_or_404(Clip, pk=r.POST["clip"], creator=o)
                if manager:
                    v.visible = not v.visible
                    v.save(update_fields=["visible"])
                else:
                    v.delete()
                return back(r, r.path[7:], "تم تحديث البورتفوليو")
            if "upload" in r.POST or "replace_clip" in r.POST:
                check(c and o == p)
                return save_portfolio(r, p, onboarding)
            if form.is_valid():
                form.save()
                if not manager:
                    r.session["clear_draft"] = r.path
                if brand_setup:
                    r.session.pop("brand_setup", None)
                    if "discover_category" in r.session:
                        return back(
                            r,
                            "people/?category="
                            + str(r.session.pop("discover_category")),
                            "تم حفظ بيانات البراند",
                        )
                    return back(r, "?guide=choose", "تم حفظ بيانات البراند")
                if onboarding:
                    r.session["creator_guide"] = (
                        "finish" if p.clip_set.exists() else "video"
                    )
                return back(
                    r, r.path[7:], "تم تحديث الملف الشخصي", o if manager else None
                )
        return show(
            person=with_scores(Profile.objects.filter(pk=o.pk)).get(),
            insights=insights(o) if o.role == "creator" and editing else None,
            social_links=[
                (label, o.social_links[key])
                for key, (label, _, _) in NETWORKS.items()
                if o.social_links.get(key)
                and (manager or o == p or (b and o.pk in context["unlocked"]))
            ],
            max_video_bytes=Clip.MAX_BYTES,
            clip_limit=Clip.MAX_PER_CREATOR,
            remaining_clips=Clip.MAX_PER_CREATOR - o.clip_set.count() if c else 0,
            onboarding=onboarding,
            form=form,
            clips=o.clip_set.annotate(play_count=models.Count("plays"))
            if editing
            else o.clip_set.filter(visible=True),
            favorite=b and p.favorites.filter(pk=o.pk).exists(),
        )
    if page == "addbrand":
        check(manager)
        if post:
            if moderation.public_issues({"name": r.POST.get("name", "")[:100]}, cfg):
                messages.error(r, "احذف بيانات التواصل من اسم البراند.")
                return redirect(r.path)
            try:
                email = forms.EmailField().clean(r.POST.get("email"))
            except forms.ValidationError:
                messages.error(r, "راجع البريد الإلكتروني.")
                return redirect(r.path)
            if (
                User.objects.filter(email__iexact=email).exists()
                or Profile.objects.filter(reserved_email__iexact=email).exists()
            ):
                messages.error(r, "الإيميل مسجّل بالفعل.")
            else:
                import uuid

                u = User.objects.create_user("reserved_" + uuid.uuid4().hex)
                Profile.objects.create(
                    user=u,
                    name=r.POST["name"][:100],
                    role="brand",
                    reserved_email=email.lower(),
                )
                return back(r, "brands/", "تم حجز حساب البراند لحين دخول صاحبه بجوجل")
        return show()
    if page == "campaigns":
        if q:
            camps = camps.filter(Q(title__icontains=q) | Q(brand__name__icontains=q))
        if r.GET.get("category", "").isdigit():
            camps = camps.filter(category=r.GET["category"])
        return show(camps=[d for d in camps if d.available] if c else camps)
    if page in ("new", "invite", "edit"):
        if b and not p.phone:
            messages.info(r, "أضف رقم واتساب الأول عشان تقدر تبدأ تعاون.")
            return redirect("/panel/profile/")
        check(b or (manager and page == "edit"))
        o = get_object_or_404(people, pk=pk) if page == "invite" else None
        obj = get_object_or_404(camps, pk=pk) if page == "edit" else None
        fields = "title category description price videos kind city photo delivery"
        if not o:
            fields += " quantity deadline"
        if manager:
            fields += " state"
        form = editor(r, Campaign, fields, obj, default_city=o.city if o else "")
        if form.is_valid():
            if form.cleaned_data["videos"] > cfg.video_limit:
                form.add_error("videos", f"الحد الأقصى {cfg.video_limit} فيديو.")
            if form.cleaned_data["price"] > 999999:
                form.add_error("price", "راجع أجر الفيديو.")
        if o and not post:
            form.initial.update(category=o.category, price=o.price, city=o.city)
        if (
            form.is_valid()
            and obj
            and obj.quantity < obj.deal_set.filter(status__in=[3, 7]).count()
        ):
            form.add_error("quantity", "العدد أقل من التعاقدات المقبولة.")
        if form.is_valid():
            with transaction.atomic():
                d = form.save(commit=False)
                if not manager:
                    Profile.objects.select_for_update().get(pk=p.pk)
                    d.brand = p
                    if o:
                        d.direct = True
                    elif obj and obj.state == "paused":
                        d.state = "paused"
                    elif r.POST.get("mode") == "draft":
                        d.state = "draft"
                    elif r.POST.get("mode") == "closed":
                        d.state = "closed"
                    else:
                        d.state = "pending" if cfg.moderation else "published"
                if b:
                    today = timezone.localdate()
                    if (
                        o
                        and Campaign.objects.filter(
                            brand=p, direct=True, created__date=today
                        ).count()
                        >= cfg.daily
                    ):
                        messages.error(r, "وصلت لحد الدعوات اليومي.")
                        return redirect(r.path)
                    if (
                        not o
                        and d.state in ("pending", "published")
                        and camps.exclude(pk=d.pk)
                        .filter(state__in=["pending", "published"], delivery__gte=today)
                        .filter(Q(deadline=None) | Q(deadline__gte=today))
                        .count()
                        >= cfg.live_limit
                    ):
                        messages.error(r, "وصلت لحد الحملات المفتوحة.")
                        return redirect(r.path)
                d.save()
                if not manager:
                    r.session["clear_draft"] = r.path
                if o:
                    invite = Deal.objects.create(creator=o, campaign=d)
                    whatsapp.invite(invite)
                    return back(r, "direct/?guide=brand", "دعوة جديدة • " + d.title, o)
                return back(
                    r,
                    f"campaign/{d.pk}/?guide=brand"
                    if b and page == "new" and d.state != "draft"
                    else "campaigns/",
                    d.title + " • " + d.get_state_display(),
                    d.brand if manager else None,
                )
        return show(form=form, person=o, obj=obj)
    if page == "campaign":
        d = get_object_or_404(camps, pk=pk)
        mine = apps.filter(campaign=d, creator=p).first() if c else None
        if post:
            check(c and p.state == "active" and not mine and p.phone)
            with transaction.atomic():
                d = Campaign.objects.select_for_update().get(pk=pk)
                if not d.available:
                    messages.error(r, "انتهى التقديم.")
                    return redirect(r.path)
                if (
                    "terms" in r.POST
                    and r.POST["terms"]
                    != f"{d.price}/{d.videos}/{d.delivery.isoformat()}"
                ):
                    messages.info(r, "شروط الحملة اتغيرت. راجعيها قبل التقديم.")
                    return redirect(r.path)
                _, created = Deal.objects.get_or_create(creator=p, campaign=d)
                if created:
                    return back(
                        r,
                        "applications/?guide=creator"
                        if context.get("creator_walk")
                        else "applications/",
                        "تقديم جديد • " + d.title,
                        d.brand,
                    )
        return show(
            d=d,
            mine=mine,
            rows=apps.filter(campaign=d),
            suggestions=suggestions(people, d) if b else [],
        )
    if page in ("direct", "applications", "won"):
        rows = {"direct": direct, "applications": apps, "won": won}[page]
        if q:
            rows = rows.filter(
                Q(campaign__title__icontains=q)
                | Q(creator__name__icontains=q)
                | Q(campaign__brand__name__icontains=q)
            )
        if r.GET.get("status", "").isdigit():
            rows = rows.filter(status=r.GET["status"])
        return show(rows=rows, collaboration_guide=page == "won" and not manager)
    if page == "deal":
        x = get_object_or_404(deals, pk=pk)
        if "thread" in r.GET:
            raise Http404
        if post:
            check(not any(k in r.POST for k in ("chat", "mute", "hide", "note")))
            if "unlock" in r.POST:
                check(b)
                return credits.unlock(r, p, pk)
            if "finish" in r.POST or "stars" in r.POST:
                check(not manager)
                return finish_deal(r, p, x.pk)
            return decide(r, p, pk, manager)
        peer = x.campaign.brand if c else x.creator
        history = list(x.offers.order_by("-pk"))
        current = history[0]
        opts = (
            ([4, 5] if x.status not in (3, 4, 5) else [])
            if manager
            else actions(p, x, current, cfg)
        )
        return show(
            current=current,
            history=history,
            reasons=cfg.reasons.splitlines(),
            today=timezone.localdate(),
            d=x.campaign,
            x=x,
            peer=with_scores(Profile.objects.filter(pk=peer.pk)).get(),
            confirmed=x.creator_done if c else x.brand_done,
            my_rating=Rating.objects.filter(author=p, deal=x).first()
            if not manager and x.completed
            else None,
            collaboration_guide=not manager and x.status == 3,
            opts=opts,
            phone=peer.phone
            if not manager and x.status == 3 and peer.state == "active"
            else "",
        )
    if page == "plans" and manager and post and "manual" in r.POST:
        brand = get_object_or_404(brands, pk=r.POST.get("brand"))
        pack = get_object_or_404(Pack, enabled=True, pk=r.POST.get("package"))
        ref = "".join(r.POST.get("reference", "").split()).upper()
        if (
            not 1 <= len(ref) <= 65
            or Payment.objects.filter(reference=ref).exclude(status="rejected").exists()
        ):
            messages.error(r, "راجع رقم التحويل.")
        else:
            Payment.objects.create(
                profile=brand,
                reference=ref,
                months=0,
                egp=pack.price,
                credits=pack.units,
            )
            event(r, "طلب دفع يدوي • " + brand.name)
        return redirect(r.path)
    if page in ("plans", "settings"):
        if manager:
            form = editor(
                r,
                Site,
                "welcome daily live_limit hours"
                if page == "plans"
                else "headline accent intro registration moderation",
                cfg,
            )
            if form.is_valid():
                form.save()
                return back(r, page + "/", "تم حفظ الإعدادات")
            if q:
                payments = payments.filter(
                    Q(reference__icontains=q)
                    | Q(profile__name__icontains=q)
                    | Q(profile__user__email__icontains=q)
                    | Q(profile__user__first_name__icontains=q)
                    | Q(profile__user__last_name__icontains=q)
                )
            if r.GET.get("filter") in ("pending", "approved", "rejected"):
                payments = payments.filter(status=r.GET["filter"])
            return show(
                form=form,
                packs=Pack.objects.filter(enabled=True),
                brands=brands,
                rows=payments if page == "plans" else [],
            )
        check(b and page == "plans")
        return billing(r, p, context)
    if page == "history":
        check(manager)
        return show(
            events=Event.objects.select_related("actor__profile").filter(
                title__icontains=q
            )[:150]
        )
    if page in ("reports", "alerts"):
        if page == "reports":
            if post:
                if manager:
                    ev = get_object_or_404(reports, pk=r.POST.get("pk"))
                    ev.closed = not ev.closed
                    ev.save()
                    return back(
                        r,
                        "reports/",
                        "تم تحديث البلاغ",
                        Profile.objects.filter(user=ev.actor).first(),
                    )
                event(
                    r,
                    "بلاغ من " + p.name,
                    message=r.POST["message"][:1500],
                    kind="report",
                )
                messages.success(r, "وصل البلاغ للإدارة")
                return redirect(r.path)
            return show(events=reports if manager else reports.filter(actor=r.user))
        notices = Event.objects.filter(kind="notice")
        if post:
            check(manager)
            if "pk" in r.POST:
                ev = get_object_or_404(notices, pk=r.POST["pk"], target=None)
                ev.closed = True
                ev.save()
                return back(r, "alerts/", "تم سحب الإشعار")
            event(
                r,
                r.POST["title"],
                message=r.POST["message"][:1500],
                kind="notice",
                audience=r.POST["audience"],
            )
            return redirect(r.path)
        return show(
            events=notices.filter(closed=False)
            if manager
            else notices.filter(
                Q(target=p) | Q(audience__in=["all", p.role]), closed=False
            )
        )
    raise Http404


@transaction.atomic
def save_portfolio(r, p, onboarding):
    ajax = r.headers.get("X-Talla-Upload") == "1"
    key = None
    token = r.headers.get("X-Upload-Key")
    if ajax and token:
        from hashlib import sha256

        key = "upload:" + sha256(f"{p.pk}:{token}".encode()).hexdigest()[:32]
        Profile.objects.select_for_update().get(pk=p.pk)
        if Event.objects.filter(batch_key=key, actor=r.user).exists():
            return HttpResponse("ok", headers={"X-Talla-Saved": "1"})

    def uploaded(title):
        if ajax:
            Event.objects.create(actor=r.user, title=title, batch_key=key)
            messages.success(r, title)
            return HttpResponse("ok", headers={"X-Talla-Saved": "1"})
        return back(r, "profile/#portfolio", title)

    replacement = None
    if "replace_clip" in r.POST:
        clip_id = r.POST["replace_clip"]
        if not clip_id.isdecimal():
            raise Http404
        replacement = get_object_or_404(Clip, pk=clip_id, creator=p)
    videos = r.FILES.getlist("video")
    if len(videos) > (1 if replacement else Clip.MAX_PER_CREATOR):
        messages.error(r, "عدد الفيديوهات أكبر من المسموح.")
        return redirect(r.path + "#portfolio")
    for video in videos or [None]:
        vf = editor(r, Clip, "video", files={"video": video})
        if not vf.is_valid():
            break
    if vf.is_valid():
        if replacement:
            replacement.video = vf.cleaned_data["video"]
            replacement.processed_name = ""
            showreel.retire(replacement.preview_name)
            replacement.preview_name = ""
            replacement.hero_order = replacement.gallery_order = 0
            replacement.save(
                update_fields=[
                    "video",
                    "processed_name",
                    "preview_name",
                    "hero_order",
                    "gallery_order",
                ]
            )
            return uploaded("تم استبدال الفيديو")
        if not Clip.add_samples(p, videos):
            if ajax:
                return HttpResponse("مفيش أماكن كفاية. اختاري عدد أقل.", status=400)
            messages.info(
                r,
                "مفيش أماكن كفاية. اختاري عدد أقل أو استبدلي فيديو موجود.",
            )
            return redirect("/panel/profile/#portfolio")
        if onboarding:
            r.session["creator_guide"] = "finish"
        return uploaded(f"تم رفع {len(videos)} من نماذج شغلك")
    if ajax:
        return HttpResponse(
            " ".join(vf.errors.get("video", [])) or "راجعي الفيديو.",
            status=400,
            content_type="text/plain",
        )
    if onboarding:
        r.session["creator_guide"] = "video"
    messages.error(r, " ".join(vf.errors.get("video", [])) or "راجع ملف الفيديو.")
    return redirect(r.path + "#portfolio")
