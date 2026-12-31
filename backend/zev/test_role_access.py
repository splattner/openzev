"""The issuer and the representative manage their ZEV (#761, ADR 0028 amended).

Access follows the dated role: an account belonging to the party — its own
(``Party.user``) or through one of its participations — manages the ZEV while
the party holds the issuer or representative role. A landowner gets nothing.
Zugang lists those accounts read-only and can give access to a party.
"""

from datetime import date, timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.magic_links import issue
from accounts.models import EmailVerificationToken, User, UserRole
from audit.models import AuditEvent
from testing.helpers import delivered_token, authenticate, create_managed_zev, make_user

from . import access
from .models import Participant, Party, PartyKind, PartyRole, ZevAccessGrant, ZevAccessRole
from .parties import NO_MANAGER_LEFT, assign_role, end_role
from .services import ensure_participant_account, get_participant_onboarding_link, requires_independent_login

TODAY = date(2026, 6, 15)


def on_day(day):
    return mock.patch("zev.access._today", return_value=day)


class RoleAccessTests(TestCase):
    def setUp(self):
        patcher = on_day(TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.admin_made = create_managed_zev(name="Role Access", start_date=date(2026, 1, 1))
        self.zev = self.admin_made
        self.issuer_account = make_user("ra_issuer", UserRole.USER)
        self.issuer = Participant.objects.create(
            zev=self.zev, user=self.issuer_account, last_name="Issuer", email=self.issuer_account.email,
            valid_from=date(2026, 1, 1),
        )
        self.agency_account = make_user("ra_agency", UserRole.USER)
        self.agency = Party.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Verwaltung", user=self.agency_account,
        )

    def manages(self, user, day=TODAY):
        access.invalidate(user)
        with on_day(day):
            return access.can_manage(user, self.zev)

    def test_the_issuers_participant_account_manages_while_the_role_lasts(self):
        self.assertFalse(self.manages(self.issuer_account))
        row = assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 6, 1))
        self.assertTrue(self.manages(self.issuer_account))
        self.assertFalse(self.manages(self.issuer_account, date(2026, 5, 31)))
        end_role(row, date(2026, 6, 20))
        self.assertTrue(self.manages(self.issuer_account, date(2026, 6, 20)))
        self.assertFalse(self.manages(self.issuer_account, date(2026, 6, 21)))

    def test_a_representative_with_its_own_account_manages_and_a_landowner_does_not(self):
        assign_role(self.zev, self.agency, PartyRole.REPRESENTATIVE, date(2026, 1, 1))
        assign_role(self.zev, self.issuer.party, PartyRole.LANDOWNER, date(2026, 1, 1))
        self.assertTrue(self.manages(self.agency_account))
        self.assertFalse(self.manages(self.issuer_account))
        access.invalidate(self.issuer_account)
        self.assertFalse(access.can_view(self.issuer_account, self.zev))

    def test_memberships_name_the_role(self):
        assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 1, 1))
        entry = next(item for item in access.memberships_for(self.issuer_account) if item["zev"] == str(self.zev.pk))
        self.assertEqual((entry["access"], entry["roles"]), ("manager", ["issuer"]))

    def test_holding_the_role_protects_the_login(self):
        self.assertFalse(requires_independent_login(self.issuer_account))
        assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 1, 1))
        self.assertTrue(requires_independent_login(self.issuer_account))

    def test_first_managing_role_retires_participant_credentials(self):

        _url, onboarding_token = get_participant_onboarding_link(self.issuer)
        self.issuer.user.set_password("IndependentPassword42!")
        self.issuer.user.save(update_fields=["password"])
        magic_token = issue(self.issuer.user)
        client = APIClient()
        authenticate(client, self.issuer.user)

        assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 6, 1))

        onboarding_token.refresh_from_db()
        magic_token.refresh_from_db()
        self.assertIsNotNone(onboarding_token.revoked_at)
        self.assertIsNotNone(magic_token.consumed_at)
        self.assertEqual(client.get("/api/v1/auth/me/").status_code, 401)

    def test_a_passwordless_account_needs_an_access_invitation_before_a_managing_role(self):

        self.issuer_account.set_unusable_password()
        self.issuer_account.save(update_fields=["password"])
        account = ensure_participant_account(self.issuer)
        client = APIClient()
        authenticate(client, account)
        admin = APIClient()
        authenticate(admin, make_user("ra_setup_admin", UserRole.ADMIN))
        payload = {"zev": str(self.zev.pk), "party": str(self.issuer.party_id),
                   "role": "issuer", "valid_from": "2026-06-01"}

        refused = admin.post("/api/v1/zev/party-roles/", payload, format="json")

        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("access invitation", str(refused.data["party"]))
        self.assertFalse(requires_independent_login(account))
        self.assertEqual(client.get("/api/v1/auth/me/").status_code, 200)
        get_participant_onboarding_link(self.issuer)
        invited = admin.post(
            f"/api/v1/zev/zevs/{self.zev.pk}/access/", {"party": str(self.issuer.party_id), "role": "manager"},
            format="json",
        )
        self.assertEqual(invited.status_code, 201, invited.content)
        self.assertEqual(admin.post("/api/v1/zev/party-roles/", payload, format="json").status_code, 201)
        token = account.email_verification_tokens.get(purpose=EmailVerificationToken.Purpose.INVITATION)
        fresh = APIClient()
        self.assertEqual(fresh.post("/api/v1/auth/verify-email/", {"token": delivered_token(token)}, format="json").status_code, 200)
        self.assertEqual(fresh.post(
            "/api/v1/auth/me/set-initial-password/", {"new_password": "IndependentPassword42!"},
        ).status_code, 200)
        self.assertEqual(fresh.get("/api/v1/auth/me/").data["memberships"][0]["access"], "manager")

    def linked_account_fixture(self, name):

        zev = create_managed_zev(name=name, start_date=date(2026, 1, 1))
        party = Party.objects.create(zev=zev, last_name="Issuer")
        assign_role(zev, party, PartyRole.ISSUER, date(2026, 1, 1))
        tenant = Participant.objects.create(
            zev=zev, last_name="Tenant", email=f"{name}@example.com", valid_from=date(2026, 1, 1),
        )
        _url, onboarding = get_participant_onboarding_link(tenant)
        old = APIClient()
        self.assertEqual(old.post(
            "/api/v1/public/onboarding/consume/", {"prefix": onboarding.prefix, "s": onboarding.secret}, format="json",
        ).status_code, 200)
        tenant.user.set_password("IndependentPassword42!")
        tenant.user.save(update_fields=["password"])
        return party, tenant, old, onboarding, issue(tenant.user)

    def assert_participant_credentials_retired(self, old, onboarding, magic):
        self.assertEqual(old.get("/api/v1/auth/me/").status_code, 401)
        onboarding.refresh_from_db()
        magic.refresh_from_db()
        self.assertIsNotNone(onboarding.revoked_at)
        self.assertIsNotNone(magic.consumed_at)

    def test_linking_a_participant_account_to_a_managing_party_retires_credentials(self):
        party, tenant, old, onboarding, magic = self.linked_account_fixture("participant_user")
        target = Participant.objects.create(zev=tenant.zev, party=party, valid_from=date(2026, 1, 1))
        admin = APIClient()
        authenticate(admin, make_user("ra_link_admin", UserRole.ADMIN))
        response = admin.post(
            f"/api/v1/zev/participants/{target.pk}/link-account/", {"user_id": tenant.user_id},
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assert_participant_credentials_retired(old, onboarding, magic)

    def test_moving_a_participant_to_a_managing_party_retires_credentials(self):
        party, tenant, old, onboarding, magic = self.linked_account_fixture("participant_party")
        tenant.party = party
        tenant.save(update_fields=["party"])
        self.assert_participant_credentials_retired(old, onboarding, magic)

    def test_linking_a_party_account_retires_participant_credentials(self):
        party, tenant, old, onboarding, magic = self.linked_account_fixture("party_user")
        party.user = tenant.user
        party.save(update_fields=["user"])
        self.assert_participant_credentials_retired(old, onboarding, magic)

    def test_a_passwordless_account_cannot_be_linked_to_an_existing_managing_party(self):

        self.issuer_account.set_unusable_password()
        self.issuer_account.save(update_fields=["password"])
        account = ensure_participant_account(self.issuer)
        party = Party.objects.create(zev=self.zev, last_name="Representative")
        assign_role(self.zev, party, PartyRole.REPRESENTATIVE, date(2026, 1, 1))
        target = Participant.objects.create(zev=self.zev, party=party, valid_from=date(2026, 1, 1))
        admin = APIClient()
        authenticate(admin, make_user("ra_passwordless_admin", UserRole.ADMIN))

        response = admin.post(f"/api/v1/zev/participants/{target.pk}/link-account/", {"user_id": account.pk})

        self.assertEqual(response.status_code, 400, response.content)
        target.refresh_from_db()
        self.assertIsNone(target.user_id)
        copied = admin.post(f"/api/v1/zev/participants/{target.pk}/onboarding-link/")
        self.assertEqual(copied.status_code, 400)
        self.assertEqual(copied.data["code"], "login_setup_required")
        target.refresh_from_db()
        self.assertIsNone(target.user_id)


class LastManagerTests(TestCase):
    """A role change never leaves a managed ZEV without a manager."""

    def setUp(self):
        self.zev = create_managed_zev(name="Last Manager", start_date=date(2026, 1, 1))
        self.account = make_user("lm_issuer", UserRole.USER)
        self.issuer = Participant.objects.create(zev=self.zev, user=self.account, last_name="Issuer", valid_from=date(2026, 1, 1))
        self.row = assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 1, 1))
        self.nobody = Party.objects.create(zev=self.zev, last_name="Without Login")

    def test_ending_the_only_managing_role_is_refused(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError) as ctx:
            end_role(self.row, timezone.localdate() - timedelta(days=1))
        self.assertEqual(ctx.exception.message_dict, {"party": [NO_MANAGER_LEFT]})
        self.row.refresh_from_db()
        self.assertIsNone(self.row.valid_to)

    def test_a_pending_manager_invitation_does_not_let_the_role_go(self):
        from django.core.exceptions import ValidationError

        invited = make_user("lm_invited", UserRole.USER)
        invited.is_active = False
        invited.save(update_fields=["is_active"])
        ZevAccessGrant.objects.create(zev=self.zev, user=invited, role=ZevAccessRole.MANAGER)
        with self.assertRaises(ValidationError) as ctx:
            end_role(self.row, timezone.localdate() - timedelta(days=1))
        self.assertEqual(ctx.exception.message_dict, {"party": [NO_MANAGER_LEFT]})
        self.row.refresh_from_db()
        self.assertIsNone(self.row.valid_to)

    def test_handing_the_role_to_a_party_without_a_login_is_refused(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            assign_role(self.zev, self.nobody, PartyRole.ISSUER, timezone.localdate())
        self.assertEqual(self.zev.party_roles.get(role="issuer").party, self.issuer.party)

    def test_with_a_manager_grant_the_role_can_go(self):
        ZevAccessGrant.objects.create(zev=self.zev, user=make_user("lm_grant", UserRole.USER), role=ZevAccessRole.MANAGER)
        assign_role(self.zev, self.nobody, PartyRole.ISSUER, timezone.localdate())
        self.assertEqual(self.zev.party_roles.filter(role="issuer", valid_to=None).get().party, self.nobody)

    def test_a_manager_grant_can_go_when_the_issuer_manages(self):
        grant = ZevAccessGrant.objects.create(zev=self.zev, user=make_user("lm_other", UserRole.USER), role=ZevAccessRole.MANAGER)
        self.assertFalse(access.is_last_manager(grant))

    def test_the_api_reports_the_reason(self):
        client = APIClient()
        authenticate(client, make_user("lm_admin", UserRole.ADMIN))
        response = client.post(
            f"/api/v1/zev/party-roles/{self.row.pk}/end/", {"last_day": (timezone.localdate() - timedelta(days=1)).isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"party": [NO_MANAGER_LEFT]})


class LastManagerOutsideRolesTests(TestCase):
    """Unlinking or deleting the issuer's participant, or deleting the account,
    never leaves a managed ZEV without a manager either."""

    def setUp(self):
        self.zev = create_managed_zev(name="Last Manager Elsewhere", start_date=date(2026, 1, 1))
        self.account = make_user("lme_issuer", UserRole.USER)
        self.issuer = Participant.objects.create(zev=self.zev, user=self.account, last_name="Issuer", valid_from=date(2026, 1, 1))
        assign_role(self.zev, self.issuer.party, PartyRole.ISSUER, date(2026, 1, 1))
        self.client = APIClient()
        authenticate(self.client, make_user("lme_admin", UserRole.ADMIN))

    def test_unlinking_the_issuers_account_is_refused(self):
        response = self.client.post(f"/api/v1/zev/participants/{self.issuer.pk}/unlink-account/")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json(), {"detail": NO_MANAGER_LEFT})
        self.issuer.refresh_from_db()
        self.assertEqual(self.issuer.user, self.account)

    def test_deleting_the_issuers_participant_is_refused(self):
        response = self.client.delete(f"/api/v1/zev/participants/{self.issuer.pk}/")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertTrue(Participant.objects.filter(pk=self.issuer.pk).exists())

    def test_with_a_manager_grant_both_go_through(self):
        ZevAccessGrant.objects.create(zev=self.zev, user=make_user("lme_grant", UserRole.USER), role=ZevAccessRole.MANAGER)
        response = self.client.post(f"/api/v1/zev/participants/{self.issuer.pk}/unlink-account/")
        self.assertEqual(response.status_code, 200, response.content)
        response = self.client.delete(f"/api/v1/zev/participants/{self.issuer.pk}/")
        self.assertEqual(response.status_code, 204, response.content)

    def test_deleting_the_account_behind_the_issuers_party_is_refused(self):
        agency_account = make_user("lme_agency", UserRole.USER)
        agency = Party.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Verwaltung", user=agency_account,
        )
        assign_role(self.zev, agency, PartyRole.ISSUER, timezone.localdate())
        response = self.client.delete(f"/api/v1/auth/users/{agency_account.pk}/")
        self.assertEqual(response.status_code, 403, response.content)
        self.assertTrue(User.objects.filter(pk=agency_account.pk).exists())
        event = AuditEvent.objects.filter(action_type="user.delete").latest("created_at")
        self.assertEqual(event.status, "denied")

    def test_a_pending_manager_invitation_does_not_let_the_issuers_account_go(self):
        invited = make_user("lme_invited", UserRole.USER)
        ZevAccessGrant.objects.create(zev=self.zev, user=invited, role=ZevAccessRole.MANAGER)
        User.objects.filter(pk=invited.pk).update(is_active=False)
        response = self.client.post(f"/api/v1/zev/participants/{self.issuer.pk}/unlink-account/")
        self.assertEqual(response.status_code, 400, response.content)
        self.issuer.refresh_from_db()
        self.assertEqual(self.issuer.user, self.account)

    def test_an_inactive_only_manager_account_can_be_deleted(self):
        other = create_managed_zev(name="Inactive Only", start_date=date(2026, 1, 1))
        inactive = make_user("lme_inactive", UserRole.USER)
        ZevAccessGrant.objects.create(zev=other, user=inactive, role=ZevAccessRole.MANAGER)
        User.objects.filter(pk=inactive.pk).update(is_active=False)
        response = self.client.delete(f"/api/v1/auth/users/{inactive.pk}/")
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(User.objects.filter(pk=inactive.pk).exists())

    def test_deleting_the_only_grant_manager_is_refused(self):
        other = create_managed_zev(name="Grant Only", start_date=date(2026, 1, 1))
        manager = make_user("lme_only", UserRole.USER)
        ZevAccessGrant.objects.create(zev=other, user=manager, role=ZevAccessRole.MANAGER)
        response = self.client.delete(f"/api/v1/auth/users/{manager.pk}/")
        self.assertEqual(response.status_code, 403, response.content)
        self.assertTrue(ZevAccessGrant.objects.filter(zev=other, user=manager).exists())


