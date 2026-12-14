import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from hosts import configured_hosts, public_host

BASE_DIR = Path(__file__).parent
SECRET_KEY = os.environ["SECRET_KEY"]
HOST = public_host()
if len(SECRET_KEY) < 50 or not HOST or "://" in HOST or "/" in HOST:
    raise ImproperlyConfigured(
        "Set a random SECRET_KEY of 50+ characters and a bare public hostname."
    )
DEBUG = False
ALLOWED_HOSTS = configured_hosts(HOST)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = ["https://" + HOST]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
# PreviewMiddleware gates these public paths before SecurityMiddleware.
SECURE_REDIRECT_EXEMPT = [r"^$", r"^health/$", r"^static/"]
ROOT_URLCONF = "core.urls"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "core",
]
MIDDLEWARE = [
    "core.preview.PreviewMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    dict(
        BACKEND="django.template.backends.django.DjangoTemplates",
        DIRS=[BASE_DIR / "templates"],
        APP_DIRS=True,
        OPTIONS={
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    )
]
DATABASES = {
    "default": dict(
        ENGINE="django.db.backends.postgresql",
        NAME="talla",
        USER="talla",
        PASSWORD=os.environ["POSTGRES_PASSWORD"],
        HOST=os.getenv("POSTGRES_HOST", "db"),
        PORT=os.getenv("POSTGRES_PORT", "5432"),
        CONN_MAX_AGE=60,
        CONN_HEALTH_CHECKS=True,
    )
}
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
MEDIA_ROOT = BASE_DIR / "private" / "uploads"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "Africa/Cairo"
USE_TZ = True
LOGIN_URL = "/"
LOGIN_REDIRECT_URL = "/panel/"
LOGOUT_REDIRECT_URL = "/"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
SOCIALACCOUNT_ONLY = True
SOCIALACCOUNT_PROVIDERS = {"google": {"SCOPE": ["profile", "email"]}}
SOCIALACCOUNT_ADAPTER = "core.google.GoogleAdapter"
ACCOUNT_EMAIL_VERIFICATION = "none"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
SETUP_CODE = os.getenv("TALLA_SETUP_CODE", "")
IPA = "https://ipn.eg/S/hazemabouseafa/instapay/8JdvXI"
SECURE_HSTS_SECONDS = 86400
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
if not ADMIN_EMAIL or "@" not in ADMIN_EMAIL:
    raise ImproperlyConfigured("ADMIN_EMAIL must be the owner's verified Google email.")
if bool(GOOGLE_CLIENT_ID) != bool(GOOGLE_CLIENT_SECRET):
    raise ImproperlyConfigured(
        "Supply both Google fields or leave both empty for initial setup."
    )
LANGUAGE_CODE = "ar"
