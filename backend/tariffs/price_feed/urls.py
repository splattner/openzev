from django.urls import path
from rest_framework.routers import SimpleRouter

from .tokens import PriceFeedTokenViewSet
from .views import CurrentView, SeriesView

router = SimpleRouter(use_regex_path=False)
router.register("tokens", PriceFeedTokenViewSet, basename="price-feed-token")

urlpatterns = [
    path("current/", CurrentView.as_view(), name="price-feed-current"),
    path("series/", SeriesView.as_view(), name="price-feed-series"),
] + router.urls