class ZugangTests(TestCase):
    def setUp(self):
        self.manager = make_user("zg_manager", UserRole.USER)
        self.zev = create_managed_zev(name="Zugang", owner=self.manager, start_date=date(2026, 1, 1))
        self.client = APIClient()
        authenticate(self.client, self.manager)
        self.url = f"/api/v1/zev/zevs/{self.zev.pk}/access/"

    def test_the_list_shows_who_manages_through_a_role(self):
        account = make_user("zg_issuer", UserRole.USER)
        issuer = Participant.objects.create(zev=self.zev, user=account, last_name="Issuer", valid_from=date(2026, 1, 1))
        assign_role(self.zev, issuer.party, PartyRole.ISSUER, date(2026, 1, 1))
        rows = self.client.get(self.url).json()
        self.assertEqual([row["source"] for row in rows], ["grant", "role"])
        role_row = rows[1]
        self.assertEqual((role_row["user"]["email"], role_row["role"]), (account.email, "manager"))
        self.assertEqual(role_row["party_role"]["role"], "issuer")

    def test_access_for_a_party_with_a_login_goes_to_that_login(self):
        account = make_user("zg_tenant", UserRole.USER)
        tenant = Participant.objects.create(zev=self.zev, user=account, last_name="Tenant", valid_from=date(2026, 1, 1))
        response = self.client.post(self.url, {"party": str(tenant.party_id), "role": "viewer"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(ZevAccessGrant.objects.filter(zev=self.zev, user=account, role="viewer").exists())

    def test_a_party_without_a_login_is_invited_and_linked(self):
        agency = Party.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Verwaltung Nord", email="nord@example.com",
        )
        response = self.client.post(self.url, {"party": str(agency.pk), "role": "manager"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        account = User.objects.get(email="nord@example.com")
        self.assertFalse(account.is_active)
        agency.refresh_from_db()
        self.assertEqual(agency.user, account)
        self.assertEqual(mail.outbox[-1].to, ["nord@example.com"])
        event = AuditEvent.objects.filter(action_type="zev_access.invite").latest("created_at")
        self.assertEqual(event.metadata_json["party"], str(agency.pk))

    def test_a_party_without_an_email_cannot_be_invited(self):
        nobody = Party.objects.create(zev=self.zev, last_name="Nobody")
        response = self.client.post(self.url, {"party": str(nobody.pk), "role": "viewer"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("party", response.json())

    def test_email_or_party_but_not_both(self):
        party = Party.objects.create(zev=self.zev, last_name="Both", email="both@example.com")
        response = self.client.post(
            self.url, {"party": str(party.pk), "email": "both@example.com", "role": "viewer"}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_assigning_the_issuer_records_who_gets_access(self):
        account = make_user("zg_new_issuer", UserRole.USER)
        agency = Party.objects.create(zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Agentur", user=account)
        response = self.client.post("/api/v1/zev/party-roles/", {
            "zev": str(self.zev.pk), "party": str(agency.pk), "role": "issuer", "valid_from": "2026-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        event = AuditEvent.objects.filter(action_type="party_role.assign").latest("created_at")
        self.assertEqual(event.metadata_json["manager_accounts"], [account.email])
        parties = self.client.get(f"/api/v1/zev/parties/?zev_id={self.zev.pk}").json()
        parties = parties.get("results", parties) if isinstance(parties, dict) else parties
        self.assertEqual(next(item for item in parties if item["id"] == str(agency.pk))["accounts"][0]["email"], account.email)
