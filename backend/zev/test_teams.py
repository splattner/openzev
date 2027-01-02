"""Team authority, attribution and revocation through public endpoints (#961)."""

from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ApiKey, User, UserRole
from analytics.models import AnalyticsToken
from analytics.testing import enable_tokens
from audit.middleware import AuditRequestContextMiddleware
from audit.models import AuditEvent
from notifications.recipients import manager_accounts
from tariffs.models import PriceFeedToken
from testing.helpers import delivered_token, authenticate, create_managed_zev, invalidate_during_grant_lookup, make_user
from testing.reauth import sensitive

from . import access
from .models import Participant, Party, Team, TeamAccessOffer, TeamMembership, ZevAccessGrant
from .parties import assign_role, end_role
from .services import ensure_participant_account, requires_independent_login
from .transfer import build_archive
from .transfer.export import _export_parties

BASE = "/api/v1/zev/teams/"


def client(user):
    api = APIClient()
    authenticate(api, user)
    return api


class TeamTests(TestCase):
    def setUp(self):
        self.admin = make_user("platform", UserRole.ADMIN)
        self.lead = make_user("lead")
        self.staff = make_user("staff")
        self.owner = make_user("owner")
        self.zev = create_managed_zev(name="West", owner=self.owner)
        self.platform = client(self.admin)
        result = self.platform.post(BASE, {"name": "Agency", "admin_email": self.lead.email})
        self.assertEqual(result.status_code, 201, result.content)
        self.assertTrue(result.data["email_sent"])
        self.team = Team.objects.get(pk=result.data["id"])
        self.detail = f"{BASE}{self.team.pk}/"
        self.members = self.detail + "members/"
        self.lead_api = client(self.lead)
        self.access = f"/api/v1/zev/zevs/{self.zev.pk}/access/"
        self.today = timezone.localdate()
        self.offers = f"/api/v1/zev/zevs/{self.zev.pk}/team-offers/"
        self.leave = f"{self.detail}communities/{self.zev.pk}/"

    def decision(self, response):
        self.assertEqual(response.status_code, 202, response.content)
        return f"{self.detail}offers/{response.data['offer']['id']}/"

    def offer(self, role="manager", **terms):
        data = {"team": str(self.team.pk), "role": role, **terms}
        return self.decision(client(self.owner).post(self.access, data, format="json"))

    def grant(self, role="manager"):
        response = self.lead_api.post(self.offer(role))
        self.assertEqual(response.status_code, 204, response.content)
        return f"{self.access}{self.team.zev_grants.get().pk}/"

    def assert_team_attribution(self, action, role):
        event = AuditEvent.objects.get(action_type=action, zev=self.zev)
        self.assertEqual(event.actor_user, self.lead)
        self.assertEqual(event.metadata_json.get("via_teams"), [
            {"team": str(self.team.pk), "name": self.team.name, "role": role, "party_role": None},
        ])

    def add(self, email, role="member"):
        response = self.lead_api.post(self.members, {"email": email, "role": role})
        self.assertEqual(response.status_code, 201, response.content)
        return self.members + response.data["id"] + "/"

    def test_database_guards(self):
        for kwargs in ({}, {"team": self.team, "user": self.staff}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                ZevAccessGrant.objects.create(zev=self.zev, role="manager", **kwargs)
        self.grant()
        with self.assertRaises(IntegrityError), transaction.atomic():
            ZevAccessGrant.objects.create(zev=self.zev, role="viewer", team=self.team)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Party.objects.create(zev=self.zev, last_name="Person", team=self.team)

    def test_separate_administration_and_roster_visibility(self):
        self.assertFalse(access.can_view(self.lead, self.zev))
        self.assertEqual(self.lead_api.post(BASE, {"name": "New", "admin_email": self.staff.email}).status_code, 403)
        self.assertEqual(self.lead_api.delete(self.detail).status_code, 403)
        self.assertEqual(client(self.owner).get(BASE).data, [])
        self.assertEqual(client(self.owner).get(self.detail).status_code, 404)
        self.assertEqual(self.lead_api.post(self.members, {"email": self.admin.email}).status_code, 400)
        promotion = sensitive(self.platform, f"/api/v1/auth/users/{self.lead.pk}/", {"role": "admin"}, method="patch")
        self.assertEqual(promotion.status_code, 400)
        self.assertEqual(self.platform.delete(f"/api/v1/auth/users/{self.lead.pk}/").status_code, 403)
        self.add(self.staff.email.upper())
        self.assertEqual(client(self.staff).post(self.members, {"email": self.owner.email}).status_code, 403)
        self.grant("viewer")
        self.assertEqual(self.lead_api.post(self.access, {"email": self.staff.email, "role": "manager"}).status_code, 403)
        for actor, expected in ((self.owner, True), (self.admin, True), (self.staff, False)):
            team = next(row["team"] for row in client(actor).get(self.access).data if row["team"])
            self.assertEqual("members" in team, expected)
            if expected:
                self.assertEqual({m["email"] for m in team["members"]}, {self.lead.email, self.staff.email})
        self.assertEqual(client(self.owner).post(self.members, {"email": self.owner.email}).status_code, 404)

    def test_last_active_admin_and_revoked_authority(self):
        lead_url = f"{self.members}{self.team.memberships.get().pk}/"
        self.add("pending@example.org", "admin")
        self.assertEqual(self.lead_api.patch(lead_url, {"role": "member"}).status_code, 400)
        self.assertEqual(self.lead_api.delete(lead_url).status_code, 400)
        self.assertFalse(AuditEvent.objects.filter(action_type="team.remove").exists())
        staff_url = self.add(self.staff.email)
        self.assertEqual(self.lead_api.patch(staff_url, {"role": "admin"}).status_code, 200)
        self.assertEqual(self.lead_api.patch(lead_url, {"role": "member"}).status_code, 200)
        self.assertEqual(self.lead_api.delete(staff_url).status_code, 403)

    def test_french_membership_notice_names_team_and_retired_credentials(self):
        response = self.lead_api.post(self.members, {"email": self.staff.email}, HTTP_ACCEPT_LANGUAGE="fr-CH")
        self.assertTrue(response.data["email_sent"])
        notice = mail.outbox[-1]
        self.assertEqual(notice.to, [self.staff.email])
        self.assertIn("l’équipe «\u00a0Agency\u00a0»", notice.body)
        self.assertIn("clés API", notice.body)
        self.assertIn("jetons de flux de prix", notice.body)
        self.assertIn("/account?tab=teams", notice.body)

    def test_existing_accounts_get_a_notice_and_only_first_promotion_retires_credentials(self):
        self.assertEqual(mail.outbox[-1].to, [self.lead.email])
        self.assertIn("Agency", mail.outbox[-1].body)
        old_session = client(self.staff)
        key = ApiKey.objects.create(user=self.staff, name="Old key", prefix="test", hashed_key="unused")
        feed = PriceFeedToken.objects.create(
            created_by=self.staff, zev=self.zev, name="Old feed", prefix="feed", hashed_key="unused",
        )
        response = self.lead_api.post(self.members, {"email": self.staff.email}, HTTP_ACCEPT_LANGUAGE="de-CH")
        self.assertTrue(response.data["email_sent"])
        notice = mail.outbox[-1]
        self.assertEqual(notice.to, [self.staff.email])
        self.assertIn("Team «Agency»", notice.body)
        self.assertIn("API-Schlüssel", notice.body)
        self.assertIn("Preisfeed-Token", notice.body)
        self.assertIn("/account?tab=teams", notice.body)
        self.assertFalse(self.staff.email_verification_tokens.exists())
        key.refresh_from_db()
        self.assertTrue(key.is_revoked)
        feed.refresh_from_db()
        self.assertIsNotNone(feed.revoked_at)
        self.assertIn(old_session.get("/api/v1/auth/me/").status_code, (401, 403))
        current = client(self.staff)
        self.assertEqual(current.delete(f"{self.members}{response.data['id']}/").status_code, 204)
        response = self.lead_api.post(self.members, {"email": self.staff.email}, HTTP_ACCEPT_LANGUAGE="de-CH")
        self.assertTrue(response.data["email_sent"])
        self.assertIn("Team «Agency»", mail.outbox[-1].body)
        self.assertNotIn("API-Schlüssel", mail.outbox[-1].body)
        self.assertEqual(current.get(BASE).status_code, 200)

    def test_italian_team_notice_names_the_team_and_explains_revocation(self):
        response = self.lead_api.post(self.members, {"email": self.staff.email}, HTTP_ACCEPT_LANGUAGE="it-CH")
        self.assertTrue(response.data["email_sent"])
        notice = mail.outbox[-1]
        self.assertIn("team «Agency»", notice.body)
        self.assertIn("Le chiavi API", notice.body)
        self.assertIn("non sono più validi", notice.body)
        self.assertIn("Account → Team", notice.body)

    def test_member_can_leave_only_their_own_membership_with_audit_across_communities(self):
        self.grant()
        other = create_managed_zev(name="East")
        ZevAccessGrant.objects.create(team=self.team, zev=other, role="viewer")
        lead_id = self.team.memberships.get().pk
        own = self.add(self.staff.email)
        ZevAccessGrant.objects.create(user=self.staff, zev=self.zev, role="viewer")
        api = client(self.staff)
        team = api.get(BASE).data[0]
        self.assertEqual(own, f"{self.members}{team['membership_id']}/")
        self.assertNotIn("members", team)
        self.assertNotIn("communities", team)
        self.assertNotIn("membership_id", self.platform.get(self.detail).data)
        self.assertEqual(self.lead_api.get(self.detail).data["membership_id"], str(lead_id))
        self.assertEqual(api.get(self.members).status_code, 403)
        self.assertEqual(api.patch(own, {"role": "admin"}).status_code, 403)
        self.assertEqual(api.post(own + "resend-invitation/").status_code, 403)
        self.assertEqual(api.delete(f"{self.members}{lead_id}/").status_code, 403)
        self.assertEqual(api.delete(own).status_code, 204)
        self.assertEqual(api.get(BASE).data, [])
        self.assertTrue(access.can_view(self.staff, self.zev))
        self.assertFalse(access.can_manage(self.staff, self.zev))
        self.assertFalse(access.can_view(self.staff, other))
        events = AuditEvent.objects.filter(action_type="team.remove", actor_user=self.staff)
        self.assertCountEqual(events.values_list("zev_id", flat=True), [None, self.zev.pk, other.pk])
        self.assertEqual(events.get(zev=self.zev).metadata_json["via_teams"][0]["team"], str(self.team.pk))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.independent_login_required)

    def test_disabled_community_allows_decline_and_platform_disconnect_only(self):
        self.grant("viewer")
        offer = self.decision(client(self.owner).patch(
            f"{self.access}{self.team.zev_grants.get().pk}/", {"role": "manager"},
        ))
        self.zev.disabled_at = timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        self.assertTrue(self.lead_api.get(BASE).data[0]["communities"][0]["is_disabled"])
        self.assertEqual(self.lead_api.post(offer).status_code, 403)
        self.assertEqual(self.lead_api.delete(self.leave).status_code, 403)
        self.assertEqual(self.lead_api.delete(offer).status_code, 204)
        self.assertEqual(self.platform.delete(self.leave).status_code, 204)

    def test_union_and_audit_survive_independent_revocations(self):
        member = self.add(self.staff.email)
        self.assertFalse(access.can_view(self.staff, self.zev))
        team_grant = self.grant()
        direct = ZevAccessGrant.objects.create(user=self.staff, zev=self.zev, role="viewer")
        self.assertTrue(access.can_manage(self.staff, self.zev))
        self.assertIn(self.staff, manager_accounts(self.zev))
        api = client(self.staff)
        membership = api.get("/api/v1/auth/me/").data["memberships"][0]
        self.assertEqual((membership["access"], membership["direct_access"]), ("manager", "viewer"))
        self.assertEqual(membership["via_teams"][0]["name"], "Agency")
        self.assertEqual(api.delete(f"{self.access}{direct.pk}/").status_code, 204)
        event = AuditEvent.objects.get(action_type="zev_access.revoke")
        self.assertEqual(event.actor_user, self.staff)
        self.assertEqual(event.metadata_json["via_teams"], membership["via_teams"])
        self.assertTrue(access.can_manage(self.staff, self.zev))
        self.assertEqual(self.lead_api.delete(member).status_code, 204)
        self.assertFalse(access.can_view(self.staff, self.zev))
        self.assertEqual(api.get(self.access).status_code, 404)
        self.assertTrue(requires_independent_login(User.objects.get(pk=self.staff.pk)))
        self.assertEqual(client(self.owner).delete(team_grant).status_code, 204)
        self.assertFalse(access.can_manage(self.lead, self.zev))

    def test_revoke_keeps_authorizing_team_when_midnight_precedes_audit(self):
        ZevAccessGrant.objects.create(
            team=self.team, zev=self.zev, role="manager", valid_from=self.today, valid_to=self.today,
        )
        direct = ZevAccessGrant.objects.create(user=self.staff, zev=self.zev, role="viewer", valid_from=self.today)
        revoke = access.revoke

        with patch("zev.access._today", return_value=self.today) as today:
            def revoke_before_midnight(grant):
                result = revoke(grant)
                today.return_value = self.today + timedelta(days=1)
                return result

            with patch("zev.access.revoke", side_effect=revoke_before_midnight):
                response = self.lead_api.delete(f"{self.access}{direct.pk}/")

            self.assertEqual(response.status_code, 204)
            self.assertFalse(ZevAccessGrant.objects.filter(pk=direct.pk).exists())
            self.assert_team_attribution("zev_access.revoke", "manager")
            self.assertFalse(access.can_manage(response.wsgi_request.user, self.zev))
            self.assertEqual(self.lead_api.get(self.access).status_code, 404)

    def test_viewer_token_creation_keeps_team_across_midnight(self):
        enable_tokens()
        ZevAccessGrant.objects.create(
            team=self.team, zev=self.zev, role="viewer", valid_from=self.today, valid_to=self.today,
        )
        with patch("zev.access._today", return_value=self.today) as today:
            # Cross midnight after authorization, before the audit event.
            create_token = AnalyticsToken.objects.create

            def issue_after_midnight(**fields):
                today.return_value = self.today + timedelta(days=1)
                return create_token(**fields)

            with patch.object(AnalyticsToken.objects, "create", side_effect=issue_after_midnight):
                response = self.lead_api.post("/api/v1/analytics/tokens/", {"name": "Energy", "zev": str(self.zev.pk)})

            self.assertEqual(response.status_code, 201)
            self.assert_team_attribution("analytics_token.create", "viewer")
            self.assertFalse(access.can_view(response.wsgi_request.user, self.zev))

    def test_export_keeps_viewer_team_revoked_during_archive_build(self):
        grant = ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="viewer")

        def build_and_revoke(*args, **kwargs):
            manifest = build_archive(*args, **kwargs)
            grant.delete()
            return manifest

        with patch("zev.views.build_archive", side_effect=build_and_revoke):
            response = self.lead_api.get(f"/api/v1/zev/zevs/{self.zev.pk}/export/", {"sections": "zev"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content))
        self.assert_team_attribution("zev.export", "viewer")
        self.assertFalse(access.can_view(response.wsgi_request.user, self.zev))

    def test_first_audit_lookup_survives_midnight_and_ends_on_exception(self):
        ZevAccessGrant.objects.create(
            team=self.team, zev=self.zev, role="viewer", valid_from=self.today, valid_to=self.today,
        )

        def write(request):
            paths = access.audit_teams(self.lead, self.zev)
            self.assertTrue(paths)
            today.return_value = self.today + timedelta(days=1)
            self.assertEqual(access.audit_teams(self.lead, self.zev), paths)
            raise RuntimeError("aborted")

        with patch("zev.access._today", return_value=self.today) as today:
            with self.assertRaisesRegex(RuntimeError, "aborted"):
                AuditRequestContextMiddleware(write)(RequestFactory().post(self.access))
            self.assertEqual(access.audit_teams(self.lead, self.zev), [])

    def test_non_request_audit_keeps_revoked_team_only_within_explicit_scope(self):
        grant = ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="manager")
        with access.audit_access_scope():
            self.assertTrue(access.can_manage(self.lead, self.zev))
            grant.delete()
            self.assertEqual(access.audit_teams(self.lead, self.zev), [
                {"team": str(self.team.pk), "name": self.team.name, "role": "manager", "party_role": None},
            ])
        self.assertEqual(access.audit_teams(self.lead, self.zev), [])
        self.assertFalse(access.can_manage(self.lead, self.zev))

    def test_management_checks_leave_another_zevs_view_attribution_unchanged(self):
        other = create_managed_zev(name="East", owner=self.owner)
        ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="manager")
        access.grant_manager(other, self.lead)
        viewer = ZevAccessGrant.objects.create(team=self.team, zev=other, role="viewer")

        with access.audit_access_scope():
            self.assertTrue(access.can_manage(self.lead, self.zev))
            viewer.delete()
            self.assertTrue(access.can_view(self.lead, other))
            self.assertEqual(access.audit_teams(self.lead, other), [])

            ZevAccessGrant.objects.create(team=self.team, zev=other, role="viewer")
            self.assertTrue(access.can_manage(self.lead, self.zev))
            self.assertEqual(access.audit_teams(self.lead, other), [])

    def test_bulk_management_check_does_not_pin_viewer_only_zevs(self):
        other = create_managed_zev(name="East", owner=self.owner)
        manager = ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="manager")
        viewer = ZevAccessGrant.objects.create(team=self.team, zev=other, role="viewer")
        ZevAccessGrant.objects.create(user=self.lead, zev=other, role="viewer")

        with access.audit_access_scope():
            self.assertIn(self.zev.pk, access.managed_zev_ids(self.lead))
            manager.delete()
            viewer.delete()
            self.assertIn(other.pk, access.viewable_zev_ids(self.lead))
            self.assertEqual(access.audit_teams(self.lead, other), [])
            self.assertFalse(access.can_manage(self.lead, self.zev))
            self.assertEqual(access.audit_teams(self.lead, self.zev), [
                {"team": str(self.team.pk), "name": self.team.name, "role": "manager", "party_role": None},
            ])

    def test_write_attribution_uses_final_check_and_ends_with_request(self):
        grant = ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="manager")
        access.grant_manager(self.zev, self.lead)

        def write(request):
            self.assertTrue(access.can_manage(self.lead, self.zev))
            grant.delete()
            access.refresh_write_access(self.lead, self.zev)
            self.assertTrue(access.can_manage(self.lead, self.zev))  # Direct only after the lock wait.
            ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="viewer")
            self.assertTrue(access.can_view(self.lead, self.zev))
            self.assertEqual(access.audit_teams(self.lead, self.zev), [])

        def later_request(request):
            self.assertEqual(access.audit_teams(self.lead, self.zev), [
                {"team": str(self.team.pk), "name": self.team.name, "role": "viewer", "party_role": None},
            ])

        for view in (write, later_request):
            AuditRequestContextMiddleware(view)(RequestFactory().post(self.access, HTTP_X_REQUEST_ID="reused"))

    def test_dated_grant_and_team_changes(self):
        url = self.grant("viewer")
        self.assertTrue(access.can_view(self.lead, self.zev))
        self.assertFalse(access.can_manage(self.lead, self.zev))
        response = client(self.owner).patch(url, {"role": "manager", "valid_to": self.today.isoformat()})
        self.assertFalse(access.can_manage(self.lead, self.zev))
        self.assertEqual(self.lead_api.post(self.decision(response)).status_code, 204)
        self.assertTrue(access.can_manage(self.lead, self.zev))
        with patch("zev.access._today", return_value=self.today + timedelta(days=1)):
            self.assertFalse(access.can_view(self.lead, self.zev))
        self.assertEqual(self.platform.patch(self.detail, {"name": "New"}).status_code, 200)
        self.assertEqual(access.memberships_for(self.lead)[0]["via_teams"][0]["name"], "New")
        self.assertEqual(self.platform.delete(self.detail).status_code, 204)
        self.assertFalse(access.can_manage(self.lead, self.zev))
        event = AuditEvent.objects.get(action_type="zev_access.revoke")
        self.assertEqual(event.metadata_json["team"]["name"], "New")

    def test_team_manager_cannot_reactivate_a_deactivated_grantee(self):
        self.grant()
        grant = ZevAccessGrant.objects.create(user=self.staff, zev=self.zev, role="viewer")
        self.staff.is_active = False
        self.staff.save(update_fields=["is_active"])
        self.assertEqual(self.lead_api.post(f"{self.access}{grant.pk}/resend-invitation/").status_code, 400)
        self.assertFalse(self.staff.email_verification_tokens.exists())

    def test_last_team_manager_across_communities(self):
        self.grant()
        other = create_managed_zev(name="East")
        grant = ZevAccessGrant.objects.create(team=self.team, zev=other, role="manager")
        url = f"/api/v1/zev/zevs/{other.pk}/access/{grant.pk}/"
        self.assertTrue(access.is_last_manager(grant))
        self.assertEqual(self.platform.delete(url).status_code, 400)
        self.assertEqual(self.platform.patch(url, {"role": "viewer"}).status_code, 400)
        self.assertEqual(self.platform.patch(url, {"valid_to": self.today.isoformat()}).status_code, 400)
        self.assertEqual(self.platform.delete(self.detail).status_code, 400)
        self.assertTrue(access.can_manage(self.lead, self.zev))
        self.assertTrue(access.can_manage(self.lead, other))
        self.assertFalse(AuditEvent.objects.filter(action_type="team.delete").exists())

    def test_organisation_role_derives_access_and_cannot_be_unlinked_as_last_manager(self):
        party = Party.objects.create(zev=self.zev, kind="organisation", organisation_name="Office")
        url = f"/api/v1/zev/parties/{party.pk}/"
        self.assertEqual(self.lead_api.post(self.offer(organisation=str(party.pk))).status_code, 204)
        party.refresh_from_db()
        assign_role(self.zev, party, "landowner", self.today)
        self.assertFalse(access.can_view(self.lead, self.zev))
        role = assign_role(self.zev, party, "representative", self.today)
        self.assertTrue(access.can_manage(self.lead, self.zev))
        self.assertFalse(self.team.zev_grants.exists())
        item = next(row for row in self.lead_api.get(self.access).data if row["team"])
        self.assertEqual(item["source"], "role")
        self.assertEqual(access.memberships_for(self.lead)[0]["via_teams"][0]["party_role"], "representative")
        self.assertNotIn("team", _export_parties(self.zev)[0])
        direct = self.zev.access_grants.get()
        self.assertEqual(self.lead_api.delete(f"{self.access}{direct.pk}/").status_code, 204)
        self.assertEqual(self.platform.patch(url, {"team": None}, format="json").status_code, 400)
        self.assertEqual(self.platform.delete(self.detail).status_code, 400)
        access.grant_manager(self.zev, self.owner)
        end_role(role, self.today - timedelta(days=1))
        self.assertFalse(access.can_view(self.lead, self.zev))

    def test_invitation_resend_acceptance_and_cancellation(self):
        self.grant()
        url = self.add("invite@example.org")
        user = User.objects.get(email="invite@example.org")
        self.assertFalse(user.is_active)
        old = user.email_verification_tokens.get()
        self.assertEqual(self.lead_api.post(url + "resend-invitation/").status_code, 202)
        token = user.email_verification_tokens.get(consumed_at=None)
        self.assertNotEqual(old.pk, token.pk)
        issued = delivered_token(token)
        self.assertIn(f"/verify-email#token={issued}", mail.outbox[-1].body)
        accepted = APIClient().post("/api/v1/auth/verify-email/", {"token": issued}, format="json")
        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertTrue(access.can_manage(user, self.zev))
        self.assertEqual(self.lead_api.delete(url).status_code, 204)
        self.assertFalse(access.can_manage(user, self.zev))
        self.assertTrue(User.objects.get(pk=user.pk).independent_login_required)
        url = self.add("cancel@example.org")
        self.assertEqual(self.lead_api.delete(url).status_code, 204)
        self.assertFalse(User.objects.filter(email="cancel@example.org").exists())

    def test_team_admin_cannot_take_over_a_participant(self):
        participant = Participant.objects.create(zev=self.zev, last_name="Tenant", email="tenant@example.org",
                                                 valid_from=self.today)
        account = ensure_participant_account(participant)
        self.assertEqual(self.lead_api.post(self.members, {"email": account.email}).status_code, 403)
        account.refresh_from_db()
        self.assertTrue(account.is_active)
        self.assertFalse(account.team_memberships.exists())
        response = self.platform.post(self.members, {"email": account.email})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(requires_independent_login(account))
        self.assertEqual(self.platform.delete(self.members + response.data["id"] + "/").status_code, 204)
        account.refresh_from_db()
        self.assertTrue(account.is_active)
        self.assertFalse(requires_independent_login(account))

    def test_first_promotion_retires_participant_password_and_sessions(self):
        self.staff.password_from_participant_link = True
        self.staff.save(update_fields=["password_from_participant_link"])
        old_session = client(self.staff)
        self.assertEqual(self.lead_api.post(self.members, {"email": self.staff.email}).status_code, 403)
        self.assertEqual(self.platform.post(self.members, {"email": self.staff.email}).status_code, 201)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)
        self.assertFalse(self.staff.has_usable_password())
        self.assertFalse(self.staff.password_from_participant_link)
        self.assertIn(old_session.get("/api/v1/auth/me/").status_code, (401, 403))

    def test_failure_to_deliver_is_audited_and_resendable(self):
        self.grant()
        issued = "synthetic-invitation"
        with (
            patch("zev.services.secrets.token_urlsafe", return_value=issued),
            patch("zev.views_teams.EmailMessage.send", side_effect=OSError(issued)),
        ):
            response = self.lead_api.post(self.members, {"email": "new@example.org"})
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["email_sent"])
        member = self.team.memberships.get(pk=response.data["id"])
        event = AuditEvent.objects.get(zev=self.zev, action_type="team.delivery")
        self.assertEqual(event.actor_user, self.lead)
        self.assertEqual(event.metadata_json["user_id"], member.user_id)
        self.assertNotIn(issued, str(vars(event)))
        self.assertNotIn(member.user.email_verification_tokens.get().token_hash, str(vars(event)))
        self.assertTrue(self.lead_api.post(f"{self.members}{member.pk}/resend-invitation/").data["email_sent"])

    def test_revoking_own_team_grant_keeps_attribution_and_other_sources(self):
        member = self.add(self.staff.email)
        url = self.grant()
        direct = ZevAccessGrant.objects.create(zev=self.zev, user=self.staff, role="viewer")
        self.assertEqual(client(self.staff).delete(url).status_code, 204)
        event = AuditEvent.objects.get(zev=self.zev, action_type="zev_access.revoke")
        self.assertEqual(event.actor_user, self.staff)
        self.assertEqual(event.metadata_json["via_teams"][0]["team"], str(self.team.pk))
        self.assertFalse(access.can_manage(self.staff, self.zev))
        self.assertEqual(self.lead_api.delete(member).status_code, 204)
        self.assertTrue(access.can_view(self.staff, self.zev))
        self.assertTrue(ZevAccessGrant.objects.filter(pk=direct.pk).exists())

    def test_audit_keeps_team_on_cache_invalidation(self):
        self.grant()
        with invalidate_during_grant_lookup():
            self.add(self.staff.email)

        event = AuditEvent.objects.get(action_type="team.add", zev=self.zev)
        self.assertEqual(event.actor_user, self.lead)
        self.assertEqual([path["team"] for path in event.metadata_json["via_teams"]], [str(self.team.pk)])

    def test_grant_deleted_during_audit_is_absent_on_next_check(self):
        grant = ZevAccessGrant.objects.create(team=self.team, zev=self.zev, role="viewer")
        with invalidate_during_grant_lookup(grant.delete):
            paths = access.audit_teams(self.lead, self.zev)

        self.assertEqual([path["team"] for path in paths], [str(self.team.pk)])
        self.assertFalse(access.can_view(self.lead, self.zev))

    def test_audit_keeps_team_role_across_midnight(self):
        party = Party.objects.create(zev=self.zev, kind="organisation", organisation_name="Office", team=self.team)
        assign_role(self.zev, party, "representative", self.today, valid_to=self.today)
        with patch("zev.access._today", return_value=self.today) as today:
            def midnight():
                today.return_value = self.today + timedelta(days=1)

            with invalidate_during_grant_lookup(midnight):
                paths = access.audit_teams(self.lead, self.zev)
            self.assertEqual(
                [(path["team"], path["party_role"]) for path in paths], [(str(self.team.pk), "representative")],
            )
            self.assertFalse(access.can_view(self.lead, self.zev))

    def test_audit_failure_rolls_back_membership_and_promotion(self):
        mail.outbox.clear()
        with patch("zev.views_teams.record_audit_event", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                self.add(self.staff.email)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.independent_login_required)
        self.assertFalse(TeamMembership.objects.filter(user=self.staff).exists())
        self.assertEqual(mail.outbox, [])

    def test_offer_is_one_use_and_pending_does_not_disclose_roster(self):
        owner = client(self.owner)
        ZevAccessGrant.objects.create(zev=self.zev, user=self.staff, role="viewer")
        viewer = client(self.staff)
        data = {"team": str(self.team.pk), "role": "viewer"}
        self.assertEqual(viewer.post(self.access, data).status_code, 403)
        self.assertEqual(viewer.get(self.offers).status_code, 403)
        self.assertIn("team", owner.post(self.access, {**data, "team": str(self.zev.pk)}).data)
        response = owner.post(self.access, data)
        url = self.decision(response)
        self.assertNotIn("name", response.data["offer"])
        self.assertNotIn("members", response.data["offer"])
        self.assertEqual(owner.get(self.offers).data, [response.data["offer"]])
        self.assertEqual(self.platform.post(url).status_code, 403)
        self.assertEqual(owner.post(url).status_code, 404)
        self.assertEqual(owner.post(self.access, data).status_code, 400)
        self.assertFalse(access.can_view(self.lead, self.zev))
        self.assertFalse(self.team.zev_grants.exists())
        pending = self.lead_api.get(BASE).data[0]["communities"][0]["offer"]
        self.assertEqual(pending["requester"], self.owner.email)
        self.assertEqual(self.lead_api.post(url, {"role": "manager"}).status_code, 204)
        self.assertTrue(access.can_view(self.lead, self.zev))
        self.assertFalse(access.can_manage(self.lead, self.zev))
        self.assertEqual(self.team.zev_grants.get().granted_by, self.owner)
        self.assertEqual(owner.get(self.offers).data, [])
        self.assertEqual(self.lead_api.post(url).status_code, 404)
        self.assertEqual(owner.delete(url).status_code, 404)
        self.assertEqual(self.lead_api.delete(self.leave).status_code, 204)
        self.assertFalse(access.can_view(self.lead, self.zev))
        for action in ("team.offer", "team.accept", "team.disconnect"):
            events = AuditEvent.objects.filter(action_type=action)
            self.assertEqual(events.filter(zev=self.zev).count(), 1)
            self.assertEqual(events.filter(zev=None).count(), 1)

    def test_promotion_and_extension_require_new_consent_and_revoke_cancels(self):
        owner = client(self.owner)
        url = self.grant("manager")
        end = self.today + timedelta(days=2)
        result = owner.patch(url, {"role": "viewer", "valid_to": end.isoformat()})
        self.assertEqual(result.status_code, 200)
        url = f"{self.access}{result.data['id']}/"
        self.assertFalse(access.can_manage(self.lead, self.zev))
        extension = self.decision(owner.patch(url, {"valid_to": None}, format="json"))
        self.assertEqual(self.team.zev_grants.get().valid_to, end)
        self.assertEqual(self.lead_api.delete(extension).status_code, 204)
        promotion = self.decision(owner.patch(url, {"role": "manager"}))
        self.assertFalse(access.can_manage(self.lead, self.zev))
        self.assertEqual(owner.delete(url).status_code, 204)
        self.assertEqual(self.lead_api.post(promotion).status_code, 404)
        self.assertFalse(access.can_view(self.lead, self.zev))

    def test_extension_keeps_start_and_manager_can_end_all_sources(self):
        owner = client(self.owner)
        url = self.grant("viewer")
        start = self.today - timedelta(days=10)
        end = self.today + timedelta(days=3)
        self.team.zev_grants.update(valid_from=start, valid_to=end)
        offer = self.decision(owner.patch(url, {"valid_to": None}, format="json"))
        self.assertEqual(self.lead_api.post(offer).status_code, 204)
        grant = self.team.zev_grants.get()
        self.assertEqual((grant.valid_from, grant.valid_to), (start, None))
        party = Party.objects.create(zev=self.zev, kind="organisation", organisation_name="Office")
        self.assertEqual(self.lead_api.post(self.offer(organisation=str(party.pk))).status_code, 204)
        self.add(self.staff.email)
        self.assertEqual(client(self.staff).delete(self.leave).status_code, 403)
        self.assertEqual(owner.delete(self.leave).status_code, 204)
        party.refresh_from_db()
        self.assertIsNone(party.team_id)
        self.assertFalse(access.can_view(self.staff, self.zev))
        self.assertEqual(self.team.zev_grants.get().valid_to, self.today - timedelta(days=1))

    def test_cancel_expiry_and_lost_authority_prevent_acceptance(self):
        owner = client(self.owner)
        first = self.offer()
        self.assertEqual(owner.delete(first).status_code, 204)
        expired = self.offer()
        TeamAccessOffer.objects.update(expires_on=self.today - timedelta(days=1))
        self.assertEqual(owner.get(self.offers).data, [])
        self.assertEqual(self.lead_api.post(expired).status_code, 409)
        last = self.offer()
        self.zev.access_grants.filter(user=self.owner).delete()
        self.assertEqual(self.lead_api.post(last).status_code, 409)
        self.assertEqual(self.lead_api.delete(last).status_code, 204)
        self.assertFalse(self.team.zev_grants.exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="team.accept").exists())

    def test_organisation_offer_requires_exact_unlinked_target(self):
        party = Party.objects.create(zev=self.zev, kind="organisation", organisation_name="Office")
        owner = client(self.owner)
        data = {"team": str(self.team.pk), "role": "manager", "organisation": str(party.pk)}
        self.assertIn("team", owner.patch(f"/api/v1/zev/parties/{party.pk}/", {"team": data["team"]}).data)
        self.assertIn("organisation", owner.post(self.access, {**data, "role": "viewer"}).data)
        self.assertIn("organisation", owner.post(self.access, {**data, "valid_to": self.today.isoformat()}).data)
        self.assertIn("organisation", owner.post(self.access, {**data, "organisation": data["team"]}).data)
        url = self.decision(owner.post(self.access, data))
        party.organisation_name = "New"
        party.save()
        self.assertEqual(self.lead_api.post(url).status_code, 409)
        party.refresh_from_db()
        self.assertIsNone(party.team_id)
        self.assertFalse(AuditEvent.objects.filter(action_type="team.accept").exists())

    def test_acceptance_and_audit_roll_back_together(self):
        url = self.offer()
        from audit.services import record_audit_event

        def failing_grant(**kwargs):
            if kwargs["action_type"] == "zev_access.grant":
                raise RuntimeError("unavailable")
            return record_audit_event(**kwargs)

        with patch("zev.team_access.record_audit_event", side_effect=failing_grant), self.assertRaises(RuntimeError):
            self.lead_api.post(url)
        self.assertFalse(self.team.zev_grants.exists())
        self.assertTrue(self.team.offers.exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="team.accept").exists())

    def test_disconnect_rolls_back_all_sources_when_last_manager(self):
        self.grant()
        party = Party.objects.create(zev=self.zev, kind="organisation", organisation_name="Office", team=self.team)
        assign_role(self.zev, party, "representative", self.today)
        self.zev.access_grants.filter(user=self.owner).delete()
        self.assertEqual(self.lead_api.delete(self.leave).status_code, 400)
        party.refresh_from_db()
        self.assertEqual(party.team, self.team)
        self.assertTrue(self.team.zev_grants.exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="team.disconnect").exists())
        access.grant_manager(self.zev, self.owner)
        self.assertEqual(self.lead_api.delete(self.leave).status_code, 204)
        party.refresh_from_db()
        self.assertIsNone(party.team_id)
        self.assertFalse(access.can_manage(self.lead, self.zev))

    def test_deletion_keeps_ended_grants_without_retaining_the_roster(self):
        self.grant()
        self.team.zev_grants.update(valid_from=self.today - timedelta(days=3))
        self.assertEqual(self.platform.delete(self.detail).status_code, 204)
        self.assertEqual(self.platform.get(self.detail).status_code, 404)
        self.assertFalse(self.team.memberships.exists())
        self.assertEqual(self.team.zev_grants.get().valid_to, self.today - timedelta(days=1))
        history = client(self.owner).get(self.access + "?include_ended=true").data
        self.assertEqual(next(row["team"] for row in history if row["team"]), {"id": str(self.team.pk), "name": "Agency"})

    def test_full_save_blocks_admin_promotion_and_patch_errors_are_keyed(self):
        for field, value in (("role", UserRole.ADMIN), ("is_superuser", True)):
            user = User.objects.get(pk=self.lead.pk)
            setattr(user, field, value)
            with self.assertRaises(ValidationError):
                user.save()
        self.assertFalse(User.objects.get(pk=self.lead.pk).is_admin)
        self.assertIn("name", self.platform.patch(self.detail, {"name": " "}).data)
        url = f"{self.members}{self.team.memberships.get().pk}/"
        self.assertIn("role", self.lead_api.patch(url, {"role": "owner"}).data)

    def test_emergency_deactivation_and_platform_recovery(self):
        self.grant()
        self.zev.access_grants.filter(user=self.owner).delete()
        response = self.platform.patch(f"/api/v1/auth/users/{self.lead.pk}/", {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(access.has_manager(self.zev))
        self.assertFalse(self.platform.get(self.detail).data["members"][0]["active"])
        self.assertEqual(self.platform.post(self.members, {"email": self.staff.email, "role": "admin"}).status_code, 201)
        self.assertTrue(access.has_manager(self.zev))
        self.assertTrue(access.can_manage(self.staff, self.zev))

    def test_delivery_and_secondary_audit_failure_keep_committed_result(self):
        from audit.services import record_audit_event

        def failing_audit(**kwargs):
            if kwargs["action_type"] == "team.delivery":
                raise RuntimeError("unavailable")
            return record_audit_event(**kwargs)

        with patch("zev.views_teams.EmailMessage.send", side_effect=OSError("offline")), \
                patch("zev.views_teams.record_audit_event", side_effect=failing_audit), \
                self.assertLogs("zev.views_teams", level="ERROR") as logs:
            response = self.lead_api.post(self.members, {"email": "new@example.org"})
            self.assertEqual(response.status_code, 201)
            self.assertFalse(response.data["email_sent"])
            member = self.team.memberships.get(pk=response.data["id"])
            response = self.lead_api.post(f"{self.members}{member.pk}/resend-invitation/")
            self.assertEqual(response.status_code, 202)
            self.assertFalse(response.data["email_sent"])
            response = self.lead_api.post(self.members, {"email": self.staff.email})
            self.assertEqual(response.status_code, 201)
            self.assertFalse(response.data["email_sent"])
            self.assertTrue(self.team.memberships.filter(user=self.staff, user__is_active=True).exists())
            self.assertFalse(self.staff.email_verification_tokens.exists())
        self.assertEqual(member.user.email_verification_tokens.filter(consumed_at=None).count(), 1)
        self.assertEqual(member.user.email_verification_tokens.count(), 2)
        self.assertEqual(sum("Could not audit" in message for message in logs.output), 3)

    def test_localized_invitation_and_override(self):
        from invoices.models import EmailTemplate

        result = self.lead_api.post(self.members, {"email": "nouveau@example.org"}, HTTP_ACCEPT_LANGUAGE="fr-CH")
        self.assertIn("rejoindre Agency", mail.outbox[-1].subject)
        EmailTemplate.objects.create(template_key="team_invitation", subject="Join {team_name}", body="{link_url}")
        self.lead_api.post(f"{self.members}{result.data['id']}/resend-invitation/")
        self.assertEqual(mail.outbox[-1].subject, "Join Agency")

    def test_scheduled_changes_preserve_both_dates_until_explicit_start(self):
        self.grant("viewer")
        start, end = self.today + timedelta(days=4), self.today + timedelta(days=8)
        self.team.zev_grants.update(valid_from=start, valid_to=end)
        owner = client(self.owner)
        url = f"{self.access}{self.team.zev_grants.get().pk}/"
        response = owner.patch(url, {"role": "manager"})
        self.assertEqual(self.lead_api.post(self.decision(response)).status_code, 204)
        grant = self.team.zev_grants.get()
        self.assertEqual((grant.valid_from, grant.valid_to), (start, end))
        self.assertFalse(access.can_view(self.lead, self.zev))
        url = f"{self.access}{grant.pk}/"
        self.assertEqual(owner.patch(url, {"start_today": True, "role": "viewer"}).status_code, 400)
        offer = self.decision(owner.patch(url, {"start_today": True}))
        self.assertFalse(access.can_view(self.lead, self.zev))
        self.assertEqual(self.lead_api.post(offer).status_code, 204)
        self.assertTrue(access.can_manage(self.lead, self.zev))
        self.assertEqual(self.team.zev_grants.get().valid_to, end)
