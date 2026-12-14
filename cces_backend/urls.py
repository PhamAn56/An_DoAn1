"""Root URL configuration for CCES Backend."""
from __future__ import annotations

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health_view(_request):
    return JsonResponse({"service": "CCES Backend", "status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_view, name="cces-health"),
    path("api/", include("cces_app.urls")),
    path("", include("cces_app.web_urls")),
]
