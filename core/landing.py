from io import BytesIO

from django import forms
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from PIL import Image, ImageOps

from .creator_tools import READY, progress
from .models import Profile, Clip, Deal, Site
from .moderation import public_issues

TEXT = {
    "badge": ("التعريف", "منصّة مصرية للبراندات وصانعات محتوى UGC"),
    "brand_button": ("زر البراند", "أنا براند — اكتشف المواهب"),
    "creator_button": ("زر صانعة المحتوى", "أنا صانعة محتوى — ابدأي رحلتك"),
    "benefits": (
        "المزايا تحت الأزرار، افصل بينها بعلامة |",
        "نشر الحملات مجانًا|بدون اشتراكات|بدون عمولات",
    ),
    "why": ("عنوان مميزات البراند", "ليه تختار طلّة لبراندك؟"),
    "one": ("الميزة الأولى", "محتوى يناسب ميزانيتك"),
    "one_info": (
        "الوصف الأول",
        "شوف نماذج الشغل والأسعار واختار الأسلوب المناسب لمنتجك.",
    ),
    "two": ("الميزة الثانية", "انشر حملتك مجانًا"),
    "two_info": ("الوصف التاني", "استقبل طلبات التقديم وقارن بين المواهب قبل ما تدفع."),
    "three": ("الميزة الثالثة", "ادفع لما تختار"),
    "three_info": (
        "الوصف التالت",
        "بعد الاتفاق، استخدم رصيد واحد لفتح التواصل مع الموهبة لأول مرة.",
    ),
    "four": ("الميزة الرابعة", "من غير عمولات"),
    "four_info": (
        "الوصف الرابع",
        "اتفق على الأجر مباشرة مع صانعة المحتوى. أجرها بالكامل ليها.",
    ),
    "talent": ("عنوان المواهب", "اكتشف مواهب طلّة"),
    "more": ("زر اكتشاف المواهب", "اكتشف كل المواهب"),
    "creators": ("تسمية عداد الصانعات", "صانعة محتوى نشطة"),
    "videos": ("تسمية عداد الفيديوهات", "فيديو مرفوع"),
    "brands": ("تسمية عداد البراندات", "براند مسجّل"),
    "success": ("تسمية عداد التعاونات", "تعاون مكتمل"),
}
FLAGS = {
    "why_on": "عرض مميزات البراند",
    "talent_on": "عرض المواهب المختارة",
    "creators_on": "عدد الصانعات",
    "videos_on": "عدد الفيديوهات",
    "brands_on": "عدد البراندات",
    "success_on": "عدد التعاونات",
    "benefits_on": "عرض المزايا تحت الأزرار",
    "how_on": "عرض خطوات الاستخدام",
}
DEFAULT = {
    **{k: v for k, (_, v) in TEXT.items()},
    **dict.fromkeys(FLAGS, True),
    "limit": 6,
}


class LandingForm(forms.Form):
    headline = forms.CharField(max_length=42, label="العنوان الرئيسي")
    accent = forms.CharField(max_length=32, label="الجزء الملوّن")
    intro = forms.CharField(
        max_length=220, label="وصف المنصة", widget=forms.Textarea(attrs={"rows": 3})
    )

    def __init__(self, cfg, data=None):
        super().__init__(
            data,
            initial={
                **DEFAULT,
                **cfg.landing,
                "headline": cfg.headline,
                "accent": cfg.accent,
                "intro": cfg.intro,
            },
        )
        for k, label in FLAGS.items():
            self.fields[k] = forms.BooleanField(required=False, label=label)
        self.fields["limit"] = forms.IntegerField(
            min_value=1, max_value=24, label="أقصى عدد مواهب على الرئيسية"
        )
        for k, (label, _) in TEXT.items():
            self.fields[k] = forms.CharField(
                max_length=180 if k.endswith("_info") or k == "benefits" else 68,
                label=label,
            )

    def save(self, cfg):
        for k in ("headline", "accent", "intro"):
            setattr(cfg, k, self.cleaned_data[k])
        cfg.landing = {k: self.cleaned_data[k] for k in DEFAULT}
        cfg.save(update_fields=["headline", "accent", "intro", "landing"])


def featured(cfg):
    options = {**DEFAULT, **cfg.landing}
    if not options["talent_on"]:
        return []
    qs = (
        progress(Profile.objects.filter(role="creator", featured=True))
        .filter(READY)
        .order_by("-verified", "-pk")
    )
    chosen = []
    for person in qs.iterator():
        if public_issues({"name": person.name}, cfg):
            continue
        chosen.append(person)
        if len(chosen) >= options["limit"]:
            break
    return chosen


def context(cfg):
    t = {**DEFAULT, **cfg.landing}
    counts = {
        "creators": Profile.objects.filter(role="creator", state="active"),
        "videos": Clip.objects.filter(visible=True, creator__state="active"),
        "brands": Profile.objects.filter(role="brand", reserved_email__isnull=True),
        "success": Deal.objects.filter(status=3, creator_done=True, brand_done=True),
    }
    return dict(
        landing=t,
        benefits=[v.strip() for v in t["benefits"].split("|") if v.strip()],
        benefits_cards=[
            (t[k], t[k + "_info"]) for k in ("one", "two", "three", "four")
        ],
        public_stats=[
            (t[k], query.count()) for k, query in counts.items() if t[k + "_on"]
        ],
        featured=featured(cfg),
    )


@never_cache
def photo(r, pk):
    cfg = get_object_or_404(Site, pk=1)
    person = next((p for p in featured(cfg) if p.pk == pk), None)
    if not person:
        raise Http404
    try:
        with person.photo.open("rb") as f, Image.open(f) as img:
            if img.width * img.height > 32000000:
                raise Http404
            img.thumbnail((460, 560))
            thumb = ImageOps.exif_transpose(img).convert("RGB")
            thumb.info.clear()
            buf = BytesIO()
            thumb.save(buf, "WEBP", quality=82)
    except (OSError, ValueError):
        raise Http404
    return HttpResponse(buf.getvalue(), content_type="image/webp")
