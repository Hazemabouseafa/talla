from django.conf import settings
from django.http import HttpResponseRedirect
from django.http.request import split_domain_port


class PreviewMiddleware:
    """Allow anonymous public previews on a configured secondary HTTP hostname."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host, _ = split_domain_port(request.get_host())
        if settings.SECURE_SSL_REDIRECT:
            primary = settings.HOST
            public = request.method in ("GET", "HEAD") and (
                request.path in ("/", "/health/") or request.path.startswith("/static/")
            )
            alias = host != primary
            if (
                host == "www." + primary
                or (alias and not public)
                or (not alias and not request.is_secure())
            ):
                return HttpResponseRedirect(
                    "https://" + primary + request.get_full_path()
                )
            if alias:
                request.COOKIES = {}
                request.preview_url = "https://" + primary + "/"
        return self.get_response(request)
