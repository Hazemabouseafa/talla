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
