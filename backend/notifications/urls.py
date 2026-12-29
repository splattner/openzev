from django.urls import path

from .views import (
    MeteringAlertEmailView,
    NotificationListView,
    NotificationReadAllView,
    NotificationReadView,
    NotificationUnreadCountView,
)

urlpatterns = [
    path("", NotificationListView.as_view(), name="notification-list"),
    path("unread-count/", NotificationUnreadCountView.as_view(), name="notification-unread-count"),
    path("read-all/", NotificationReadAllView.as_view(), name="notification-read-all"),
    path("metering-email/<uuid:zev_id>/", MeteringAlertEmailView.as_view(), name="metering-alert-email"),
    path("<uuid:pk>/read/", NotificationReadView.as_view(), name="notification-read"),
]
