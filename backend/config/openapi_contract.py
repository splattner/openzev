"""URLconf and settings for the checked OpenAPI snapshot."""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import URLResolver

from .urls import urlpatterns as live_urlpatterns

# Reuse the mounted resolvers, so new routes and prefix changes are reflected in the snapshot.
CONTRACT_APPS = ("inbox.urls", "notifications.urls")
mounted_apps = {
    getattr(pattern.urlconf_module, "__name__", None): pattern
    for pattern in live_urlpatterns
    if isinstance(pattern, URLResolver)
}
for app in (*CONTRACT_APPS, "tariffs.urls"):
    if app not in mounted_apps:
        raise ImproperlyConfigured(f"The OpenAPI contract expects {app} to be mounted as a module URLconf.")

# Only these tariff operations have checked request and response schemas so far.
tariffs = mounted_apps["tariffs.urls"]
TARIFF_ROUTES = {
    "elcom-advisory",
    "tariff-list", "tariff-detail", "tariff-demand", "tariff-list-series", "tariff-period-list", "tariff-period-detail",
    "vse-tariff-import-preview", "vse-tariff-import-apply",
}


def tariff_patterns(routes):
    selected = [route for route in routes if route.name in TARIFF_ROUTES]
    missing = TARIFF_ROUTES - {route.name for route in selected}
    if missing:
        raise ImproperlyConfigured(f"Missing OpenAPI tariff routes: {', '.join(sorted(missing))}")
    return selected


urlpatterns = [
    *(mounted_apps[app] for app in CONTRACT_APPS),
    URLResolver(tariffs.pattern, tariff_patterns(tariffs.url_patterns)),
]

SCHEMA_SETTINGS = {
    "DESCRIPTION": "openZEV API contract for participant documents, notifications, and tariff management.",
    "OAS_VERSION": "3.1.0",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        **settings.SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"],
        "CreditStatus": "invoices.models.CreditStatus",
        "DocumentKind": "inbox.models.DocumentKind",
        "DynamicPriceCoverage": "tariffs.serializers.DYNAMIC_PRICE_COVERAGE",
        "NotificationAudience": "notifications.models.NotificationAudience",
        "UploadAudience": "inbox.serializers.UPLOAD_AUDIENCES",
        "VseTariffCandidateStatus": "tariffs.importers.planner.CandidateStatus",
        "TariffCategory": "tariffs.serializers.TARIFF_CATEGORIES",
    },
}
