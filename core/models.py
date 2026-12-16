from uuid import uuid4

from django.contrib.auth.models import User
from django.core.validators import (
    FileExtensionValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

CATEGORIES = [
    (0, "أكل ومشروبات"),
    (1, "عناية بالبشرة"),
    (2, "موضة"),
    (3, "لايف ستايل"),
    (4, "تكنولوجيا"),
    (5, "أخرى"),
]
STATES = [
    (0, "جديد"),
    (1, "قيد المراجعة"),
    (2, "قائمة مختصرة"),
    (3, "مقبول"),
    (4, "مرفوض"),
    (5, "ملغي"),
    (6, "تعديل مقترح"),
    (7, "بانتظار فتح التواصل"),
]


def positive(**opts):
    return models.PositiveIntegerField(validators=[MinValueValidator(1)], **opts)


def upload(instance, name):
    return "portfolio/" + uuid4().hex + "." + name.rsplit(".", 1)[-1].lower()


def retire_media(name, storage, using):
    """Only retire portfolio files after the database change is durable."""
    if not name or not name.startswith("portfolio/"):
        return

    def remove_unused():
        for model in (Profile, Campaign, Clip):
            if model.objects.using(using).filter(**{model.media_field: name}).exists():
                return
        storage.delete(name)

    transaction.on_commit(remove_unused, using=using, robust=True)


class PortfolioMedia(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        field = self.media_field
        fields = kwargs.get("update_fields")
        if self._state.adding or (fields is not None and field not in fields):
            return super().save(*args, **kwargs)
        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            previous = (
                type(self)
                .objects.using(using)
                .select_for_update()
                .values_list(field, flat=True)
                .get(pk=self.pk)
            )
            media = getattr(self, field)
            # Do not restore a stale file when saving unrelated changes.
            if media._committed and media.name != previous:
                setattr(self, field, previous)
            result = super().save(*args, **kwargs)
            current = getattr(self, field)
            if previous and previous != current.name:
                retire_media(previous, current.storage, using)
            return result


class Profile(PortfolioMedia):
    showcase_ok = models.BooleanField(
        default=False,
        verbose_name="أوافق على ظهور صورتي واسمي الأول وتخصصي في الصفحة الرئيسية لو اختارتني إدارة طلّة",
    )
    featured = models.BooleanField(default=False)
    wa_invites = models.BooleanField(
        default=False,
        verbose_name="أوافق على استلام إشعارات دعوات التعاون من طلّة على واتساب",
    )
    wa_updates = models.BooleanField(
        default=False,
        verbose_name="أوافق على استلام رسائل الإدارة والأخبار والعروض من طلّة على واتساب",
    )
    verified = models.BooleanField(default=False)
    social_links = models.JSONField(default=dict, blank=True)
    media_field = "photo"
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(
        max_length=8, choices=[("creator", "صانعة محتوى"), ("brand", "براند")]
    )
    name = models.CharField(max_length=100)
    expiry = models.DateField(null=True, blank=True)
    state = models.CharField(
        max_length=12,
        choices=[
            ("active", "نشط"),
            ("pending", "للمراجعة"),
            ("hidden", "مخفي"),
            ("blocked", "موقوف"),
        ],
        default="active",
    )
    category = models.IntegerField(choices=CATEGORIES, default=1)
    city = models.CharField(max_length=70, blank=True)
    bio = models.TextField(max_length=800, blank=True)
    phone = models.CharField(
        max_length=15,
        blank=True,
        validators=[
            RegexValidator(r"^[1-9][0-9]{8,14}$", "اكتب الرقم بكود الدولة من غير +")
        ],
    )
    price = positive(null=True, blank=True)
    photo = models.ImageField(upload_to=upload, blank=True)
    experience = models.CharField(
        max_length=30,
        choices=[("new", "موهبة جديدة"), ("mid", "خبرة متوسطة"), ("pro", "محترفة")],
        default="new",
    )
    favorites = models.ManyToManyField("self", symmetrical=False, blank=True)
    reserved_email = models.EmailField(unique=True, null=True, blank=True)

    @property
    def subscribed(self):
        return self.expiry and self.expiry > timezone.localdate()


def receipt_name(instance, filename):
    return "proofs/" + uuid4().hex


class Payment(models.Model):
    reason = models.CharField(max_length=240, blank=True)
    profile = models.ForeignKey(Profile, on_delete=models.PROTECT)
    credits = models.PositiveIntegerField(default=0)
    months = models.PositiveIntegerField()
    egp = models.PositiveIntegerField()
    reference = models.CharField(max_length=65)
    receipt = models.FileField(upload_to=receipt_name)
    created = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=10,
        default="pending",
        choices=[
            ("pending", "قيد المراجعة"),
            ("approved", "مقبول"),
            ("rejected", "مرفوض"),
        ],
    )
    reviewer = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
    reviewed = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reference"],
                condition=models.Q(status="approved"),
                name="one_approved_reference",
            )
        ]


