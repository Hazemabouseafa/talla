import base64
import hashlib
import hmac

from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialApp
from cryptography.fernet import Fernet
from django import forms
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .models import GoogleConfig


def vault():
    key = hmac.new(
        settings.SECRET_KEY.encode(), b"talla/google-config/v1", hashlib.sha256
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def config():
    return GoogleConfig.objects.filter(pk=1).first()


def enabled():
    return bool(
        config() or (settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)
    )


def owner():
    if settings.ADMIN_EMAIL:
        return settings.ADMIN_EMAIL
    o = config()
    return o.owner if o else ""


class GoogleAdapter(DefaultSocialAccountAdapter):
    def list_apps(self, request, provider=None, client_id=None):
        if provider not in (None, "google"):
            return []
        obj = config()
        cid = obj.client_id if obj else settings.GOOGLE_CLIENT_ID
        if not cid or (client_id and client_id != cid):
            return []
        secret = (
            vault().decrypt(bytes(obj.sealed)).decode()
            if obj
            else settings.GOOGLE_CLIENT_SECRET
        )
        return (
            [SocialApp(provider="google", name="Talla", client_id=cid, secret=secret)]
            if secret
            else []
        )


class GoogleForm(forms.Form):
    email = forms.EmailField(label="بريد Google الخاص بمدير الموقع")
    client_id = forms.RegexField(
        regex=r"^[a-zA-Z0-9._-]+\.apps\.googleusercontent\.com$",
        max_length=255,
        label="Client ID",
        error_messages={"invalid": "انسخ معرّف تطبيق الويب كاملًا من Google."},
        widget=forms.TextInput(attrs={"dir": "ltr", "autocomplete": "off"}),
    )
    secret = forms.CharField(
        label="Client Secret",
        min_length=8,
        max_length=512,
        widget=forms.PasswordInput(
            attrs={"dir": "ltr", "autocomplete": "new-password"}
        ),
    )
    code = forms.CharField(
        label="رمز التهيئة من إعدادات الخادم",
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
        max_length=512,
    )

    def __init__(self, request, initial_setup=False):
        current = config()
        email = owner()
        super().__init__(
            request.POST if request.method == "POST" else None,
            initial={
                "client_id": current.client_id
                if current
                else settings.GOOGLE_CLIENT_ID,
                "email": email,
            },
        )
        self.fields["email"].disabled = bool(email)
        if not initial_setup:
            del self.fields["code"]

    def clean_code(self):
        value = self.cleaned_data["code"]
        if not hmac.compare_digest(value.encode(), settings.SETUP_CODE.encode()):
            raise forms.ValidationError("راجع رمز التهيئة.")
        return value

    def store(self, first=False):
        d = self.cleaned_data
        obj = GoogleConfig(
            pk=1,
            owner=d["email"].lower(),
            client_id=d["client_id"],
            sealed=vault().encrypt(d["secret"].encode()),
        )
        obj.save(force_insert=first)


def google_context(request, first=False):
    return {
        "google_form": GoogleForm(request, first),
        "callback": request.build_absolute_uri("/accounts/google/login/callback/"),
        "configured": enabled(),
    }


@never_cache
@sensitive_post_parameters("secret", "code")
def setup(request):
    if enabled():
        return redirect("/panel/google/" if request.user.is_authenticated else "/")
    if len(settings.SETUP_CODE) < 32 or not settings.ADMIN_EMAIL:
        raise Http404
    ctx = google_context(request, True)
    f = ctx["google_form"]
    if f.is_valid():
        with transaction.atomic():
            f.store(first=True)
        messages.success(request, "تم حفظ الإعدادات. جرّب الدخول بحساب المدير.")
        return redirect("/")
    return render(request, "setup.html", ctx)


def sign_in(request):
    from allauth.socialaccount.providers.google.views import oauth2_login

    if not enabled() or request.method != "POST":
        return redirect("/")
    request.session["requested_role"] = request.POST.get("role", "")
    from .models import CATEGORIES

    request.session.pop("discover_category", None)
    category = request.POST.get("discover_category")
    if request.POST.get("role") == "brand" and category in {
        str(k) for k, _ in CATEGORIES
    }:
        request.session["discover_category"] = category
    if request.POST.get("role") == "brand":
        from .insights import track

        track(request, "click")
    return oauth2_login(request)
