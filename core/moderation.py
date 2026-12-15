import re
import unicodedata
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone

from .models import ChatGuard, ChatIncident, Event, Profile, Site


class Rules(forms.ModelForm):
    class Meta:
        model = Site
        fields = (
            "filter_chat",
            "strike_limit",
            "ban_hours",
            "review_limit",
            "blocked_terms",
        )
        widgets = {"blocked_terms": forms.Textarea(attrs={"rows": 4})}

    def clean_ban_hours(self):
        hours = self.cleaned_data["ban_hours"]
        if hours > 8760:
            raise forms.ValidationError("أقصى مدة سنة.")
        return hours


WORDS = {
    word: str(n)
    for n, group in enumerate(
        (
            "صفر زيرو zero",
            "واحد واحده one",
            "اتنين اثنين اتنان اثنان تنين two",
            "تلاته تلات ثلاثه ثلاث three",
            "اربعه اربع four",
            "خمسه خمس five",
            "سته ست six",
            "سبعه سبع seven",
            "تمانيه ثمانيه تماني ثماني تمان eight",
            "تسعه تسع nine",
        )
    )
    for word in group.split()
}
DIGIT = re.compile(r"(?<![^\W\d_])و?(" + "|".join(WORDS) + r")(?![^\W\d_])")
LINK = re.compile(
    r"@|https?[:/]|www\.|(?:wa|t)\.me\b|(?:^|[^\w])[\w-]+\.(?:com|net|org|cc|eg|io|me|co|ly|app|link|info|xyz|be|tv)\b",
    re.I,
)
HANDLE = re.compile(
    r"(?:instagram|insta|tiktok|snapchat|facebook|telegram|انستا(?:جرام)?|تيك\s*توك|سناب|يوزر(?:ي)?|username)\s*(?:[:=/]\s*|\s+)[a-z][a-z0-9_.-]{2,}"
)
PRICE = re.compile(r"\d[\d ,.،]*\s*(?:جنيه|جنيها|ج\b|egp|دولار|ريال|درهم)")


def normalize(value):
    clean = unicodedata.normalize("NFKC", value).casefold()
    clean = clean.translate(str.maketrans("أإآىة", "ااايه"))
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in clean
        if unicodedata.category(c) not in ("Mn", "Cf") and c != "ـ"
    )


def number_text(text):
    return DIGIT.sub(lambda m: WORDS[m[1]], text)


def detect(body, previous, terms):
    text = normalize(body)
    compact = re.sub(r"\s+", "", text)
    if LINK.search(compact) or HANDLE.search(text):
        return "رابط أو حساب تواصل"
    for word in terms.splitlines():
        term = re.sub(r"\s+", "", normalize(word))
        if term and term in compact:
            return "كلمة أو رابط من قائمة المنع"
    # A delivery date isn't a phone fragment.
    digits = number_text(
        re.sub(
            r"(?<!\d)(?:20\d{2}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]20\d{2})(?!\d)",
            " موعد ",
            text,
        )
    )
    if re.search(r"(?:\d[\W_]*){7}", digits):
        return "رقم هاتف"
    if not re.search(r"\d", digits) or PRICE.search(digits):
        return ""
    # Only join recent fragments sent by this participant in this deal.
    tail = re.search(r"^[\W_]*(?:\d[\W_]*)+", digits)
    if not tail:
        return ""
    sequence = re.sub(r"\D", "", tail[0])
    for old in previous:
        old = number_text(normalize(old))
        if PRICE.search(old):
            break
        match = re.search(r"(?:\d[\W_]*)+$", old)
        if not match:
            break
        sequence = re.sub(r"\D", "", match[0]) + sequence
        if len(sequence) >= 7 and (
            sequence.startswith(("0", "20")) or len(sequence) >= 9
        ):
            return "رقم موزّع على رسائل"
    return ""


def public_issues(fields, cfg):
    """Check free text only. Private phone and network fields have separate rules."""
    if not cfg.filter_chat:
        return {}
    previous = []
    errors = {}
    for key, value in fields.items():
        if not value:
            continue
        reason = detect(value, previous, cfg.blocked_terms)
        if reason:
            errors[key] = reason
        previous.insert(0, value)
    return errors


@transaction.atomic
def public_attempt(r, cfg, source, reason):
    p = Profile.objects.select_for_update().filter(user=r.user).first()
    if p:
        g = ChatGuard.objects.select_for_update().filter(member=p).first()
        if not g or not g.restricted:
            escalate(r, p, None, cfg, g, source + " • " + reason)


def restricted(p, x, cfg):
    if not cfg.filter_chat or not p or x.status == 3:
        return None
    guard = ChatGuard.objects.filter(member=p).first()
    if guard and guard.restricted:
        from .credits import connected

        if not connected(x):
            return guard


