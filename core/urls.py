from django.urls import include, path

from .views import live_notices, record_play, verify_all
from .google import setup, sign_in
from .readiness import health
from .landing import photo
from .showreel import sample
from .views import dashboard, home, policy, media, payment_updates, proof, review

from django.views.generic import TemplateView
from .guides import guide, sitemap, robots

urlpatterns = [
    path("ugc/<slug:slug>/", guide),
    path("robots.txt", robots),
    path("sitemap.xml", sitemap),
    path(
        "sw.js",
        TemplateView.as_view(
            template_name="sw.js", content_type="application/javascript"
        ),
    ),
    path("", home),
    path("samples/<int:pk>/<slug:version>.<str:kind>", sample),
    path("featured/<int:pk>/", photo),
    path("privacy/", policy, {"page": "privacy"}),
    path("terms/", policy, {"page": "terms"}),
    path("cookies/", policy, {"page": "cookies"}),
    path("health/", health),
    path("setup/google/", setup),
    path("accounts/google/login/", sign_in),
    path("accounts/", include("allauth.urls")),
    path("panel/", dashboard),
    path("panel/verify/all/", verify_all),
    path("panel/live/notices/", live_notices),
    path("panel/play/<int:pk>/", record_play),
    path("panel/payments/updates/", payment_updates),
    path("panel/<str:page>/", dashboard),
    path("panel/<str:page>/<int:pk>/", dashboard),
    path("proof/<int:pk>/", proof),
    path("review/<int:pk>/", review),
    path("files/<str:kind>/<int:pk>/", media),
]
