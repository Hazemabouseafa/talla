from django.conf import settings
from django.http import HttpResponseRedirect
from django.http.request import split_domain_port


class PreviewMiddleware:
    """Allow anonymous public previews on a configured HTTP hostname."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host, _ = split_domain_port(request.get_host())
        if settings.SECURE_SSL_REDIRECT:
            primary = settings.HOST
            if not request.is_secure():
                public = request.path in ("/", "/health/") or request.path.startswith(
                    "/static/"
                )
                if (
                    host not in settings.HTTP_PREVIEW_HOSTS
                    or not public
                    or request.method not in ("GET", "HEAD")
                ):
                    return HttpResponseRedirect(
                        "https://" + primary + request.get_full_path()
                    )
                request.COOKIES = {}
                request.preview_url = "https://" + primary + "/"
        return self.get_response(request)
