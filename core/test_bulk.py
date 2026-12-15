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
