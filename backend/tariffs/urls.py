from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import DynamicTariffSourceViewSet, TariffViewSet, TariffPeriodViewSet
from .views_advisory import ElcomAdvisoryView
from .views_import import VseTariffImportApplyView, VseTariffImportPreviewView

router = DefaultRouter()
router.register("tariffs", TariffViewSet, basename="tariff")
router.register("periods", TariffPeriodViewSet, basename="tariff-period")
router.register("dynamic-sources", DynamicTariffSourceViewSet, basename="dynamic-tariff-source")

# Listed before the router so the import paths are not shadowed by the
# viewsets' detail routes.
urlpatterns = [
    path("elcom-advisory/", ElcomAdvisoryView.as_view(), name="elcom-advisory"),
    path("imports/vse/preview/", VseTariffImportPreviewView.as_view(), name="vse-tariff-import-preview"),
    path("imports/vse/apply/", VseTariffImportApplyView.as_view(), name="vse-tariff-import-apply"),
] + router.urls
