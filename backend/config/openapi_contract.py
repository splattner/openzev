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
for app in CONTRACT_APPS:
    if app not in mounted_apps:
        raise ImproperlyConfigured(f"The OpenAPI contract expects {app} to be mounted as a module URLconf.")
urlpatterns = [mounted_apps[app] for app in CONTRACT_APPS]

SCHEMA_SETTINGS = {
    "DESCRIPTION": "OpenZEV API contract for participant documents and notifications.",
    "OAS_VERSION": "3.1.0",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        **settings.SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"],
        "CreditStatus": "invoices.models.CreditStatus",
        "DocumentKind": "inbox.models.DocumentKind",
        "NotificationAudience": "notifications.models.NotificationAudience",
        "UploadAudience": "inbox.serializers.UPLOAD_AUDIENCES",
    },
}
