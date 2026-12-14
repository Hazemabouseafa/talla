from django.conf import settings
from django.http import HttpResponseRedirect


class CanonicalHostMiddleware:
    """Keep sessions and Google OAuth on a single HTTPS origin."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host()
        if settings.SECURE_SSL_REDIRECT and (
            host != settings.HOST or not request.is_secure()
        ):
            return HttpResponseRedirect(
                "https://" + settings.HOST + request.get_full_path()
            )
        return self.get_response(request)
