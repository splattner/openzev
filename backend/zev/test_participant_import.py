from datetime import date
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import AppSettings, User, UserRole
from audit.models import AuditEvent
from testing.helpers import authenticate, create_managed_zev, make_user

from . import access
from .models import (
    MeteringPoint, Participant, ParticipantOnboardingToken, Party, ZevAccessGrant, ZevAccessRole, ZevPartyRole,
)
from .participant_import import MAX_BYTES
from .serializers import ParticipantSerializer
from .test_manager_concurrency import contend

HEADER = "last_name,email,valid_from\n"
SINGLE = HEADER + "Meyer,shared@example.com,2026-01-01\n"
BATCH = (
    "\ufeffkind;first_name;last_name;organisation_name;email;phone;address_line1;address_line2;"
    "postal_code;city;valid_from;valid_to;notes;title;name_addition\r\n"
    'person;Zoë;Müller;;zoe@example.com;0041 22;Hauptweg 1;;0123;Zürich;01.01.2026;;"one\r\ntwo";dr;c/o A\r\n'
    'organisation;Leo;Rossi;"Lac; ""Soleil""";shared@example.com;;;;;Bern;2026-02-01;2026-02-28;;;\r\n'
)


def upload(client, zev, csv, token=None):
    data = {"file": SimpleUploadedFile("secret.csv", csv.encode() if isinstance(csv, str) else csv)}
    if token is not None:
        data["token"] = token
    action = "preview" if token is None else "confirm"
    return client.post(f"/api/v1/zev/participants/import-{action}/?zev_id={zev.pk}", data, format="multipart")


