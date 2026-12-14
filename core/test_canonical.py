from urllib.parse import parse_qs, urlsplit

from django.test import TestCase, override_settings


@override_settings(
    SECURE_SSL_REDIRECT=True,
    ALLOWED_HOSTS=["talla.cc", "www.talla.cc", "server.test"],
    GOOGLE_CLIENT_ID="test.apps.googleusercontent.com",
    GOOGLE_CLIENT_SECRET="test-only",
)
class CanonicalLoginTests(TestCase):
    def test_redirect_before_login(self):
        for host in ("www.talla.cc", "server.test", "talla.cc:8000"):
            for path in ("/", "/panel/", "/setup/google/?lang=ar"):
                response = self.client.get(path, HTTP_HOST=host, secure=True)
                self.assertEqual(response.url, "https://talla.cc" + path)
        response = self.client.get("/", HTTP_HOST="talla.cc")
        self.assertEqual(response.url, "https://talla.cc/")

    def test_google_redirect_uri_for_both_roles(self):
        for role in ("creator", "brand"):
            response = self.client.post(
                "/accounts/google/login/",
                {"role": role},
                HTTP_HOST="talla.cc",
                HTTP_X_FORWARDED_PROTO="https",
            )
            target = urlsplit(response.url)
            self.assertEqual(target.hostname, "accounts.google.com")
            self.assertEqual(
                parse_qs(target.query)["redirect_uri"],
                ["https://talla.cc/accounts/google/login/callback/"],
            )
