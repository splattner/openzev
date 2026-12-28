from django.urls import path
from rest_framework.routers import DefaultRouter, SimpleRouter
from .reception.views import IntakeViewSet
from .views import MeterReadingViewSet, QuarantinedReadingViewSet, ImportLogViewSet, ImportView
from .views_boundary import BoundaryView, GridBalanceView
from .live.views import LiveCurveView, LiveForecastView, LiveIngestView, LiveMeView, LiveSnapshotView, live_enabled
from .supplementary.views import OwnSeriesView, SupplementaryIngestView, SupplementarySourceViewSet

router = DefaultRouter()
router.register("readings", MeterReadingViewSet, basename="meterreading")
router.register("held-readings", QuarantinedReadingViewSet, basename="quarantinedreading")
router.register("import-logs", ImportLogViewSet, basename="importlog")
router.register("import", ImportView, basename="import")
router.register("supplementary/sources", SupplementarySourceViewSet, basename="supplementary-source")

intake_router = SimpleRouter(use_regex_path=False)
intake_router.register("sdat-intakes", IntakeViewSet, basename="sdat-intake")

urlpatterns = [
    *intake_router.urls,
    path("zevs/<uuid:zev_id>/grid-balance/", GridBalanceView.as_view(), name="grid-balance"),
    path("zevs/<uuid:zev_id>/boundary/", BoundaryView.as_view(), name="grid-boundary"),
    path("supplementary/ingest/", SupplementaryIngestView.as_view(), name="supplementary-ingest"),
    path("supplementary/zevs/<uuid:zev_id>/own-series/", OwnSeriesView.as_view(), name="supplementary-own-series"),
    path("live/ingest/", LiveIngestView.as_view(), name="live-ingest"),
    path("live/enabled/", live_enabled, name="live-enabled"),
    path("live/me/", LiveMeView.as_view(), name="live-me"),
    path("live/zevs/<uuid:zev_id>/", LiveSnapshotView.as_view(), name="live-snapshot"),
    path("live/zevs/<uuid:zev_id>/curve/", LiveCurveView.as_view(), name="live-curve"),
    path("live/zevs/<uuid:zev_id>/forecast/", LiveForecastView.as_view(), name="live-forecast"),
    *router.urls,
]
