from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Site


@override_settings(SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["testserver"])
class CreatorGuideTests(TestCase):
    def setUp(self):
        Site.objects.create(pk=1)
        self.client.force_login(get_user_model().objects.create_user("new_member"))

    def signup(self, role):
        return self.client.post(
            "/panel/", dict(role=role, name="Nour", phone="01012345678")
        )

    def test_brand_keeps_dashboard(self):
        self.assertEqual(self.signup("brand").url, "/panel/")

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
