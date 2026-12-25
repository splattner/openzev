"""The Participants row reads assignment windows and frozen contracts, without issuing or delivering."""

from datetime import date, timedelta
from uuid import UUID

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from inbox.models import DeliveredDocument
from invoices.models import ContractIssue
from testing.factories import (
    AdminFactory, MeteringPointAssignmentFactory, MeteringPointFactory, ParticipantFactory, UserFactory, ZevFactory,
)
from testing.helpers import authenticate
from zev.models import PartyKind, ZevAccessGrant, ZevAccessRole


class ParticipantHistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = UserFactory()
        cls.viewer = UserFactory()
        cls.tenant = UserFactory()
        cls.zev = ZevFactory(owner=cls.manager)
        ZevAccessGrant.objects.create(zev=cls.zev, user=cls.viewer, role=ZevAccessRole.VIEWER)
        cls.participant = ParticipantFactory(zev=cls.zev, user=cls.tenant)
        cls.base = f"/api/v1/zev/participants/{cls.participant.pk}/"
        for version in (1, 2):
            ContractIssue.objects.create(
                participant=cls.participant, version=version, document_number=f"CTR-{version}", language="de",
                rendered_on=date(2026, 1, version), context_hash="a" * 64, pdf=f"%PDF-{version}".encode(),
            )

    def setUp(self):
        self.client = APIClient()
        authenticate(self.client, self.manager)

    def test_history_returns_assignment_windows_and_contract_metadata(self):
        meter = MeteringPointFactory(zev=self.zev, location_description="Garage")
        first = MeteringPointAssignmentFactory(
            participant=self.participant, metering_point=meter, valid_to=date(2026, 1, 31),
        )
        other = ParticipantFactory(zev=self.zev, user=self.tenant)
        MeteringPointAssignmentFactory(
            participant=other, metering_point=meter, valid_from=date(2026, 2, 1), valid_to=date(2026, 2, 28),
        )
        last = MeteringPointAssignmentFactory(
            participant=self.participant, metering_point=meter, valid_from=date(2026, 3, 1), allocation_mode="community",
        )

        response = self.client.get(self.base + "history/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "assignments": [
                {"id": str(last.pk), "meter_id": meter.meter_id, "location_description": "Garage",
                 "valid_from": "2026-03-01", "valid_to": None, "allocation_mode": "community"},
                {"id": str(first.pk), "meter_id": meter.meter_id, "location_description": "Garage",
                 "valid_from": "2026-01-01", "valid_to": "2026-01-31", "allocation_mode": "personal"},
            ],
            "contracts": [
                {"version": 2, "document_number": "CTR-2", "rendered_on": "2026-01-02"},
                {"version": 1, "document_number": "CTR-1", "rendered_on": "2026-01-01"},
            ],
        })
        self.assertFalse(AuditEvent.objects.filter(action_type="contract.download").exists())

    def test_assignments_with_the_same_start_use_creation_time_then_id(self):
        older, high, low = [
            MeteringPointAssignmentFactory(
                id=UUID(int=n), participant=self.participant, metering_point=MeteringPointFactory(zev=self.zev),
            )
            for n in (1, 3, 2)
        ]
        self.participant.metering_point_assignments.filter(pk__in=[high.pk, low.pk]).update(
            created_at=older.created_at + timedelta(seconds=1),
        )
        rows = self.client.get(self.base + "history/").json()["assignments"]
        self.assertEqual([row["id"] for row in rows], [str(low.pk), str(high.pk), str(older.pk)])

    def test_download_returns_the_requested_bytes_and_audits_only_the_download(self):
        response = self.client.get(self.base + "contract-versions/1/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-1")
        self.assertEqual(response["Content-Type"], "application/pdf")
        filename = f"contract_{self.participant.last_name}_{self.participant.first_name}_v1.pdf"
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="{filename}"')
        event = AuditEvent.objects.get(action_type="contract.download")
        self.assertEqual(event.metadata_json["version"], 1)
        self.assertEqual(event.metadata_json["document_number"], "CTR-1")
        self.assertEqual(event.actor_user, self.manager)
        self.assertFalse(AuditEvent.objects.filter(action_type="contract.issue").exists())
        self.assertEqual(ContractIssue.objects.count(), 2)
        self.assertFalse(DeliveredDocument.objects.exists())

    def test_the_contract_of_an_organisation_is_named_after_it(self):
        self.participant.kind = PartyKind.ORGANISATION
        self.participant.organisation_name = "Soleil SA"
        self.participant.save()
        response = self.client.get(self.base + "contract-versions/1/")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="contract_Soleil SA_v1.pdf"')

    def test_empty_history_and_unknown_versions_never_fall_back_to_another_pdf(self):
        other = ParticipantFactory(zev=self.zev, user=self.tenant)
        base = f"/api/v1/zev/participants/{other.pk}/"
        self.assertEqual(self.client.get(base + "history/").json(), {"assignments": [], "contracts": []})
        self.assertEqual(self.client.get(base + "contract-versions/1/").status_code, 404)
        for version in ("3", "0", "bad", "3000000000", "9999999999"):
            self.assertEqual(self.client.get(self.base + f"contract-versions/{version}/").status_code, 404)
        self.assertFalse(AuditEvent.objects.filter(action_type="contract.download").exists())

    def test_both_reads_require_view_access_to_the_participants_community(self):
        admin = AdminFactory()
        outsider = UserFactory()
        other = ZevFactory(owner=outsider)
        for path in ("history/", "contract-versions/1/"):
            url = self.base + path
            self.assertEqual(APIClient().get(url).status_code, 401)
            for user, expected in ((self.tenant, 403), (outsider, 404), (self.viewer, 200), (admin, 200)):
                authenticate(self.client, user)
                self.assertEqual(self.client.get(url).status_code, expected)
            self.assertEqual(self.client.get(url, {"zev_id": other.pk}).status_code, 404)
            self.assertEqual(self.client.post(url).status_code, 405)

        # Viewing another community cannot turn a participant link here into archive access.
        ZevAccessGrant.objects.create(zev=other, user=self.tenant, role=ZevAccessRole.VIEWER)
        authenticate(self.client, self.tenant)
        self.assertEqual(self.client.get(self.base + "history/").status_code, 403)
        self.assertEqual(self.client.get(self.base + "contract-versions/1/").status_code, 403)
        self.assertEqual(self.client.get(self.base + "contract-pdf/").content, b"%PDF-2")

    def test_disabled_community_keeps_read_access_for_managers_and_viewers(self):
        self.zev.disabled_at = timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        for user in (self.manager, self.viewer):
            authenticate(self.client, user)
            self.assertEqual(self.client.get(self.base + "history/").status_code, 200)
            self.assertEqual(self.client.get(self.base + "contract-versions/1/").content, b"%PDF-1")
