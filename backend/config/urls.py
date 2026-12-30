import posixpath

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import Http404
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

urlpatterns = [
    # API v1
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/zev/", include("zev.urls")),
    path("api/v1/price-feed/", include("tariffs.price_feed.urls")),
    path("api/v1/tariffs/", include("tariffs.urls")),
    path("api/v1/metering/", include("metering.urls")),
    path("api/v1/invoices/", include("invoices.urls")),
    # Unauthenticated by design — see invoices/urls_public.py.
    path("api/v1/public/", include("invoices.urls_public")),
    # Unauthenticated by design — see zev/urls_public.py.
    path("api/v1/public/", include("zev.urls_public")),
    path("api/v1/audit/", include("audit.urls")),
    path("api/v1/exports/", include("exports.urls")),
    path("api/v1/backups/", include("backups.urls")),
    path("api/v1/feasibility/", include("feasibility.urls")),
    path("api/v1/mcp/", include("mcp_server.urls")),
    path("api/v1/analytics/", include("analytics.urls")),
    path("api/v1/notifications/", include("notifications.urls")),
    path("api/v1/inbox/", include("inbox.urls")),
    path("api/v1/installation-reporting/", include("installation_reporting.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
]
if settings.ADMIN_ENABLED:
    urlpatterns.insert(0, path("admin/", admin.site.urls))
if settings.API_DOCS_ENABLED:
    urlpatterns += [
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
        path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    ]


def serve_dev_media(request, path, **kwargs):
    # Job IDs appear in audit logs. Even in development their ZIPs must
    # go through the authenticated download and expiry checks.
    if posixpath.normpath("/" + path).lstrip("/").startswith("exports/"):
        raise Http404
    return serve(request, path, **kwargs)


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, view=serve_dev_media, document_root=settings.MEDIA_ROOT)
