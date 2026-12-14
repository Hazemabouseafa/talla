from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Site


@override_settings(SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["testserver"])
class OnboardingTests(TestCase):
    def setUp(self):
        Site.objects.create(pk=1)
        self.client.force_login(get_user_model().objects.create_user("new_member"))

    def signup(self, role):
        return self.client.post(
            "/panel/", dict(role=role, name="Nour", phone="01012345678")
        )

    def test_brand_first_run(self):
        path = "/panel/profile/"
        self.assertEqual(self.signup("brand").url, path)
        self.assertContains(self.client.get(path), 'data-onboarding="start"')
        fields = dict(name="Store", phone="01012345678", bio="Fashion")
        invalid = self.client.post(path, {**fields, "phone": "invalid"})
        self.assertContains(invalid, 'data-onboarding="correct"')
        choice = self.client.post(path, fields, follow=True)
        self.assertContains(choice, "/panel/people/?guide=brand")
        self.assertContains(choice, "/panel/plans/?guide=brand")
        self.assertContains(self.client.get(path), 'data-onboarding=""')
        self.assertEqual(self.client.post(path, fields).url, path)
        self.assertEqual(
            self.client.get("/panel/new/?guide=brand").url, "/panel/plans/?guide=brand"
        )
        from .models import Profile
        from datetime import timedelta
        from django.utils import timezone

        Profile.objects.update(expiry=timezone.localdate() + timedelta(days=2))
        self.assertContains(
            self.client.get("/panel/?guide=choose"), "/panel/new/?guide=brand"
        )
        self.assertContains(
            self.client.get("/panel/new/?guide=brand"), 'data-guide-page="new"'
        )

    def test_creator_guide_resumes_after_save(self):
        path = "/panel/profile/"
        self.assertEqual(self.signup("creator").url, path)
        first = self.client.get(path)
        self.assertContains(first, 'data-onboarding="start"')
        self.assertContains(self.client.get(path), 'data-onboarding=""')
        fields = dict(
            name="Nour",
            phone="01012345678",
            category=1,
            experience="new",
            city="Cairo",
            creator_guide="1",
        )
        invalid = self.client.post(path, {**fields, "phone": "invalid"})
        self.assertContains(invalid, 'data-onboarding="correct"')
        saved = self.client.post(path, fields, follow=True)
        self.assertContains(saved, 'data-onboarding="video"')
        self.assertContains(self.client.get(path), 'data-onboarding=""')

    def test_creator_opportunity_guide(self):
        self.signup("creator")
        choice = self.client.get("/panel/?guide=choose")
        self.assertContains(choice, "حسابك محتاج اعتماد")
        for page in ("campaigns", "direct", "applications"):
            path = f"/panel/{page}/?guide=creator"
            self.assertContains(choice, path)
            self.assertContains(self.client.get(path), f'data-guide-page="{page}"')
        self.assertNotContains(self.client.get("/panel/direct/"), "data-guide-page")
