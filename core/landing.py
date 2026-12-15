from io import BytesIO

from django import forms
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from PIL import Image, ImageOps

from .creator_tools import READY, progress
from .models import Profile, Clip, Deal, Site, Pack, CATEGORIES
from django.db.models import Count, Q
from django.utils import timezone
from .showreel import available, SELECTED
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
SECTIONS = {
    "topics": "التخصصات",
    "stats": "الأرقام",
    "talent": "المواهب",
    "how": "الخطوات",
    "gallery": "معرض الفيديوهات",
    "why": "المزايا",
    "pricing": "الأسعار",
    "faq": "الأسئلة",
    "banner": "بانر التسجيل",
}
TEXT.update(
    brand_button=("زر البراند", "اكتشف المواهب مجانًا"),
    creator_button=("زر الصانعة", "انضمي كصانعة محتوى"),
    benefits=("المزايا · افصل بعلامة |", "بدون اشتراكات|بدون عمولات"),
    specialties=("تسمية التخصصات", "تخصصات متاحة"),
    cities=("تسمية المحافظات", "محافظات ممثّلة"),
    gallery=("عنوان المعرض", "محتوى حقيقي لبراندك"),
    gallery_cta=("زر الفيديو", "عايز محتوى زي ده"),
    how=("عنوان الخطوات", "طلّة بتشتغل إزاي؟"),
    pricing=("عنوان الأسعار", "ادفع على قد احتياجك"),
    faq=("عنوان الأسئلة", "أسئلة بتتكرر"),
    banner=("عنوان البانر", "براندك جاهز لطلّة جديدة؟"),
    pitch=("وصف البانر", "انشر أول حملة مجانًا واكتشف مواهب تناسب ميزانيتك."),
    join=("زر التسجيل", "ابدأ دلوقتي"),
    footer=("وصف الفوتر", "منصّة مصرية بتجمع البراندات وصانعات محتوى UGC."),
    topics=(
        "التخصصات بالترتيب · اسم | رقم الفلتر",
        "أكل ومشروبات | 0\nعناية بالبشرة | 1\nموضة | 2\nلايف ستايل | 3\nتكنولوجيا | 4\nأخرى | 5",
    ),
    brand_steps=(
        "خطوات البراند · عنوان | وصف",
        "اكتشف المواهب | شوف نماذج الأعمال وقارن الأسعار.\nانشر حملة أو ابعت دعوة | وضّح المطلوب والميزانية مجانًا.\nاتفق وافتح التواصل | فاوض على البنود وافتح واتساب بعد القبول.",
    ),
    creator_steps=(
        "خطوات الصانعة · عنوان | وصف",
        "اعملي بروفايلك | اختاري تخصصك وحددي سعر الفيديو.\nارفعي نماذج شغلك | اعرضي لحد ٣ فيديوهات من تصويرك.\nاستقبلي فرص التعاون | قدّمي على حملة أو ردّي على دعوة واتفقي على الأجر.",
    ),
    questions=(
        "الأسئلة · سؤال | إجابة",
        "يعني إيه UGC؟ | فيديوهات بتعرض تجربة المنتج بأسلوب طبيعي من وجهة نظر المستخدم.\nلازم يكون عندي متابعين كتير؟ | لأ، المهم جودة المحتوى ونماذج الشغل.\nالتسجيل مجاني؟ | أيوه للطرفين.\nهل نشر الحملات مجاني؟ | أيوه، ضمن حدود الحساب.\nإمتى البراند بيدفع؟ | عند شراء رصيد لفتح التواصل بعد الاتفاق.\nهل طلّة بتاخد عمولة؟ | مفيش خصم من أجر صانعة المحتوى.\nإزاي بنتفق على الأجر؟ | من تفاصيل الطلب تقدروا تتفاوضوا على البنود قبل القبول.\nالرصيد ليه صلاحية؟ | رصيد التواصل ملوش تاريخ انتهاء.\nإزاي أوثّق حسابي؟ | كمّل البروفايل واطلب مراجعة من الإدارة من خلال إبلاغ الإدارة.",
    ),
)
FLAGS.update(
    hero_on="فيديوهات المقدمة",
    autoplay="تشغيل تلقائي صامت",
    gallery_on="معرض الفيديوهات",
    topics_on="شريط التخصصات",
    stats_on="قسم الأرقام",
    specialties_on="عدد التخصصات",
    cities_on="عدد المحافظات",
    price_on="سعر الموهبة",
    pricing_on="باقات التواصل",
    faq_on="الأسئلة الشائعة",
    banner_on="بانر التسجيل",
    mobile_on="زر التسجيل الثابت للموبايل",
    count_on="عدد الصانعات أعلى العنوان",
)
MULTI = ("topics", "brand_steps", "creator_steps", "questions")
DEFAULT = {
    **{k: v for k, (_, v) in TEXT.items()},
    **dict.fromkeys(FLAGS, True),
    "limit": 6,
    "brands_on": False,
    "success_on": False,
    **{f"position_{k}": i for i, k in enumerate(SECTIONS, 1)},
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
        for k, label in SECTIONS.items():
            self.fields["position_" + k] = forms.IntegerField(
                min_value=1, max_value=len(SECTIONS), label=label
            )
        for k, (label, _) in TEXT.items():
            if k in MULTI:
                self.fields[k] = forms.CharField(
                    label=label,
                    max_length=6000,
                    widget=forms.Textarea(attrs={"rows": 7}),
                    required=k != "questions",
                )
                continue
            self.fields[k] = forms.CharField(
                max_length=180 if k.endswith("_info") or k == "benefits" else 68,
                label=label,
            )

    def clean(self):
        data = super().clean()
        for k in MULTI:
            for line in data.get(k, "").splitlines():
                if not line.strip():
                    continue
                a, _, b = line.partition("|")
                if (
                    not a.strip()
                    or not b.strip()
                    or (
                        k == "topics"
                        and b.strip() not in {str(n) for n, _ in CATEGORIES}
                    )
                ):
                    self.add_error(k, "راجع السطر واستخدم | بين القيمتين.")
                    break
        positions = [data.get("position_" + k) for k in SECTIONS]
        if len(set(positions)) != len(positions):
            raise forms.ValidationError("كل قسم محتاج رقم ترتيب مختلف من ١ إلى ٩.")
        return data

    def groups(self):
        tabs = {
            "main": (
                "المقدمة",
                "headline accent intro badge brand_button creator_button benefits benefits_on count_on autoplay hero_on mobile_on footer",
            ),
            "talent": ("المواهب", "talent_on talent more limit price_on"),
            "topics": ("التخصصات", "topics_on topics"),
            "numbers": (
                "الأرقام",
                "stats_on creators_on creators videos_on videos specialties_on specialties cities_on cities brands_on brands success_on success",
            ),
            "steps": (
                "الخطوات والمزايا",
                "how_on how brand_steps creator_steps why_on why one one_info two two_info three three_info four four_info",
            ),
            "prices": (
                "الأسعار والبانر",
                "pricing_on pricing banner_on banner pitch join",
            ),
            "faq": ("الأسئلة", "faq_on faq questions"),
            "gallery": ("المعرض", "gallery_on gallery gallery_cta"),
            "order": ("ترتيب الأقسام", " ".join("position_" + k for k in SECTIONS)),
        }
        return [
            (key, title, [self[n] for n in names.split()])
            for key, (title, names) in tabs.items()
        ]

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
    for person in qs.annotate(
        works=Count("clip", filter=Q(clip__visible=True))
    ).iterator():
        if public_issues({"name": person.name}, cfg):
            continue
        chosen.append(person)
        if len(chosen) >= options["limit"]:
            break
    return chosen


def context(cfg):
    t = {**DEFAULT, **cfg.landing}
    active = Profile.objects.filter(role="creator", state="active")
    counts = {
        "specialties": active.order_by().values("category").distinct(),
        "cities": active.exclude(city="").order_by().values("city").distinct(),
        "creators": Profile.objects.filter(role="creator", state="active"),
        "videos": Clip.objects.filter(visible=True, creator__state="active"),
        "brands": Profile.objects.filter(role="brand", reserved_email__isnull=True),
        "success": Deal.objects.filter(status=3, creator_done=True, brand_done=True),
    }

    def pairs(k):
        return [
            [v.strip() for v in line.split("|", 1)]
            for line in t[k].splitlines()
            if "|" in line
        ]

    clips = list(
        available()
        .filter(SELECTED, preview_name__startswith="showcase/")
        .select_related("creator")
    )
    for clip in clips:
        clip.url = f"/samples/{clip.pk}/{clip.preview_name.split('/')[-1]}"
    packs = (
        list(
            Pack.objects.filter(enabled=True, code="")
            .filter(Q(end=None) | Q(end__gte=timezone.localdate()))
            .order_by("units", "price")
        )
        if t["pricing_on"]
        else []
    )
    unit = next((p.price for p in packs if p.units == 1), 0)
    for pack in packs:
        pack.saving = round(100 * (1 - pack.price / (unit * pack.units))) if unit else 0
    stats = {
        k: query.count()
        for k, query in counts.items()
        if (t["stats_on"] and t[k + "_on"]) or (k == "creators" and t["count_on"])
    }
    return dict(
        landing=t,
        hero_clips=sorted(
            [c for c in clips if c.hero_order], key=lambda c: c.hero_order
        )
        if t["hero_on"]
        else [],
        gallery_clips=sorted(
            [c for c in clips if c.gallery_order], key=lambda c: c.gallery_order
        ),
        creator_total=stats.get("creators"),
        packs=packs,
        topics=pairs("topics"),
        faq=pairs("questions"),
        brand_steps=pairs("brand_steps"),
        creator_steps=pairs("creator_steps"),
        sections=sorted(
            [k for k in SECTIONS if t[k + "_on"]], key=lambda k: t["position_" + k]
        ),
        benefits=[v.strip() for v in t["benefits"].split("|") if v.strip()],
        benefits_cards=[
            (t[k], t[k + "_info"]) for k in ("one", "two", "three", "four")
        ],
        public_stats=[(t[k], n) for k, n in stats.items() if t[k + "_on"]],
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
