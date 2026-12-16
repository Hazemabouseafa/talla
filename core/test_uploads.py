from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image

from .models import Campaign, Clip, Profile, Site


def photo():
    data = BytesIO()
    Image.new("RGB", (8, 8)).save(data, "PNG")
    return SimpleUploadedFile("same.png", data.getvalue(), content_type="image/png")


def video():
    return SimpleUploadedFile(
        "same.mp4", bytes(4) + b"ftyp" + bytes(128), content_type="video/mp4"
    )


@override_settings(SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["testserver"])
class UploadTests(TransactionTestCase):
    def setUp(self):
        self.enterContext(
            override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory()))
        )
        Site.objects.create(pk=1)
        self.creator = self.member("creator")
        self.brand = self.member("brand")
        self.client.force_login(self.brand.user)

    def member(self, role):
        return Profile.objects.create(
            user=get_user_model().objects.create_user(role),
            name=role,
            role=role,
            phone="201012345678",
            expiry=timezone.localdate() + timedelta(days=30),
            city="الإسكندرية",
            photo=photo(),
        )

    def test_governorates_and_campaign_photo(self):
        for page in ("people", "favorites", "new", f"invite/{self.creator.pk}"):
            response = self.client.get(f"/panel/{page}/")
            self.assertContains(response, "data-governorates=")
            self.assertContains(response, 'value="القاهرة"')
        self.assertContains(
            self.client.get("/panel/people/", {"city": "الإسكندرية"}),
            'data-go="person/',
        )
        self.assertNotContains(
            self.client.get("/panel/people/", {"city": "القاهرة"}), 'data-go="person/'
        )
        fields = dict(
            title="Test",
            description="Video",
            city="القاهرة",
            category=1,
            price=500,
            kind="Review",
            delivery=timezone.localdate() + timedelta(days=14),
            quantity=1,
            photo=photo(),
        )
        self.client.post("/panel/new/", fields)
        campaign = Campaign.objects.get()
        self.assertEqual(campaign.city, "القاهرة")
        before = campaign.photo
        self.client.post(
            f"/panel/edit/{campaign.pk}/", dict(fields, photo=photo(), city="أسوان")
        )
        campaign.refresh_from_db()
        self.assertEqual(campaign.city, "أسوان")
        self.assertFalse(before.storage.exists(before.name))
        self.assertTrue(campaign.photo.storage.exists(campaign.photo.name))

    def test_replace_clip_validates_first_and_leaves_other_samples(self):
        self.client.force_login(self.creator.user)
        clip = Clip.objects.create(creator=self.creator, video=video(), visible=False)
        other = Clip.objects.create(creator=self.creator, video=video())
        before = clip.video
        path = "/panel/profile/"
        self.client.post(
            path,
            dict(replace_clip=clip.pk, video=SimpleUploadedFile("bad.mp4", b"invalid")),
        )
        self.assertTrue(before.storage.exists(before.name))
        self.client.post(path, dict(replace_clip=clip.pk, video=video()))
        clip.refresh_from_db()
        self.assertFalse(clip.visible)
        self.assertFalse(before.storage.exists(before.name))
        self.assertTrue(clip.video.storage.exists(clip.video.name))
        self.assertTrue(other.video.storage.exists(other.video.name))
        self.assertEqual(Clip.objects.count(), 2)
        self.client.post(path, dict(clip=other.pk))
        self.assertFalse(other.video.storage.exists(other.video.name))

    def test_commit_and_rollback(self):
        for member in (self.creator, self.brand):
            before = member.photo
            with transaction.atomic():
                member.photo = photo()
                member.save()
                self.assertTrue(before.storage.exists(before.name))
                transaction.set_rollback(True)
            member.refresh_from_db()
            self.assertEqual(member.photo.name, before.name)
            self.assertTrue(before.storage.exists(before.name))
            member.photo = photo()
            member.save()
            self.assertFalse(before.storage.exists(before.name))
            self.assertTrue(member.photo.storage.exists(member.photo.name))

    def test_stale_edit_does_not_remove_new_upload(self):
        original = Profile.objects.create(
            user=get_user_model().objects.create_user("existing"),
            name="Existing",
            role="creator",
        )
        stale = Profile.objects.get(pk=original.pk)
        original.photo = photo()
        original.save()
        stale.bio = "Changed"
        stale.save()
        original.refresh_from_db()
        self.assertTrue(original.photo)
        self.assertTrue(original.photo.storage.exists(original.photo.name))

    def test_shared_file_survives_until_last_reference_is_replaced(self):
        shared = self.creator.photo
        Profile.objects.filter(pk=self.brand.pk).update(photo=shared.name)
        self.creator.photo = photo()
        self.creator.save()
        self.assertTrue(shared.storage.exists(shared.name))
        self.brand.refresh_from_db()
        self.brand.photo = photo()
        self.brand.save()
        self.assertFalse(shared.storage.exists(shared.name))

    def test_multiple_samples(self):
        self.client.force_login(self.creator.user)
        path = "/panel/profile/"

        def send(*files):
            return self.client.post(path, {"upload": "", "video": list(files)})

        self.assertContains(self.client.get(path), 'multiple data-slots="3"')
        send(video())
        first = self.creator.clip_set.get()
        send(video(), SimpleUploadedFile("bad.mp4", b"broken"))
        send(video(), video(), video())
        self.assertEqual(self.creator.clip_set.count(), 1)
        self.assertRedirects(
            send(video(), video()), path + "#portfolio", fetch_redirect_response=False
        )
        self.assertEqual(self.creator.clip_set.count(), 3)
        first.refresh_from_db()
        self.assertNotContains(self.client.get(path), "id=uploadSample")

    def test_three_video_limit_and_replacement(self):
        self.client.force_login(self.creator.user)
        path = "/panel/profile/"
        for _ in range(4):
            self.client.post(path, {"upload": "1", "video": video()})
        self.assertEqual(self.creator.clip_set.count(), 3)
        page = self.client.get(path)
        self.assertNotContains(page, "id=uploadSample")
        self.assertContains(page, "name=replace_clip", count=3)
        clip = self.creator.clip_set.first()
        before = clip.video.name
        self.client.post(path, {"replace_clip": clip.pk, "video": video()})
        clip.refresh_from_db()
        self.assertNotEqual(clip.video.name, before)
        self.assertEqual(self.creator.clip_set.count(), 3)
        self.client.post(path, {"clip": clip.pk})
        self.assertContains(self.client.get(path), "id=uploadSample")
        self.client.post(path, {"upload": "1", "video": video()})
        self.assertEqual(self.creator.clip_set.count(), 3)

    def test_concurrent_last_slot(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections

        for _ in range(2):
            Clip.objects.create(creator=self.creator, video=video())
        barrier = Barrier(2)

        def add():
            try:
                barrier.wait(timeout=10)
                return Clip.add_sample(self.creator, video()) is not None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: add(), range(2)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.creator.clip_set.count(), 3)

    def test_social_links_for_creator(self):
        self.client.force_login(self.creator.user)
        path = "/panel/profile/"
        fields = dict(
            name="Creator",
            phone=self.creator.phone,
            category=1,
            experience="new",
            city="القاهرة",
            instagram="@studio",
            tiktok="@demo",
            youtube="youtube.com/@artist?si=extra",
            facebook="https://www.facebook.com/profile.php?id=123",
        )
        self.client.post(path, fields)
        self.creator.refresh_from_db()
        self.assertEqual(
            self.creator.social_links["instagram"], "https://www.instagram.com/studio"
        )
        self.assertEqual(
            self.creator.social_links["youtube"], "https://youtube.com/@artist"
        )
        self.assertEqual(
            self.creator.social_links["tiktok"], "https://www.tiktok.com/@demo"
        )
        self.assertEqual(self.creator.social_links["facebook"], fields["facebook"])
        bad = self.client.post(
            path, dict(fields, instagram="https://instagram.com.example.org/test")
        )
        self.assertTrue(bad.context["form"].errors.get("instagram"))
        self.client.force_login(self.brand.user)
        self.assertNotContains(
            self.client.get(f"/panel/person/{self.creator.pk}/"),
            "https://www.instagram.com/studio",
        )
        self.client.force_login(self.creator.user)
        self.client.post(path, dict(fields, instagram=""))
        self.creator.refresh_from_db()
        self.assertNotIn("instagram", self.creator.social_links)

    def test_video_boundary(self):
        from django.test import RequestFactory
        from .views import editor

        for size, valid in [(200 * 1024**2, True), (200 * 1024**2 + 1, False)]:
            request = RequestFactory().post("/", {"video": video()})
            request.FILES["video"].size = size
            self.assertEqual(editor(request, Clip, "video").is_valid(), valid)

    def test_mobile_upload_retry(self):
        self.client.force_login(self.creator.user)

        def upload(f):
            return self.client.post(
                "/panel/profile/",
                {"upload": "1", "video": f},
                HTTP_X_TALLA_UPLOAD="1",
                HTTP_X_UPLOAD_KEY="attempt",
            )

        self.assertEqual(
            upload(SimpleUploadedFile("bad.mp4", b"invalid")).status_code, 400
        )
        for _ in range(2):
            self.assertEqual(upload(video())["X-Talla-Saved"], "1")
        self.assertEqual(Clip.objects.filter(creator=self.creator).count(), 1)
