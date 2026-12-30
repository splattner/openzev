from django.urls import path

from . import views

urlpatterns = [
    path("", views.StatusView.as_view(), name="installation-reporting-status"),
    path("enable/", views.EnableView.as_view(), name="installation-reporting-enable"),
    path("approve/", views.ApproveView.as_view(), name="installation-reporting-approve"),
    path("disable/", views.DisableView.as_view(), name="installation-reporting-disable"),
    path("delete/", views.DeleteView.as_view(), name="installation-reporting-delete"),
]
