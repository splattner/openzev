from django.urls import path
from rest_framework.routers import DefaultRouter
from . import views_teams
from .views_access import ZevAccessDetailView, ZevAccessListView, ZevAccessResendInvitationView
from .views import (
    GridOperatorListView,
    GridOperatorSuggestionView,
    ParticipantGeocodingEnabledView,
    ZevViewSet,
    ParticipantViewSet,
    BuildingViewSet,
    PartyViewSet,
    ZevPartyRoleViewSet,
    MeteringPointViewSet,
    MeteringPointAssignmentViewSet,
    NonImportedMeterIdViewSet,
    PvPlaneViewSet,
)

router = DefaultRouter()
router.register("zevs", ZevViewSet, basename="zev")
router.register("participants", ParticipantViewSet, basename="participant")
router.register("buildings", BuildingViewSet, basename="building")
router.register("parties", PartyViewSet, basename="party")
router.register("party-roles", ZevPartyRoleViewSet, basename="partyrole")
router.register("metering-points", MeteringPointViewSet, basename="meteringpoint")
router.register("metering-point-assignments", MeteringPointAssignmentViewSet, basename="meteringpointassignment")
router.register("non-imported-meter-ids", NonImportedMeterIdViewSet, basename="nonimportedmeterid")

urlpatterns = [
    path("zevs/<uuid:zev_id>/team-offers/", views_teams.CommunityOffers.as_view(), name="community-offers"),
    path("teams/<uuid:team_id>/offers/<uuid:pk>/", views_teams.OfferDetail.as_view(), name="team-offer"),
    path("teams/<uuid:team_id>/communities/<uuid:zev_id>/", views_teams.TeamCommunity.as_view(), name="team-community"),
    path("teams/", views_teams.TeamList.as_view(), name="team-list"),
    path("teams/<uuid:team_id>/", views_teams.TeamDetail.as_view(), name="team-detail"),
    path("teams/<uuid:team_id>/members/", views_teams.MemberList.as_view(), name="team-member-list"),
    path("teams/<uuid:team_id>/members/<uuid:pk>/", views_teams.MemberDetail.as_view(), name="team-member-detail"),
    path("teams/<uuid:team_id>/members/<uuid:pk>/resend-invitation/",
         views_teams.ResendInvitation.as_view(), name="team-invitation-resend"),
    path(
        "metering-points/<uuid:metering_point_id>/pv-planes/",
        PvPlaneViewSet.as_view({"get": "list", "post": "create"}),
        name="pv-plane-list",
    ),
    path(
        "metering-points/<uuid:metering_point_id>/pv-planes/<uuid:pk>/",
        PvPlaneViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="pv-plane-detail",
    ),
    path("grid-operators/", GridOperatorListView.as_view(), name="grid-operator-list"),
    path("grid-operators/suggest/", GridOperatorSuggestionView.as_view(), name="grid-operator-suggest"),
    path("zevs/<uuid:zev_id>/access/", ZevAccessListView.as_view(), name="zev-access-list"),
    path("zevs/<uuid:zev_id>/access/<uuid:pk>/", ZevAccessDetailView.as_view(), name="zev-access-detail"),
    path(
        "zevs/<uuid:zev_id>/access/<uuid:pk>/resend-invitation/",
        ZevAccessResendInvitationView.as_view(),
        name="zev-access-resend-invitation",
    ),
    path(
        "participants/geocoding-enabled/",
        ParticipantGeocodingEnabledView.as_view(),
        name="participant-geocoding-enabled",
    ),
] + router.urls
