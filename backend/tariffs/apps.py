from django.apps import AppConfig


class TariffsConfig(AppConfig):
    name = 'tariffs'

    def ready(self):
        from . import schema  # noqa: F401  (registers the OpenAPI extensions)