class Site(models.Model):
    landing = models.JSONField(default=dict, blank=True)
    negotiate = models.BooleanField(default=True, verbose_name="السماح بالعروض المعدّلة")
    change_price = models.BooleanField(default=True, verbose_name="تعديل الأجر")
    change_delivery = models.BooleanField(
        default=True, verbose_name="تعديل موعد التسليم"
    )
    change_videos = models.BooleanField(
        default=True, verbose_name="تعديل عدد الفيديوهات"
    )
    rounds = positive(default=6, verbose_name="أقصى عدد تعديلات للطرفين لكل طلب")
    video_limit = positive(default=20, verbose_name="أقصى عدد فيديوهات في العرض")
    reasons = models.TextField(
        default="الأجر غير مناسب\nموعد التسليم غير مناسب\nعدد الفيديوهات غير مناسب\nالمحتوى غير مناسب\nغير متاح حاليًا",
        max_length=600,
        verbose_name="أسباب الرفض، سبب في كل سطر",
    )
    strike_limit = positive(default=3, verbose_name="المحاولات قبل الحظر")
    ban_hours = positive(default=24, verbose_name="مدة الحظر بالساعات")
    review_limit = positive(default=2, verbose_name="مرات الحظر قبل المراجعة اليدوية")
    blocked_terms = models.TextField(
        blank=True,
        max_length=4000,
        verbose_name="كلمات وروابط إضافية ممنوعة، كل واحدة في سطر",
    )
    welcome = models.PositiveSmallIntegerField(
        default=1, verbose_name="هدية توثيق البراند"
    )
    daily = models.PositiveSmallIntegerField(
        default=5, verbose_name="حد الدعوات اليومي"
    )
    live_limit = models.PositiveSmallIntegerField(
        default=5, verbose_name="حد الحملات المفتوحة"
    )
    hours = positive(default=72, verbose_name="مهلة فتح التواصل بالساعات")
    chatting = models.BooleanField(default=True, verbose_name="تفعيل الشات")
    filter_chat = models.BooleanField(
        default=True, verbose_name="منع بيانات التواصل قبل الفتح"
    )
    headline = models.CharField(max_length=42, default="لكل موهبة فرصة،")
    accent = models.CharField(max_length=32, default="ولكل براند طلّة.")
    intro = models.CharField(
        max_length=220,
        default="اكتشف صانعات محتوى UGC في مصر، شوف شغلهم، قارن الأسعار، واختار الموهبة المناسبة لبراندك وميزانيتك.",
    )
    registration = models.BooleanField(default=True)
    moderation = models.BooleanField(default=False)
    four = positive(default=400)
    annual = positive(default=999)


class Campaign(PortfolioMedia):
    videos = positive(default=1, verbose_name="عدد الفيديوهات لكل صانعة محتوى")
    media_field = "photo"
    created = models.DateTimeField(default=timezone.now, null=True)
    brand = models.ForeignKey(Profile, on_delete=models.PROTECT)
    title = models.CharField(max_length=90)
    description = models.TextField(max_length=2500)
    category = models.IntegerField(choices=CATEGORIES)
    price = positive()
    quantity = positive(default=1)
    delivery = models.DateField()
    deadline = models.DateField(blank=True, null=True)
    city = models.CharField(max_length=70, blank=True)
    kind = models.CharField(max_length=80, default="فيديو رأسي")
    photo = models.ImageField(upload_to=upload, blank=True)
    direct = models.BooleanField(default=False)
    state = models.CharField(
        max_length=12,
        choices=[
            ("published", "منشورة"),
            ("pending", "للمراجعة"),
            ("paused", "موقوفة"),
            ("draft", "مسودة"),
            ("closed", "مكتملة"),
        ],
        default="published",
    )

    class Meta:
        ordering = ["-pk"]

    @property
    def available(self):
        return (
            self.state == "published"
            and self.brand.state == "active"
            and (not self.deadline or self.deadline >= timezone.localdate())
            and self.delivery >= timezone.localdate()
            and self.deal_set.filter(status__in=[3, 7]).count() < self.quantity
        )


