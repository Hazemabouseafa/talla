from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from .models import Site


@never_cache
def health(request):
    try:
        Site.objects.exists()
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
