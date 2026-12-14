from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta
from io import BytesIO
import shutil, subprocess, zipfile

from allauth.socialaccount.models import SocialAccount
from PIL import Image
from django.core.management import call_command
from django.core.files import File
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from .models import Campaign, Clip, Deal, Event, Profile, Rating, Site, User, Impression
from .operations import backup, optimize, compress_photo
from .views import suggestions


@override_settings(
    SECURE_SSL_REDIRECT=False,
    ALLOWED_HOSTS=["testserver"],
    ADMIN_EMAIL="manager@example.test",
)
class StudioTests(TransactionTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(
            override_settings(
                MEDIA_ROOT=self.root / "uploads", BACKUP_ROOT=self.root / "archives"
            )
        )
        (self.root / "uploads").mkdir()
        Site.objects.create(pk=1)
        self.c = Profile.objects.create(
            user=User.objects.create_user("artist"),
            name="Artist",
            role="creator",
            price=200,
        )
        self.b = Profile.objects.create(
            user=User.objects.create_user("store"), name="Studio", role="brand"
        )
        self.job = Campaign.objects.create(
            brand=self.b,
            title="Review",
            description="test",
            category=1,
            price=400,
            delivery=timezone.localdate() + timedelta(days=2),
        )
        self.client.force_login(self.b.user)

    def test_match_completion_and_ratings(self):
        self.assertEqual(
            list(suggestions(Profile.objects.filter(role="creator"), self.job)),
            [self.c],
        )
        self.c.price = 550
        self.c.save()
        self.assertFalse(suggestions(Profile.objects.all(), self.job))
        deal = Deal.objects.create(creator=self.c, campaign=self.job, status=3)
        url = f"/panel/deal/{deal.pk}/"
        self.assertEqual(self.client.post(url, {"stars": 4}).status_code, 403)
        self.client.post(url, {"finish": 1})
        self.client.force_login(self.c.user)
        self.assertContains(self.client.get("/panel/live/notices/?after=0"), "notices")
        self.assertEqual(self.client.post(url, {"stars": 4}).status_code, 403)
        self.client.post(url, {"finish": 1})
        self.client.post(url, {"stars": 4})
        self.client.post(url, {"stars": 5})
        self.client.force_login(self.b.user)
        self.client.post(url, {"stars": 5})
        self.assertEqual(Rating.objects.count(), 2)
        self.assertEqual(self.b.ratings.get().stars, 4)
        self.assertContains(self.client.get(url), "completion")

    def test_tracking_and_verification(self):
        path = f"/panel/person/{self.c.pk}/"
        clip = Clip.objects.create(creator=self.c, video="portfolio/example.mp4")
        self.assertEqual(self.client.post(path, {"verify": "yes"}).status_code, 403)
        for _ in range(2):
            self.assertContains(self.client.get(path), "data-play=")
            self.client.post(f"/panel/play/{clip.pk}/")
        self.assertEqual(Impression.objects.count(), 2)
        self.assertEqual(self.client.get("/panel/storage/").status_code, 404)
        admin = User.objects.create_user("manager")
        SocialAccount.objects.create(
            user=admin,
            provider="google",
            uid="admin",
            extra_data=dict(email="manager@example.test", email_verified=True),
        )
        self.client.force_login(admin)
        self.client.post(path, {"verify": "yes"})
        self.c.refresh_from_db()
        self.assertTrue(self.c.verified)
        self.assertEqual(self.client.get("/panel/storage/").status_code, 200)

    def test_backup_restore(self):
        self.c.photo = SimpleUploadedFile("portrait.png", b"test")
        self.c.save()
        saved = self.c.photo.name
        archive = backup()
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.read("uploads/" + saved), b"test")
            fixture = z.extract("data.json", self.root)
        call_command("flush", interactive=False, verbosity=0)
        self.assertFalse(Profile.objects.exists())
        call_command("loaddata", fixture, verbosity=0)
        self.assertEqual(Profile.objects.get(role="creator").photo.name, saved)
        self.assertEqual(Campaign.objects.get().brand.name, "Studio")

    def test_compression(self):
        data = BytesIO()
        Image.new("RGB", (2000, 2000)).save(data, "PNG")
        output = compress_photo(SimpleUploadedFile("photo.png", data.getvalue()))
        self.assertLess(output.size, len(data.getvalue()))
        if not shutil.which("ffmpeg"):
            self.skipTest("FFmpeg is not installed")
        original = self.root / "source.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=24",
                "-t",
                "1",
                "-c:v",
                "libx264",
                "-crf",
                "6",
                str(original),
            ],
            check=True,
        )
        with original.open("rb") as source:
            clip = Clip.objects.create(
                creator=self.c, video=File(source, name="source.mp4")
            )
        optimize(clip)
        clip.refresh_from_db()
        self.assertEqual(clip.video.name, clip.processed_name)
        self.assertLess(clip.video.size, original.stat().st_size)
