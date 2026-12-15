from allauth.socialaccount.models import SocialAccount
from django.test import TestCase, override_settings
from django.utils import timezone
from tempfile import TemporaryDirectory
from .models import Pack, Payment, Campaign, Chat, Deal, Profile, User, Site
from .credits import balance
from .test_uploads import photo


@override_settings(
    SECURE_SSL_REDIRECT=False,
    ALLOWED_HOSTS=["testserver"],
    ADMIN_EMAIL="owner@example.test",
)
class Credits(TestCase):
    def setUp(self):
        Site.objects.create(pk=1)
        self.owner = User.objects.create_user("owner")
        SocialAccount.objects.create(
            user=self.owner,
            provider="google",
            uid="owner",
            extra_data={"email": "owner@example.test", "email_verified": True},
        )
        self.b = Profile.objects.create(
            name="Studio",
            role="brand",
            user=User.objects.create_user("brand"),
            phone="201000000001",
        )
        self.c = Profile.objects.create(
            name="Artist Name",
            role="creator",
            user=User.objects.create_user("creator"),
            phone="201000000002",
            social_links={"instagram": "https://instagram.com/artist"},
        )
        self.camp = Campaign.objects.create(
            brand=self.b,
            title="test",
            category=1,
            price=100,
            delivery=timezone.localdate(),
        )
        self.x = Deal.objects.create(campaign=self.camp, creator=self.c)
        self.url = f"/panel/deal/{self.x.pk}/"
        self.client.force_login(self.b.user)

    def test_unlock(self):
        self.b.verified = True
        self.b.save()
        self.client.post(self.url, {"status": 3})
        self.assertNotContains(self.client.get(self.url), "wa.me/")
        self.assertEqual(balance(self.b), 1)
        for i in range(2):
            self.client.post(self.url, {"unlock": 1, "cost": 1})
        self.assertEqual(balance(self.b), 0)
        self.assertContains(self.client.get(self.url), "wa.me/" + self.c.phone)
        self.assertContains(self.client.get("/panel/contacts/"), self.c.name)
        self.assertContains(
            self.client.get(f"/panel/person/{self.c.pk}/"), "instagram.com/artist"
        )
        self.client.force_login(self.c.user)
        self.assertContains(self.client.get(self.url), "wa.me/" + self.b.phone)
        self.camp.pk = None
        self.camp._state.adding = True
        self.camp.direct = True
        self.camp.save()
        other = Deal.objects.create(campaign=self.camp, creator=self.c)
        self.client.post(f"/panel/deal/{other.pk}/", {"status": 3})
        other.refresh_from_db()
        self.assertEqual(other.status, 3)
        self.assertEqual(self.b.ledger.count(), 2)

    def test_no_chat(self):
        Chat.objects.create(sender=self.b, deal=self.x, body="private archive")
        self.assertEqual(self.client.get("/panel/inbox/").status_code, 404)
        self.assertEqual(self.client.get(self.url + "?thread=1").status_code, 404)
        self.assertNotContains(self.client.get(self.url), "private archive")
        self.assertEqual(
            self.client.post(self.url, dict(chat="hello")).status_code, 403
        )
        self.assertEqual(Chat.objects.count(), 1)

    def test_rounds(self):
        from datetime import timedelta

        path = self.url
        date = timezone.localdate() + timedelta(days=3)
        self.client.post(path, dict(status=6, counter=250, videos=3, delivery=date))
        v = self.x.offers.latest("pk")
        self.assertEqual(v.total, 750)
        self.assertContains(self.client.get("/panel/offers/"), "750")
        self.assertEqual(
            self.client.post(path, dict(status=3, version=v.pk)).status_code, 403
        )
        self.client.force_login(self.c.user)
        self.client.post(path, dict(status=6, counter=300, version=v.pk))
        last = self.x.offers.latest("pk")
        self.assertEqual(last.total, 900)
        self.assertEqual(last.delivery, date)
        self.client.force_login(self.b.user)
        self.client.post(path, dict(status=3, version=v.pk))
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 6)
        self.client.post(path, dict(status=3, version=last.pk))
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 7)
        Campaign.objects.update(price=500)
        self.assertContains(self.client.get(path), "900 جنيه")
        self.assertEqual(
            self.client.post(path, dict(status=6, counter=700)).status_code, 403
        )

    def test_decline_and_limits(self):
        Site.objects.update(rounds=1, change_price=False, reasons="غير مناسب")
        self.client.post(self.url, dict(status=6, counter=66, videos=99))
        self.assertEqual(self.x.offers.count(), 1)
        self.client.post(self.url, dict(status=6, counter=66, videos=2))
        latest = self.x.offers.latest("pk")
        self.assertEqual(latest.price, self.camp.price)
        self.client.force_login(self.c.user)
        self.assertEqual(
            self.client.post(
                self.url, dict(status=6, version=latest.pk, videos=1)
            ).status_code,
            403,
        )
        self.client.post(
            self.url, dict(status=4, version=latest.pk, reason="random text")
        )
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 6)
        self.client.post(
            self.url, dict(status=4, version=latest.pk, reason="غير مناسب")
        )
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 4)
        self.assertEqual(self.x.rejected_for, "غير مناسب")

    def test_moderation_rules(self):
        from .moderation import detect

        for text in [
            "٠١٠ ١٢٣٤ ٥٦٧٨",
            "صفر واحد صفر واحد اتنين تلاتة أربعة خمسة",
            "zero one two three four five six",
            "@name",
            "test@example.com",
            "wa.me/123",
            "https://t.me/channel",
            "instagram: creator",
            "رابط خاص",
        ]:
            self.assertTrue(detect(text, [], "رابط خاص"), text)
        self.assertTrue(detect("5678", ["1234", "010"], ""))
        self.assertFalse(detect("التسليم 25/12/2026", [], ""))
        self.assertTrue(detect("اربعة خمسة ستة سبعة", ["صفر واحد اتنين تلاتة"], ""))
        for text in [
            "1500 جنيه",
            "بكام الفيديو؟",
            "١٥٠٠",
            "يوم ١٢ الساعة ٥",
            "فيديو واحد و٣ صور",
        ]:
            self.assertFalse(detect(text, ["2000 جنيه"], ""), text)

    def test_creator_can_propose_once_before_brand_replies(self):
        self.client.force_login(self.c.user)
        self.client.post(self.url, dict(status=6, counter=700))
        latest = self.x.offers.latest("pk")
        self.assertEqual(latest.price, 700)
        self.assertEqual(
            self.client.post(
                self.url, dict(status=6, counter=800, version=latest.pk)
            ).status_code,
            403,
        )
        self.client.force_login(self.b.user)
        self.client.post(self.url, dict(status=3, version=latest.pk))
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 7)

    def test_admin_controls(self):
        self.assertEqual(self.client.get("/panel/moderation/").status_code, 404)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get("/panel/moderation/"), 'name="rounds"')
        self.client.post(
            "/panel/moderation/",
            dict(
                save_rules=1,
                rounds=4,
                video_limit=3,
                reasons="رفض",
                filter_chat="on",
                strike_limit=1,
                ban_hours=2,
                review_limit=2,
                blocked_terms="customword",
            ),
        )
        self.assertFalse(Site.objects.get().negotiate)
        self.client.force_login(self.b.user)
        self.assertNotContains(self.client.get(self.url), "name=counter")
        self.assertEqual(
            self.client.post(self.url, dict(status=6, counter=400)).status_code, 403
        )

    def test_pay(self):
        with TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            self.assertContains(self.client.get("/panel/plans/"), "name=package")
            self.client.post(
                "/panel/plans/",
                dict(
                    package=Pack.objects.create(units=5, price=349).pk,
                    reference="proof123",
                    receipt=photo(),
                ),
            )
            pay = Payment.objects.get()
            self.assertEqual(pay.egp, 349)
            self.assertEqual(balance(self.b), 0)
            self.client.force_login(self.owner)
            for i in range(2):
                self.client.post(
                    f"/review/{pay.pk}/", dict(decision="approve", confirmed="yes")
                )
            self.assertEqual(balance(self.b), 5)
            self.assertContains(self.client.get("/panel/credits/"), "349")
            self.client.post(
                "/panel/credits/",
                dict(adjust=1, brand=self.b.pk, delta=-2, reason="refund"),
            )
            self.assertEqual(balance(self.b), 3)

    def test_insufficient_expiry(self):
        self.client.post(self.url, dict(status=3))
        self.assertRedirects(
            self.client.post(self.url, dict(unlock=1, cost=1)), "/panel/plans/"
        )
        Deal.objects.update(until=timezone.now())
        self.client.get(self.url)
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 5)
        self.assertTrue(self.camp.available)

    def test_public_contact_filter(self):
        from .models import ChatIncident

        Site.objects.update(blocked_terms="forbiddenword")
        fields = dict(
            title="New",
            category=1,
            description="صفر واحد صفر واحد اتنين تلاتة أربعة",
            kind="Review",
            price=50,
            city="",
            delivery=timezone.localdate(),
            quantity=1,
        )
        for path in (
            "/panel/new/",
            f"/panel/invite/{self.c.pk}/",
            f"/panel/edit/{self.camp.pk}/",
        ):
            response = self.client.post(path, fields)
            self.assertIn("description", response.context["form"].errors)
        self.assertEqual(Campaign.objects.count(), 1)
        self.assertEqual(ChatIncident.objects.count(), 3)
        self.assertTrue(self.b.chatguard.restricted)
        self.client.force_login(self.c.user)
        data = dict(
            name="Artist",
            phone=self.c.phone,
            category=1,
            experience="new",
            city="القاهرة",
            bio="forbiddenword",
            instagram="@artist",
        )
        response = self.client.post("/panel/profile/", data)
        self.assertIn("bio", response.context["form"].errors)
        self.client.post("/panel/profile/", dict(data, bio="الفيديو 1500 جنيه"))
        self.c.refresh_from_db()
        self.assertEqual(self.c.bio, "الفيديو 1500 جنيه")
        self.assertIn("instagram", self.c.social_links)
        self.camp.direct = True
        self.camp.save()
        self.client.post(self.url, dict(status=6, counter=300, note="forbiddenword"))
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 0)

    def test_legacy_fields_and_creator_photo(self):
        Profile.objects.filter(pk=self.c.pk).update(
            bio="واتساب 01012345678", photo="portfolio/old.png"
        )
        response = self.client.get(f"/panel/person/{self.c.pk}/")
        self.assertNotContains(response, "01012345678")
        self.assertContains(response, "object-fit:contain")
        self.assertContains(self.client.get("/panel/people/"), "object-fit:contain")
        Campaign.objects.update(description="@contact_old")
        self.client.force_login(self.c.user)
        self.assertNotContains(self.client.get(self.url), "@contact_old")

    def test_free_invitation_and_limit(self):
        Site.objects.update(daily=1)
        path = f"/panel/invite/{self.c.pk}/"
        fields = dict(
            title="New",
            category=1,
            description="description",
            kind="Review",
            price=50,
            city="",
            delivery=timezone.localdate(),
        )
        self.client.post(path, fields)
        self.client.post(path, fields)
        x = Deal.objects.get(campaign__direct=True)
        path = f"/panel/deal/{x.pk}/"
        self.client.force_login(self.c.user)
        self.client.post(path, {"status": 3})
        x.refresh_from_db()
        self.assertEqual(x.status, 7)
        self.assertEqual(
            self.client.post(path, {"unlock": 1, "cost": 1}).status_code, 403
        )
        self.client.force_login(self.b.user)
        self.client.post("/panel/new/", dict(fields, quantity=1))
        self.assertTrue(Campaign.objects.filter(direct=False, title="New").exists())

    def test_admin_offers(self):
        self.assertEqual(self.client.get("/panel/credits/").status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(
            "/panel/credits/",
            dict(pack="", units=2, price=123, enabled="on", code="special"),
        )
        self.client.post(
            "/panel/plans/", dict(hours=24, welcome=2, daily=10, live_limit=2)
        )
        self.assertEqual(Site.objects.get().hours, 24)
        self.client.force_login(self.b.user)
        self.assertNotContains(self.client.get("/panel/plans/"), "SPECIAL")
        self.assertContains(self.client.get("/panel/plans/?code=special"), "123 جنيه")
        self.assertEqual(self.client.post(self.url, dict(chat="test")).status_code, 403)