class Deal(models.Model):
    rejected_for = models.CharField(max_length=120, blank=True)
    muted = models.BooleanField(default=False)
    until = models.DateTimeField(null=True)
    brand_done = models.BooleanField(default=False)
    creator_done = models.BooleanField(default=False)

    @property
    def completed(self):
        return self.brand_done and self.creator_done

    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT)
    creator = models.ForeignKey(Profile, on_delete=models.PROTECT)
    status = models.IntegerField(choices=STATES, default=0)
    counter = positive(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "creator"], name="one_application"
            )
        ]

    @property
    def label(self):
        return (
            "في الانتظار"
            if self.campaign.direct and not self.status
            else self.get_status_display()
        )

    @property
    def color(self):
        return ["wait", "", "", "ok", "no", "no", "wait", "wait"][self.status]


class Offer(models.Model):
    deal = models.ForeignKey(Deal, related_name="offers", on_delete=models.CASCADE)
    by_creator = models.BooleanField()
    price = positive()
    videos = positive()
    delivery = models.DateField()
    created = models.DateTimeField(default=timezone.now)

    @property
    def total(self):
        return self.price * self.videos


@receiver(post_save, sender=Deal)
def initial_terms(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        d = instance.campaign
        Offer.objects.create(
            deal=instance,
            by_creator=not d.direct,
            price=d.price,
            videos=d.videos,
            delivery=d.delivery,
        )


class Clip(PortfolioMedia):
    hero_order = models.PositiveSmallIntegerField(default=0)
    gallery_order = models.PositiveSmallIntegerField(default=0)
    preview_name = models.CharField(max_length=160, blank=True)
    MAX_PER_CREATOR = 3
    MAX_BYTES = 200 * 1024 * 1024

    @classmethod
    def add_sample(cls, creator, video):
        saved = cls.add_samples(creator, [video])
        return saved[0] if saved else None

    @classmethod
    @transaction.atomic
    def add_samples(cls, creator, videos):
        # Serialize concurrent uploads for this creator before writing the file.
        Profile.objects.select_for_update().only("pk").get(pk=creator.pk)
        if (
            cls.objects.filter(creator=creator).count() + len(videos)
            > cls.MAX_PER_CREATOR
        ):
            return None
        return [cls.objects.create(creator=creator, video=v) for v in videos]

    processed_name = models.CharField(max_length=160, blank=True)
    media_field = "video"
    creator = models.ForeignKey(Profile, on_delete=models.CASCADE)
    video = models.FileField(
        upload_to=upload, validators=[FileExtensionValidator(["mp4", "webm"])]
    )
    visible = models.BooleanField(default=True)


@receiver(post_delete, sender=Profile)
@receiver(post_delete, sender=Campaign)
@receiver(post_delete, sender=Clip)
def remove_deleted_media(sender, instance, using, **kwargs):
    if sender is Clip:
        from .showreel import retire

        retire(instance.preview_name)
    media = getattr(instance, sender.media_field)
    if media:
        retire_media(media.name, media.storage, using)


class Rating(models.Model):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE)
    author = models.ForeignKey(
        Profile, on_delete=models.CASCADE, related_name="given_ratings"
    )
    recipient = models.ForeignKey(
        Profile, on_delete=models.CASCADE, related_name="ratings"
    )
    stars = models.PositiveSmallIntegerField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deal", "author"], name="one_rating_per_partner"
            ),
            models.CheckConstraint(
                condition=models.Q(stars__gte=1, stars__lte=5), name="valid_stars"
            ),
        ]


class Impression(models.Model):
    viewer = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    creator = models.ForeignKey(
        Profile, on_delete=models.CASCADE, related_name="impressions"
    )
    clip = models.ForeignKey(
        Clip, on_delete=models.CASCADE, null=True, related_name="plays"
    )
    day = models.DateField(default=timezone.localdate)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["viewer", "creator", "day"],
                condition=models.Q(clip=None),
                name="daily_profile_view",
            ),
            models.UniqueConstraint(
                fields=["viewer", "clip", "day"],
                condition=models.Q(clip__isnull=False),
                name="daily_video_view",
            ),
        ]