class ParticipantCsvTests(TestCase):
    def setUp(self):
        self.manager = make_user("manager_csv")
        self.zev = create_managed_zev(name="North", owner=self.manager)
        self.client = APIClient()
        authenticate(self.client, self.manager)

    def post(self, csv=SINGLE, *, token=None, zev=None):
        return upload(self.client, zev or self.zev, csv, token)

    def token(self, csv=SINGLE):
        response = self.post(csv)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["token"], response.data)
        return response.data["token"]

    def test_preview_is_read_only_and_commit_links_without_mutating_other_community(self):
        holder = make_user("shared")
        other = create_managed_zev(name="Private")
        private = Participant.objects.create(
            zev=other, user=holder, email="SHARED@example.com", last_name="Hidden", valid_from=date(2026, 2, 1),
        )
        before = (User.objects.count(), Party.objects.count(), AuditEvent.objects.count())
        preview = self.post(BATCH)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertNotIn("Hidden", str(preview.data))
        self.assertNotIn("user", str(preview.data["rows"]))
        self.assertEqual([r["line"] for r in preview.data["rows"]], [2, 4])
        self.assertEqual(before, (User.objects.count(), Party.objects.count(), AuditEvent.objects.count()))
        self.assertFalse(self.zev.participants.exists())
        result = self.post(BATCH, token=preview.data["token"])
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data, {"created": 2})
        person = self.zev.participants.get(party__kind="person")
        self.assertEqual((person.title, person.first_name, person.name_addition), ("dr", "Zoë", "c/o A"))
        self.assertEqual((person.postal_code, person.phone, person.notes), ("0123", "0041 22", "one\r\ntwo"))
        self.assertFalse(person.user.has_usable_password())
        self.assertEqual(person.valid_from, date(2026, 1, 1))
        self.assertIsNone(person.valid_to)
        company = self.zev.participants.get(party__kind="organisation")
        self.assertEqual(company.full_name, 'Lac; "Soleil"')
        self.assertEqual(company.valid_to, date(2026, 2, 28))
        self.assertEqual(company.user, holder)
        self.assertNotEqual(company.party_id, private.party_id)
        holder.refresh_from_db()
        self.assertEqual(holder.first_name, "")
        private.refresh_from_db()
        self.assertEqual(private.last_name, "Hidden")
        self.assertEqual(ZevAccessGrant.objects.count(), 1)
        self.assertFalse(ZevPartyRole.objects.exists())
        self.assertFalse(MeteringPoint.objects.exists())
        self.assertFalse(ParticipantOnboardingToken.objects.exists())
        self.assertFalse(mail.outbox)
        audit = AuditEvent.objects.get(zev=self.zev, action_type="participant.import")
        self.assertEqual(audit.metadata_json, {"created": 2})
        for value in ("Müller", "secret.csv", "example.com", "0123", preview.data["token"]):
            self.assertNotIn(value, str([audit.target_display, audit.summary, audit.metadata_json, audit.changes_json]))
        created = AuditEvent.objects.filter(zev=self.zev, action_type="participant.create")
        self.assertEqual(
            {(event.target_type, event.target_id, event.request_id) for event in created},
            {("zev.Participant", str(row.pk), audit.request_id) for row in (person, company)},
        )

    def test_invalid_rows_block_the_whole_file_with_line_and_field(self):
        response = self.post(
            "kind,last_name,email,valid_from,valid_to\n"
            "person,Ok,ok@example.org,2025-01-01,\n\n"
            "person,Me,bad,2025-02-29,\n"
            "person,,p@example.org,2026-01-01,\n"
            "organisation,Contact,c@example.org,2026-01-01,\n"
            "person,Short,s@example.org,2026-01-01,2025-12-31\n"
            "X,Test,x@example.org,2026-01-01,\n"
            "person,Missing\n"
            "person,Missing,,2026-01-01,\n"
            "person,Long, SA,l@example.org,2026-01-01,\n"
        )
        self.assertIsNone(response.data["token"])
        self.assertEqual({
            (row["line"], issue["field"], issue["code"])
            for row in response.data["rows"] for issue in row["issues"]
        }, {
            (4, "email", "email"), (4, "valid_from", "date"), (5, "last_name", "required"),
            (6, "organisation_name", "required"), (7, "valid_to", "range"), (8, "kind", "kind"),
            (9, "valid_from", "required"), (9, "email", "required"), (10, "email", "required"), (11, "", "width"),
        })
        self.assertFalse(Participant.objects.exists())

    def test_accepts_rows_without_trailing_empty_cells_and_short_dates(self):
        response = self.post("last_name;email;valid_from;city;notes\nMeyer;m@example.org;1.2.2026\n")
        self.assertTrue(response.data["token"], response.data)
        self.assertEqual(response.data["rows"][0]["values"], {
            "last_name": "Meyer", "email": "m@example.org", "valid_from": "2026-02-01", "kind": "person",
        })

    def test_ignores_only_completely_empty_columns_without_shifting_values(self):
        content = (
            "last_name;;email;valid_from;;\n"
            "Meyer; ;m@example.org;2026-01-01;;\n"
            "Rossi;;r@example.org;2026-02-01\n"
        )
        preview = self.post(content)
        self.assertTrue(preview.data["token"], preview.data)
        self.assertEqual(preview.data["rows"][0]["values"], {
            "last_name": "Meyer", "email": "m@example.org", "valid_from": "2026-01-01", "kind": "person",
        })
        for row in ("Jones;data;j@example.org;2026-03-01", "Jones;;j@example.org;2026-03-01;;data"):
            with self.subTest(row=row):
                response = self.post(content + row)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data["params"]["reason"], "column")
        self.assertEqual(self.post(content, token=preview.data["token"]).data, {"created": 2})

    def test_normalizes_kind_and_title_in_preview_and_confirmation(self):
        content = (
            "kind,title,last_name,organisation_name,email,valid_from\n"
            "Person,Dr,Meyer,,m@example.org,2026-01-01\n"
            "ORGANISATION,PROF,Rossi,Soleil,r@example.org,2026-01-01\n"
        )
        preview = self.post(content)
        self.assertTrue(preview.data["token"], preview.data)
        expected = [("person", "dr"), ("organisation", "prof")]
        self.assertEqual([(r["values"]["kind"], r["values"]["title"]) for r in preview.data["rows"]], expected)
        self.assertEqual(self.post(content, token=preview.data["token"]).status_code, 201)
        self.assertEqual(list(Party.objects.order_by("email").values_list("kind", "title")), expected)

    def test_reports_missing_names_alongside_invalid_or_missing_emails(self):
        response = self.post(
            "kind,last_name,organisation_name,email,valid_from\n"
            ",,,bad,2026-01-01\n"
            "Organisation,,,,2026-01-01\n"
        )
        self.assertIsNone(response.data["token"])
        self.assertEqual([
            {issue["field"]: issue["code"] for issue in row["issues"]} for row in response.data["rows"]
        ], [
            {"last_name": "required", "email": "email"},
            {"organisation_name": "required", "email": "required"},
        ])

    def test_long_email_addresses_keep_distinct_usernames_within_the_account_limit(self):
        local = "a" * 200
        addresses = [f"{local}@example.com", f"{local}@example.org"]
        content = HEADER + "".join(f"Meyer,{email},2026-01-01\n" for email in addresses)
        self.assertEqual(self.post(content, token=self.token(content)).data, {"created": 2})
        accounts = self.zev.participants.order_by("user__email").values_list("user__email", "user__username")
        limit = User._meta.get_field("username").max_length
        self.assertEqual(list(accounts), [(addresses[0], local[:limit]), (addresses[1], local[:limit - 1] + "2")])

    def test_rejects_bad_headers_encoding_quotes_and_limits(self):
        for content, code in [
            (b"\xff", "encoding"), ("", "empty"), (HEADER, "empty"),
            ('last_name,email,valid_from\n"unfinished', "syntax"),
            ("email,email,valid_from", "column"), ("last_name,email", "missing"),
            ("x" * (MAX_BYTES + 1), "size"), (HEADER + "Last,p@example.org,2026-01-01\n" * 101, "rows"),
            *((HEADER.strip() + "," + field, "column") for field in ("user", "zev", "party", "roles", "meter_id")),
        ]:
            with self.subTest(code=code):
                response = self.post(content)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data["params"]["reason"], code)

    def test_duplicate_and_replay_but_distinct_starts_can_share_an_account(self):
        repeated = self.post(SINGLE + "Changed, SHARED@example.com ,01.01.2026\n")
        self.assertIsNone(repeated.data["token"])
        self.assertEqual(repeated.data["rows"][1]["issues"], [
            {"field": "email", "code": "repeat", "other_line": 2},
        ])
        content = (SINGLE + "Meyer,SHARED@example.com,2027-01-01\n").replace(",", "\t")
        token, second = self.token(content), self.token()
        self.assertEqual(self.post(content, token=token).status_code, 201)
        self.assertEqual(self.post(token=second).status_code, 409)
        self.assertEqual(self.post().data["rows"][0]["issues"][0]["code"], "exists")
        first, last = self.zev.participants.all()
        self.assertEqual(first.user_id, last.user_id)
        self.zev.participants.update(valid_from=date(2024, 1, 1))
        self.assertEqual(self.post(content, token=token).status_code, 409)
        self.assertEqual(self.zev.participants.count(), 2)

    def test_token_binds_file_actor_community_and_expiry(self):
        token = self.token()
        other = create_managed_zev(name="South", owner=self.manager)
        self.assertEqual(self.post(token=token, zev=other).status_code, 409)
        self.assertEqual(self.post(SINGLE + "\n", token=token).status_code, 409)
        self.assertEqual(self.post(token=token + "x").status_code, 409)
        with patch("django.core.signing.TimestampSigner.timestamp", return_value="1"):
            expired = self.token()
        self.assertEqual(self.post(token=expired).status_code, 409)
        authenticate(self.client, make_user("csv_admin", UserRole.ADMIN))
        self.assertEqual(self.post(token=token).status_code, 409)
        self.assertFalse(Participant.objects.exists())

    def test_viewer_participant_foreign_manager_and_disabled_community_are_denied(self):
        token = self.token()
        other = create_managed_zev(name="South")
        refused = self.post(zev=other)
        self.assertEqual(refused.status_code, 403)
        self.assertEqual((refused.data["code"], refused.data["params"]), ("participant_csv_invalid", {"reason": "community"}))
        self.assertEqual(self.post(zev=other, token=token).status_code, 403)
        viewer, member = make_user("csv_viewer"), make_user("csv_only")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER, valid_from=date(2020, 1, 1))
        Participant.objects.create(zev=self.zev, user=member, last_name="Tenant", valid_from=date(2020, 1, 1))
        for actor in (viewer, member):
            authenticate(self.client, actor)
            self.assertEqual(self.post().status_code, 403)
            self.assertEqual(self.post(token=token).status_code, 403)
        self.zev.disabled_at = timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        for actor in (self.manager, make_user("csv_admin", UserRole.ADMIN)):
            authenticate(self.client, actor)
            self.assertEqual(self.post().status_code, 403)
            self.assertEqual(self.post(token=token).status_code, 403)

    def test_reloads_authority_after_lock_wait(self):
        token = self.token()
        def revoke(*args):
            ZevAccessGrant.objects.filter(user=self.manager).delete()

        with patch.object(access, "lock_zevs", side_effect=revoke):
            self.assertEqual(self.post(token=token).status_code, 403)
        self.assertFalse(Participant.objects.exists())

    def test_protected_holder_rechecked_on_confirmation_and_after_a_race(self):
        token = self.token()
        protected = make_user("shared", may_create_zev=True)
        self.assertEqual(self.post(token=token).status_code, 409)
        preview = self.post()
        self.assertEqual(preview.data["rows"][0]["issues"], [{"field": "email", "code": "protected"}])
        self.assertIsNone(preview.data["token"])
        # Holder appears only when the service locks the account for creation.
        with patch("zev.serializers.account_for_email", return_value=None):
            self.assertEqual(self.post(token=token).status_code, 409)
        self.assertFalse(Party.objects.exists())
        authenticate(self.client, make_user("csv_admin", UserRole.ADMIN))
        self.assertEqual(self.post(token=self.token()).status_code, 201)
        self.assertEqual(Participant.objects.get().user, protected)

    def test_single_creation_rechecks_a_protected_holder_after_a_race(self):
        make_user("shared", may_create_zev=True)
        with patch("zev.serializers.account_for_email", return_value=None):
            response = self.client.post("/api/v1/zev/participants/", {
                "zev": str(self.zev.pk), "last_name": "Meyer", "email": "shared@example.com", "valid_from": "2026-01-01",
            }, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("user", response.data)
        self.assertFalse(Party.objects.exists())

    def test_failure_after_first_create_or_during_audit_rolls_back(self):
        token = self.token(BATCH)
        original = ParticipantSerializer.create
        def fail_second(serializer, data):
            if Participant.objects.exists():
                raise RuntimeError("second row")
            return original(serializer, data)

        for failure in (
            patch.object(ParticipantSerializer, "create", fail_second),
            patch("zev.participant_import.record_audit_event", side_effect=RuntimeError("audit")),
        ):
            with failure, self.assertRaises(RuntimeError):
                self.post(BATCH, token=token)
            self.assertFalse(Participant.objects.exists())
            self.assertFalse(Party.objects.exists())
            self.assertEqual(User.objects.count(), 1)
            self.assertFalse(AuditEvent.objects.filter(action_type__in=["participant.import", "participant.create"]).exists())


@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks")
def test_concurrent_confirmations_create_one_batch(transactional_db):
    # Create settings before threads start so authentication cannot serialize the requests.
    AppSettings.load()
    manager = make_user("manager_csv")
    zev = create_managed_zev(name="North", owner=manager)

    def client():
        api = APIClient()
        authenticate(api, manager)
        return api

    tokens = [upload(client(), zev, SINGLE).data["token"] for _ in range(2)]
    first, second = contend(*(lambda token=token: upload(client(), zev, SINGLE, token) for token in tokens))
    assert (first.status_code, second.status_code) == (201, 409), (first.data, second.data)
    assert second.data["code"] == "participant_csv_stale"
    assert Participant.objects.filter(zev=zev).count() == 1
    for action in ("participant.import", "participant.create"):
        assert AuditEvent.objects.filter(zev=zev, action_type=action).count() == 1