def record(g, actor, reason, action, deal=None):
    ChatIncident.objects.create(
        guard=g, actor=actor, deal=deal, reason=reason, action=action
    )
    Event.objects.create(
        actor=actor, target=g.member, kind="notice", title=action, message=reason
    )


def blocked(r, p, x, body, cfg):
    # Caller holds the deal lock. Serialize escalations across the sender's deals.
    Profile.objects.select_for_update().get(pk=p.pk)
    g = ChatGuard.objects.select_for_update().filter(member=p).first()
    if g and g.restricted:
        messages.error(
            r, "الإرسال موقوف للمراجعة." if g.review else "الإرسال موقوف مؤقتًا."
        )
        return True
    previous = (
        x.chat_set.filter(sender=p, created__gte=timezone.now() - timedelta(minutes=10))
        .order_by("-pk")
        .values_list("body", flat=True)[:14]
    )
    reason = detect(body, previous, cfg.blocked_terms)
    if not reason:
        return False
    escalate(r, p, x, cfg, g, reason)
    return True


def escalate(r, p, x, cfg, g, reason):
    if not g:
        g = ChatGuard.objects.create(member=p)
    g.strikes += 1
    action = "تنبيه" if g.strikes == 1 else "تحذير رسمي"
    if g.strikes >= cfg.strike_limit:
        g.strikes = 0
        g.bans += 1
        g.review = g.bans >= cfg.review_limit
        g.until = None if g.review else timezone.now() + timedelta(hours=cfg.ban_hours)
        action = (
            "إيقاف لحين مراجعة الإدارة"
            if g.review
            else f"حظر الشات لمدة {cfg.ban_hours} ساعة"
        )
        location = f"طلب {x.pk} • " if x else ""
        Event.objects.create(
            actor=r.user,
            kind="report",
            title=action,
            message=f"{action} • {location}{reason} • راجع إدارة الشات",
        )
    g.save()
    record(g, r.user, reason, action, x)
    messages.error(
        r,
        action
        + (
            " — الرسالة ما اتبعتتش. اتفقوا على تفاصيل الشغل والأجر هنا مجانًا. تبادل بيانات التواصل متاح بعد فتح التواصل من طلة."
            if x
            else " — احذف بيانات التواصل والكلمات الممنوعة من النص وحاول تاني."
        ),
    )
    return True


@transaction.atomic
def panel(r, cfg, show):
    rules = Rules(instance=cfg)
    if r.method == "POST":
        if "save_rules" in r.POST:
            rules = Rules(r.POST, instance=cfg)
            if rules.is_valid():
                rules.instance.save(update_fields=rules.Meta.fields)
                Event.objects.create(
                    actor=r.user, kind="log", title="تعديل قواعد الشات"
                )
                messages.success(r, "اتحفظت قواعد الشات.")
                return redirect(r.path)
        else:
            member = get_object_or_404(
                Profile.objects.select_for_update(), pk=r.POST.get("member")
            )
            reason = r.POST.get("reason", "").strip()[:180]
            mode = r.POST.get("mode")
            labels = {
                "lift": "رفع الحظر",
                "reset": "تصفير المخالفات ورفع الحظر",
                "ban": "حظر يدوي مؤقت",
                "review": "إيقاف للمراجعة",
            }
            if mode not in labels or not reason:
                messages.error(r, "اختار الإجراء واكتب السبب.")
                return redirect(r.path)
            g, _ = ChatGuard.objects.select_for_update().get_or_create(member=member)
            g.review = mode == "review"
            g.until = (
                timezone.now() + timedelta(hours=cfg.ban_hours)
                if mode == "ban"
                else None
            )
            if mode == "reset":
                g.strikes = g.bans = 0
            g.save()
            record(g, r.user, reason, labels[mode])
            messages.success(r, labels[mode])
            return redirect(r.path)
    people = Profile.objects.select_related("chatguard").annotate(
        total=Count(
            "chatguard__incidents",
            filter=Q(chatguard__incidents__actor_id=F("user_id")),
        )
    )
    logs = ChatIncident.objects.select_related("guard__member", "actor").order_by("-pk")
    q = r.GET.get("q", "").strip()
    if q:
        people = people.filter(
            Q(name__icontains=q)
            | Q(user__email__icontains=q)
            | Q(pk=int(q) if q.isdecimal() and len(q) < 16 else -1)
        )
    elif r.GET.get("all") != "1":
        people = people.filter(chatguard__isnull=False)
    if r.GET.get("blocked"):
        people = people.filter(
            Q(chatguard__review=True) | Q(chatguard__until__gt=timezone.now())
        )
    logs = logs.filter(guard__member__in=people)
    return show(
        rules=rules,
        accounts=Paginator(
            people.order_by("-chatguard__review", "-total", "pk"), 25
        ).get_page(r.GET.get("members")),
        incidents=Paginator(logs, 40).get_page(r.GET.get("logs")),
    )