class Event(models.Model):
    batch_key = models.CharField(max_length=40, null=True, unique=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    title = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    kind = models.CharField(max_length=12, default="log")
    target = models.ForeignKey(Profile, null=True, on_delete=models.CASCADE)
    audience = models.CharField(max_length=12, default="")
    closed = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]


class GoogleConfig(models.Model):
    client_id = models.CharField(max_length=255)
    sealed = models.BinaryField()
    owner = models.EmailField()
    updated = models.DateTimeField(auto_now=True)


class WhatsAppConfig(models.Model):
    sealed = models.BinaryField(blank=True)
    enabled = models.BooleanField(default=False, verbose_name="تشغيل إرسال واتساب")
    automatic = models.BooleanField(
        default=False, verbose_name="إرسال دعوات التعاون تلقائيًا"
    )
    sender = models.CharField(
        max_length=15,
        blank=True,
        verbose_name="رقم الإرسال بكود الدولة (اختياري)",
        validators=[RegexValidator(r"^[1-9][0-9]{7,14}$")],
    )
    template = models.CharField(
        max_length=160, blank=True, verbose_name="اسم قالب الدعوة المعتمد"
    )
    language = models.CharField(max_length=15, default="ar", verbose_name="لغة القالب")
    variables = models.TextField(
        blank=True,
        default="{name}\n{link}",
        max_length=1500,
        verbose_name="متغيّرات القالب بالترتيب، كل قيمة في سطر",
    )


class WhatsAppJob(models.Model):
    reference = models.CharField(unique=True, max_length=100)
    batch = models.CharField(max_length=40, db_index=True)
    audience = models.CharField(max_length=12)
    recipient = models.ForeignKey(Profile, on_delete=models.CASCADE)
    deal = models.OneToOneField(Deal, null=True, on_delete=models.CASCADE)
    destination = models.CharField(max_length=64)
    content = models.JSONField()
    status = models.CharField(max_length=16, default="pending", db_index=True)
    remote_id = models.CharField(max_length=200, blank=True)
    error = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    next_run = models.DateTimeField(default=timezone.now, db_index=True)
    created = models.DateTimeField(auto_now_add=True)


class Pack(models.Model):
    code = models.CharField(
        max_length=30, blank=True, verbose_name="كود العرض (اختياري)"
    )
    end = models.DateField(null=True, blank=True, verbose_name="آخر يوم للعرض")
    units = positive(verbose_name="عدد التواصلات")
    price = positive(verbose_name="السعر بالجنيه")
    enabled = models.BooleanField(default=True, verbose_name="متاحة للشراء")


class Entry(models.Model):
    brand = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="ledger")
    creator = models.ForeignKey(
        Profile, null=True, on_delete=models.PROTECT, related_name="connections"
    )
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    delta = models.IntegerField()
    reason = models.CharField(max_length=180)
    key = models.CharField(max_length=120, unique=True, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["brand", "creator"], name="one_connection")
        ]


class Chat(models.Model):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE)
    sender = models.ForeignKey(Profile, on_delete=models.PROTECT)
    body = models.CharField(max_length=1000)
    hidden = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)


class ChatGuard(models.Model):
    member = models.OneToOneField(Profile, on_delete=models.CASCADE)
    strikes = models.PositiveIntegerField(default=0)
    bans = models.PositiveIntegerField(default=0)
    until = models.DateTimeField(null=True)
    review = models.BooleanField(default=False)

    @property
    def restricted(self):
        return self.review or (self.until and self.until > timezone.now())


class ChatIncident(models.Model):
    guard = models.ForeignKey(
        ChatGuard, on_delete=models.CASCADE, related_name="incidents"
    )
    deal = models.ForeignKey(Deal, null=True, on_delete=models.SET_NULL)
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    reason = models.CharField(max_length=180)
    action = models.CharField(max_length=80)
    created = models.DateTimeField(auto_now_add=True)


class Reach(models.Model):
    day = models.DateField(default=timezone.localdate, db_index=True)
    visitor = models.CharField(max_length=40)
    action = models.CharField(max_length=16)
    source = models.CharField(max_length=80)
    medium = models.CharField(max_length=80, blank=True)
    campaign = models.CharField(max_length=80, blank=True)
    brand = models.ForeignKey(Profile, null=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["day", "action", "visitor"], name="daily_reach"
            )
        ]
