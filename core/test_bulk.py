from allauth.socialaccount.models import SocialAccount
from django.test import TestCase, override_settings
from .models import Event, Profile, User, Site


@override_settings(
    SECURE_SSL_REDIRECT=False,
    ALLOWED_HOSTS=["testserver"],
    ADMIN_EMAIL="owner@example.test",
)
class BulkTests(TestCase):
    def setUp(self):
        Site.objects.create(pk=1)
        owner = User.objects.create_user("owner")
        SocialAccount.objects.create(
            user=owner,
            provider="google",
            uid="owner",
            extra_data={"email": "owner@example.test", "email_verified": True},
        )
        self.client.force_login(owner)
        self.path = "/panel/people/"
        self.pending = [self.member(i) for i in range(54)]
        self.blocked = self.member(55, "blocked")
        self.brand = self.member(56, "active", "brand")

    def member(self, n, state="pending", role="creator"):
        return Profile.objects.create(
            user=User.objects.create_user(f"user{n}"),
            role=role,
            name=f"Member {n}",
            state=state,
            city="الجيزة" if n else "القاهرة",
        )

    def test_bulk_scoped_to_creator_and_state(self):
        self.assertContains(self.client.get(self.path), "activateCreators")
        data = {
            "confirm_activation": "yes",
            "creator_selection": [f"pending:{p.pk}" for p in self.pending]
            + [f"blocked:{self.blocked.pk}"],
        }
        self.client.post(self.path + "?city=القاهرة", data)
        self.assertEqual(
            Profile.objects.filter(role="creator", state="active").count(), 1
        )
        self.client.post(self.path, data)
        self.client.post(self.path, data)
        self.assertEqual(
            Profile.objects.filter(role="creator", state="active").count(), 54
        )
        self.assertEqual(Event.objects.filter(kind="notice").count(), 54)
        self.blocked.refresh_from_db()
        self.assertEqual(self.blocked.state, "blocked")
        self.client.post(self.path, dict(data, include_inactive="yes"))
        self.blocked.refresh_from_db()
        self.assertEqual(self.blocked.state, "active")

    def test_non_admin_cannot_activate(self):
        self.client.force_login(self.brand.user)
        self.assertNotContains(self.client.get(self.path), "activateCreators")
        self.assertEqual(
            self.client.post(
                self.path,
                {
                    "confirm_activation": "yes",
                    "creator_selection": f"pending:{self.pending[0].pk}",
                },
            ).status_code,
            403,
        )
        self.assertEqual(Profile.objects.filter(state="pending").count(), 54)

    def test_all_verification_is_scoped_to_preview(self):
        path = "/panel/verify/all/"
        reserved = self.member(59, "active", "brand")
        reserved.reserved_email = "reserved@example.test"
        reserved.save()
        self.pending[0].verified = True
        self.pending[0].save()
        stats = self.client.get("/panel/").context["verification"]
        self.assertEqual((stats["creators"], stats["brands"]), (54, 1))
        later = self.member(60)
        data = {"snapshot": stats["snapshot"], "confirm": "yes"}
        self.client.post(path, {**data, "snapshot": "invalid"})
        self.assertEqual(Profile.objects.filter(verified=True).count(), 1)
        self.client.post(path, data)
        self.client.post(path, data)
        self.assertEqual(Event.objects.filter(kind="notice").count(), 55)
        self.assertTrue(Profile.objects.get(pk=self.brand.pk).verified)
        self.assertEqual(Profile.objects.get(pk=self.blocked.pk).state, "blocked")
        self.assertEqual(
            set(Profile.objects.filter(verified=False).values_list("pk", flat=True)),
            {reserved.pk, later.pk},
        )
        self.client.force_login(self.brand.user)
        self.assertEqual(self.client.post(path, data).status_code, 403)
        self.assertNotContains(self.client.get("/panel/"), "verifyAllDialog")

    def test_report_links_use_submitting_profile(self):
        for member in (self.pending[0], self.brand):
            Event.objects.create(actor=member.user, kind="report", title="Report")
        for page in ("/panel/", "/panel/reports/", "/panel/history/"):
            response = self.client.get(page)
            for member in (self.pending[0], self.brand):
                url = f"/panel/person/{member.pk}/"
                self.assertContains(response, f'class="reportAuthor" href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.brand.user)
        self.assertNotContains(self.client.get("/panel/reports/"), "reportAuthor")

    def test_missing_report_actor_keeps_title(self):
        Event.objects.create(kind="report", title="Former member")
        response = self.client.get("/panel/reports/")
        self.assertContains(response, "Former member")
        self.assertNotContains(response, "reportAuthor")

    def test_filter_scoped_verification_and_reminder(self):
        first, second = self.pending[:2]
        Profile.objects.filter(pk=second.pk).update(photo="portfolio/file.jpg")
        page = self.path + "?missing=photo&verified=no"
        self.assertNotContains(
            self.client.get(page), f'value="{second.pk}" aria-label="تحديد'
        )
        res = self.client.post(
            page,
            dict(
                bulk_action="verify",
                creator_selection=[first.pk, second.pk, self.brand.pk],
            ),
        )
        self.assertEqual(res.context["target_count"], 1)
        self.client.post(
            page, dict(approval=res.context["confirmation"], confirm="yes")
        )
        self.assertEqual(list(Profile.objects.filter(verified=True)), [first])
        page = self.path + "?verified=yes&missing=neither"
        res = self.client.post(page, dict(bulk_action="remind", all_results="yes"))
        for _ in range(2):
            self.client.post(
                page, dict(approval=res.context["confirmation"], confirm="yes")
            )
        self.assertEqual(Event.objects.filter(target=first, kind="notice").count(), 1)
        self.assertIn("فيديو", Event.objects.get(target=first).message)

    def test_bulk_whatsapp_is_scoped(self):
        from .models import WhatsAppConfig, WhatsAppJob

        WhatsAppConfig.objects.create(pk=1, sealed=b"test", enabled=True)
        for i, p in enumerate(self.pending[:3]):
            Profile.objects.filter(pk=p.pk).update(
                state="active", phone=f"20100000000{i}", wa_updates=i != 1
            )
        res = self.client.post(
            self.path,
            dict(
                bulk_action="wa",
                creator_selection=[p.pk for p in self.pending[:2]],
                mode="template",
                template="reminder",
                language="ar",
                body="{link}",
            ),
        )
        self.assertEqual(res.context["target_count"], 1)
        self.assertFalse(WhatsAppJob.objects.exists())
        self.client.post(
            self.path, dict(approval=res.context["confirmation"], confirm="yes")
        )
        self.assertEqual(WhatsAppJob.objects.get().recipient_id, self.pending[0].pk)

    def test_landing_settings(self):
        from .landing import DEFAULT
        from .models import Clip
        from .test_uploads import photo
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            p = self.pending[0]
            p.state = "active"
            p.bio = "test"
            p.phone = "201000000000"
            p.name = "نور عادل"
            p.photo = photo()
            p.save()
            Clip.objects.create(creator=p, video="portfolio/movie.mp4")
            res = self.client.post(
                self.path + "?missing=ready",
                dict(bulk_action="feature", all_results="yes"),
            )
            self.client.post(
                self.path + "?missing=ready",
                dict(approval=res.context["confirmation"], confirm="yes"),
            )
            self.assertContains(self.client.get("/panel/landing/"), "نور عادل")
            self.client.post(
                "/panel/landing/",
                dict(
                    DEFAULT,
                    headline="لكل موهبة فرصة،",
                    accent="ولكل براند طلّة.",
                    intro="طلّة",
                    brands_on=False,
                ),
            )
            self.client.force_login(p.user)
            self.assertNotContains(self.client.get("/panel/profile/"), "showcase_ok")
            self.assertContains(self.client.get("/panel/profile/"), "wa_invites")
            self.client.logout()
            res = self.client.get("/")
            self.assertContains(res, "ولكل براند طلّة.")
            self.assertNotContains(res, "براند مسجّل")
            url = f"/featured/{p.pk}/"
            self.assertContains(res, url)
            self.assertNotContains(res, "نور عادل")
            self.assertNotContains(res, p.phone)
            self.assertEqual(self.client.get(url).status_code, 200)
            self.client.force_login(User.objects.get(username="owner"))
            preview = self.client.post(
                self.path, dict(bulk_action="remove", creator_selection=[p.pk])
            )
            self.client.post(
                self.path, dict(approval=preview.context["confirmation"], confirm="yes")
            )
            self.client.logout()
            self.assertNotContains(self.client.get("/"), url)
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_public_sample(self):
        import shutil, subprocess, tempfile
        from pathlib import Path
        from django.core.files.uploadedfile import SimpleUploadedFile
        from core import showreel

        if not shutil.which("ffmpeg"):
            self.skipTest("requires ffmpeg")
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            path = Path(tmp) / "test.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=teal:s=180x320:r=12",
                    "-t",
                    "1",
                    "-c:v",
                    "libx264",
                    str(path),
                ],
                check=True,
            )
            p = self.pending[0]
            p.state = "active"
            p.save()
            c = showreel.Clip.objects.create(
                creator=p, video=SimpleUploadedFile("test.mp4", path.read_bytes())
            )
            fields = {
                f"{g}_{n}": ""
                for g, k in showreel.SLOTS.items()
                for n in range(1, k + 1)
            }
            self.client.post(
                "/panel/landing/", dict(fields, curate="1", hero_1=showreel.key(c))
            )
            showreel.prepare()
            c.refresh_from_db()
            self.assertTrue(c.preview_name.startswith("showcase/"))
            url = f"/samples/{c.pk}/{c.preview_name.split('/')[-1]}.mp4"
            self.client.logout()
            self.assertContains(self.client.get("/"), url)
            resp = self.client.get(url, HTTP_RANGE="bytes=0-99")
            self.assertEqual(resp.status_code, 206)
            self.assertEqual(len(b"".join(resp.streaming_content)), 100)
            self.client.force_login(User.objects.get(username="owner"))
            self.client.post("/panel/landing/", dict(fields, curate="1"))
            c.refresh_from_db()
            self.assertFalse(c.preview_name)
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_admin_metrics(self):
        from .models import Reach, Payment
        from django.utils import timezone

        Payment.objects.create(
            profile=self.brand,
            months=0,
            credits=2,
            egp=350,
            status="approved",
            reviewed=timezone.now(),
            reference="analytics",
        )
        Payment.objects.create(
            profile=self.brand,
            months=0,
            credits=1,
            egp=175,
            status="pending",
            reference="pending",
        )
        self.client.get("/?utm_source=instagram&utm_medium=paid&utm_campaign=hello")
        self.client.get("/ugc/egypt/")
        self.assertEqual(
            Reach.objects.filter(action="visit", source="instagram").count(), 1
        )
        result = self.client.get("/panel/insights/?days=7")
        self.assertContains(result, "instagram")
        self.assertEqual(result.context["rows"][0]["amount"], 350)
        self.assertEqual(len(result.context["rows"]), 7)
        self.client.force_login(self.brand.user)
        self.assertIn(self.client.get("/panel/insights/").status_code, [403, 404])
        self.assertContains(self.client.get("/panel/"), "phoneDock")

    def test_public_guides(self):
        import xml.etree.ElementTree as ET
        from .models import Reach

        self.client.logout()
        for slug in ("egypt", "beauty", "restaurants", "fashion", "prices"):
            url = "/ugc/" + slug + "/"
            page = self.client.get(url, HTTP_DNT="1")
            self.assertContains(page, "https://talla.cc" + url)
            self.assertNotContains(page, "/panel/person/")
            self.assertContains(page, "talla.webmanifest")
        self.assertFalse(Reach.objects.exists())
        self.assertEqual(len(ET.fromstring(self.client.get("/sitemap.xml").content)), 6)
        self.assertContains(self.client.get("/robots.txt"), "sitemap.xml")
        self.assertContains(self.client.get("/sw.js"), "notificationclick")
        self.assertEqual(self.client.get("/ugc/invalid/").status_code, 404)
