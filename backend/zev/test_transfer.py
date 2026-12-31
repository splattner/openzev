"""Coverage for whole-ZEV export and import.

The interesting assertions are about what an archive is *not* allowed to do.
An import runs as the importing user and creates real billing data, so the
tests that earn their keep are the ones proving a hostile or broken archive
cannot link an account it does not own, cannot half-create a ZEV, and cannot be
read at all when its format version is one this instance does not understand.
"""

import csv
import io
import json
import struct
import zipfile
from datetime import date, datetime, time, timezone
from decimal import Decimal

from django.db import transaction
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from inbox.models import DeliveredDocument
from invoices.models import (
    BankTransaction, Charge, Credit, CreditApplication, Invoice, InvoiceItem, InvoiceStatus, ItemisedBankEntry, Payment,
)
from metering.models import ImportLog, MeterReading, QuarantinedReading, ReadingResolution, SupplementarySource
from metering.importers.sdatch_importer import import_sdatch
from testing.sdat import build_block, build_e66
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import (
    BillingMode, EnergyType, FeedInPricingMode, FeedInRole, PeriodType, Tariff, TariffCategory, TariffPeriod,
)
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.models import (
    Building,
    PvPlane,
    MeteringPoint,
    MeteringPointAssignment,
    MeteringPointType,
    NonImportedMeterId,
    Participant,
    Party,
    PartyKind,
    PartyRole,
    Zev,
    ZevAccessGrant,
    ZevPartyRole,
)
from zev import access
from zev.parties import assign_role, issuer_on
from zev.transfer import ArchiveError, ImportFailed, build_archive, import_archive
from zev.transfer.schema import FORMAT_VERSION, MANIFEST_NAME, OPT_IN_SECTIONS, QUARANTINE_DIR, SECTIONS, missing_dependencies
from django.core.files.uploadedfile import SimpleUploadedFile

ZEV_URL = "/api/v1/zev/zevs"
READING_CSV_HEADER = (
    b"meter_id,timestamp,energy_kwh,direction,resolution,import_source,source_creation,"
    b"source_document_id,source_delivery_id,business_reason,condition,source_product,source_unit,source_meter_id\n"
)


def build_populated_zev(owner, *, name="Transfer ZEV", meter_prefix="TR"):
    """A ZEV holding one of everything the archive can carry."""
    zev = create_managed_zev(
        name=name,
        owner=owner,
        grid_operator="Testwerke AG",
        invoice_prefix="TRF",
        invoice_counter=3,
        bank_iban="CH9300762011623852957",
        notes="Community notes",
        local_tariff_notes="Local tariff conditions",
        tariff_overview_note="Two tariffs were merged",
    )

    # Two participants sharing a surname: an assignment that survives this is
    # being remapped by id, not matched by name.
    alice = Participant.objects.create(
        zev=zev, first_name="Alice", last_name="Muster", email="alice@example.com",
        address_line1="Hauptstrasse 1", postal_code="8000", city="Zurich",
        valid_from=date(2026, 1, 1),
    )
    bob = Participant.objects.create(
        zev=zev, first_name="Bob", last_name="Muster", email="bob@example.com",
        valid_from=date(2026, 1, 1),
    )

    consumption = MeteringPoint.objects.create(
        zev=zev, meter_id=f"{meter_prefix}-CONS-1", meter_type=MeteringPointType.CONSUMPTION,
        location_description="Wohnung 1",
    )
    production = MeteringPoint.objects.create(
        zev=zev, meter_id=f"{meter_prefix}-PROD-1", meter_type=MeteringPointType.PRODUCTION,
    )
    MeteringPointAssignment.objects.create(
        metering_point=consumption, participant=bob, valid_from=date(2026, 1, 1),
    )
    MeteringPointAssignment.objects.create(
        metering_point=production, participant=alice, valid_from=date(2026, 1, 1),
    )

    tariff = Tariff.objects.create(
        zev=zev, name="Local solar", category=TariffCategory.ENERGY,
        billing_mode=BillingMode.ENERGY, energy_type=EnergyType.LOCAL,
        valid_from=date(2026, 1, 1),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.HIGH, price_chf_per_kwh=Decimal("0.18500"),
        time_from=time(7, 0), time_to=time(20, 0), weekdays="0,1,2,3,4",
    )

    MeterReading.objects.create(
        metering_point=consumption, timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        energy_kwh=Decimal("1.2500"), direction="in", resolution=ReadingResolution.HOURLY,
    )
    MeterReading.objects.create(
        metering_point=consumption, timestamp=datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc),
        energy_kwh=Decimal("2.5000"), direction="in", resolution=ReadingResolution.HOURLY,
    )
    MeterReading.objects.create(
        metering_point=production, timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        energy_kwh=Decimal("4.0000"), direction="out", resolution=ReadingResolution.HOURLY,
    )

    invoice = Invoice.objects.create(
        zev=zev, participant=alice, invoice_number="TRF-00002",
        period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
        status=InvoiceStatus.SENT, subtotal_chf=Decimal("42.00"), total_chf=Decimal("45.36"),
        vat_rate=Decimal("0.0800"), vat_chf=Decimal("3.36"),
        total_local_sold_kwh=Decimal("200.0000"), local_sale_chf=Decimal("40.00"),
        local_sale_feed_in_chf=Decimal("16.00"),
    )
    InvoiceItem.objects.create(
        invoice=invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
        description="Solar energy", quantity_kwh=Decimal("100.0000"), is_local_sale=False,
        unit_price_chf=Decimal("0.42000"), total_chf=Decimal("42.00"),
    )
    # Generated on 1 February and approved a day later, when approval did not set the dates yet.
    Invoice.objects.filter(pk=invoice.pk).update(
        approved_at=datetime(2026, 2, 2, 8, 0, tzinfo=timezone.utc),
        invoice_date=date(2026, 2, 1), due_date=date(2026, 3, 3),
    )
    Payment.objects.create(invoice=invoice, amount_chf=Decimal("20.00"), paid_on=date(2026, 2, 20), note="Teilzahlung")
    ItemisedBankEntry.objects.create(zev=zev, entry_key="b" * 64, detail_key="a" * 64)
    bank_transaction = BankTransaction.objects.create(
        zev=zev, dedupe_key="a" * 64, account="CH9300762011623852957", amount=Decimal("7.00"), currency="CHF",
        booked_on=date(2026, 3, 2), reference="RF18539007547034", debtor_name="Alice Muster", remittance="Strom",
        status=BankTransaction.Status.OPEN, reason=BankTransaction.Reason.OVERPAID,
    )
    Payment.objects.create(
        invoice=invoice, amount_chf=Decimal("5.00"), paid_on=date(2026, 3, 2), source=Payment.Source.BANK_FILE,
        bank_transaction=bank_transaction,
    )
    Credit.objects.create(
        zev=zev, participant=alice, source_invoice=invoice, credit_number="CN-00001", kind="adjustment",
        reason="Overcharged", amount_chf=Decimal("5.40"), vat_mode="registered",
        vat_rate=Decimal("0.0800"), vat_chf=Decimal("0.40"),
    )
    Zev.objects.filter(pk=zev.pk).update(credit_note_counter=2)
    return zev


def export_to_bytes(zev, sections=None):
    buffer = io.BytesIO()
    build_archive(zev, sections, buffer)
    return buffer.getvalue()


def reading_member(meter_id):
    """The ZIP member name the exporter derives from ``meter_id``."""
    from zev.transfer.export import _reading_csv_name

    return _reading_csv_name(meter_id)


def export_and_clear(zev, sections=None):
    """Export ``zev``, then delete it so its meter ids are free again.

    Meter ids are unique instance-wide, so importing an archive back into the
    instance it came from collides on every meter — correct behaviour, and
    exactly what a round-trip test must get out of the way to test anything
    else. ``Invoice.zev`` is PROTECT, so invoices go first.
    """
    raw = export_to_bytes(zev, sections)
    CreditApplication.objects.filter(credit__zev=zev).delete()
    Credit.objects.filter(zev=zev).delete()
    Invoice.objects.filter(zev=zev).delete()
    zev.delete()
    return raw


def rewrite_archive(raw, *, replace=None, drop=()):
    """Return a copy of ``raw`` with members replaced or removed."""
    replace = replace or {}
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            if name in drop:
                continue
            payload = replace.get(name, source.read(name))
            if not isinstance(payload, bytes):
                payload = json.dumps(payload).encode("utf-8")
            target.writestr(name, payload)
        for name, payload in replace.items():
            if name not in source.namelist():
                target.writestr(name, payload if isinstance(payload, bytes) else json.dumps(payload).encode())
    return out.getvalue()


def as_format_version(raw, version, *, replace=None):
    """``raw`` rewritten as an archive of an older ``version``.

    Before format 6 there is no buildings file. Before format 5 a participant carried its party's fields flat and there were
    no parties or roles files, so those are folded back into the participants.
    ``replace`` rewrites further members on top.
    """
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read(MANIFEST_NAME))
        parties = json.loads(archive.read("parties.json")) if "parties.json" in names else []
        participants = json.loads(archive.read("participants.json")) if "participants.json" in names else None
    manifest["format_version"] = version
    members = {MANIFEST_NAME: manifest}
    drop = ()
    if version < 5:
        manifest["counts"].pop("parties", None)
        manifest["counts"].pop("party_roles", None)
        drop = ("parties.json", "party_roles.json")
        if participants is not None:
            by_id = {party["id"]: party for party in parties}
            flat = []
            for participant in participants:
                party = {key: value for key, value in by_id[participant.pop("party_id")].items() if key not in ("id", "notes")}
                flat.append({**party, **participant})
            members["participants.json"] = flat
    if version < 6:
        manifest["counts"].pop("buildings", None)
        drop = (*drop, "buildings.json")
    if version < 11:
        manifest["sections"] = [name for name in manifest["sections"] if name != "delivered_documents"]
        manifest["counts"].pop("delivered_documents", None)
        drop = (*drop, "delivered_documents.json")
    if version < 21:
        manifest["counts"].pop("non_imported_meter_ids", None)
        drop = (*drop, "non_imported_meter_ids.json")
    if version < 19:
        # Older exports never contained a bank source or a bank link.
        if "invoices.json" in names:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                invoices = json.loads(archive.read("invoices.json"))
            for invoice in invoices:
                for payment in invoice.get("payments", []):
                    payment.pop("bank_transaction_id", None)
                    if payment["source"] == Payment.Source.BANK_FILE:
                        payment["source"] = Payment.Source.MANUAL
            members["invoices.json"] = invoices
        manifest["counts"].pop("bank_transactions", None)
        drop = (*drop, "bank_transactions.json")
    if version < 20:
        for key in ("boundary_meters", "boundary_readings", "boundary_profiles"):
            manifest["counts"].pop(key, None)
        drop = (*drop, "boundary_config.json", "boundary_readings.csv")
    members.update(replace or {})
    return rewrite_archive(raw, replace=members, drop=drop)


class SectionDependencyTests(TestCase):
    def test_readings_require_metering_points(self):
        self.assertEqual(missing_dependencies(["readings"]), {"readings": ["metering_points"]})

    def test_assignments_require_participants(self):
        self.assertEqual(
            missing_dependencies(["metering_points"]), {"metering_points": ["participants"]}
        )

    def test_a_complete_selection_has_no_gaps(self):
        self.assertEqual(missing_dependencies(SECTIONS), {})

    def test_export_refuses_an_incomplete_selection(self):
        owner = make_user("dep_owner", UserRole.USER)
        zev = create_managed_zev(name="Deps", owner=owner)
        with self.assertRaises(ValueError) as ctx:
            export_to_bytes(zev, ["readings"])
        self.assertIn("metering_points", str(ctx.exception))

    def test_export_refuses_to_run_inside_an_outer_transaction(self):
        owner = make_user("dep_owner2", UserRole.USER)
        zev = create_managed_zev(name="Deps", owner=owner)
        buffer = io.BytesIO()
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                build_archive(zev, SECTIONS, buffer)


class ArchiveShapeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("shape_owner", UserRole.USER)
        cls.zev = build_populated_zev(cls.owner, meter_prefix="SHAPE")

    def test_archive_contains_a_manifest_and_one_csv_per_meter(self):
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev))) as archive:
            names = set(archive.namelist())
            manifest = json.loads(archive.read(MANIFEST_NAME))
        self.assertIn("zev.json", names)
        self.assertIn(reading_member("SHAPE-CONS-1"), names)
        self.assertIn(reading_member("SHAPE-PROD-1"), names)
        self.assertEqual(manifest["format_version"], FORMAT_VERSION)
        self.assertEqual(manifest["counts"]["readings"], 3)

    def test_manifest_keeps_the_source_ids_so_a_restore_stays_possible(self):
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev))) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        self.assertEqual(manifest["source_zev"]["id"], str(self.zev.id))

    def test_the_archive_never_carries_an_account_reference(self):
        """An export must not be able to grant anybody access to anything."""
        self.zev.participants.update(user=self.owner)
        raw = export_to_bytes(self.zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
            zev_payload = json.loads(archive.read("zev.json"))
        for entry in participants:
            self.assertNotIn("user", entry)
        self.assertNotIn("owner", zev_payload)
        self.assertNotIn(self.owner.username.encode(), raw)

    def test_export_contains_the_behind_meter_generation_field(self):
        production = self.zev.metering_points.get(meter_id="SHAPE-PROD-1")
        production.has_behind_meter_generation = True
        production.save(update_fields=["has_behind_meter_generation"])

        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev))) as archive:
            points = json.loads(archive.read("metering_points.json"))
        by_meter_id = {p["meter_id"]: p for p in points}
        self.assertTrue(by_meter_id["SHAPE-PROD-1"]["has_behind_meter_generation"])
        self.assertFalse(by_meter_id["SHAPE-CONS-1"]["has_behind_meter_generation"])

    def test_selecting_one_section_leaves_the_others_out(self):
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev, ["tariffs"]))) as archive:
            names = set(archive.namelist())
        self.assertEqual(names, {MANIFEST_NAME, "tariffs.json"})

    def test_a_meter_id_with_a_path_separator_cannot_escape_the_readings_folder(self):
        MeteringPoint.objects.create(
            zev=self.zev, meter_id="../../etc/passwd", meter_type=MeteringPointType.CONSUMPTION
        )
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev))) as archive:
            names = archive.namelist()
        self.assertTrue(all(name.startswith((
            "readings/", "manifest", "zev.", "participants", "parties", "party_roles", "buildings", "metering",
            "tariffs", "charges", "invoices", "bank_transactions", "delivered_documents", "boundary_config.json", "boundary_readings.csv",
            "non_imported_meter_ids",
        )) for name in names))
        self.assertNotIn("../../etc/passwd.csv", names)
        self.assertTrue(any(name.startswith("readings/.._.._etc_passwd-") for name in names))

    def test_two_meter_ids_that_sanitise_to_one_name_still_get_separate_members(self):
        """``A/B`` and ``A_B`` must not share a ZIP member — the archive would
        silently drop one meter's readings, which a backup must never do."""
        first = MeteringPoint.objects.create(
            zev=self.zev, meter_id="M/1", meter_type=MeteringPointType.CONSUMPTION
        )
        second = MeteringPoint.objects.create(
            zev=self.zev, meter_id="M_1", meter_type=MeteringPointType.CONSUMPTION
        )
        MeterReading.objects.create(
            metering_point=first,
            timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.0000"), direction="in",
        )
        MeterReading.objects.create(
            metering_point=second,
            timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("2.0000"), direction="in",
        )
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev))) as archive:
            # Both ids sanitise to the same stem; the hash suffix keeps them apart.
            reading_members = sorted(
                name for name in archive.namelist() if name.startswith("readings/M_1-")
            )
            contents = "".join(archive.read(name).decode() for name in reading_members)
        self.assertEqual(len(reading_members), 2)
        self.assertIn("M/1", contents)
        self.assertIn("M_1", contents)

class RoundTripTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("rt_owner", UserRole.USER)
        cls.importer = make_user("rt_importer", UserRole.ADMIN)
        cls.source = build_populated_zev(cls.owner, meter_prefix="RT")

    def _import(self, raw=None, **kwargs):
        raw = raw if raw is not None else export_and_clear(self.source)
        return import_archive(io.BytesIO(raw), owner=self.importer, **kwargs)

    def test_every_section_arrives(self):
        result = self._import()
        imported = Zev.objects.get(pk=result["zev_id"])

        self.assertNotEqual(imported.pk, self.source.pk)
        self.assertTrue(access.can_manage(self.importer, imported))
        self.assertEqual(imported.name, self.source.name)
        self.assertEqual(imported.grid_operator, "Testwerke AG")
        self.assertEqual(imported.local_tariff_notes, "Local tariff conditions")
        self.assertEqual(imported.tariff_overview_note, "Two tariffs were merged")
        self.assertEqual(imported.participants.count(), 2)
        self.assertEqual(imported.metering_points.count(), 2)
        self.assertEqual(imported.tariffs.count(), 1)
        self.assertEqual(imported.invoices.count(), 1)
        self.assertEqual(
            MeterReading.objects.filter(metering_point__zev=imported).count(), 3
        )

    def set_structured_reference(self):
        invoice = self.source.invoices.get()
        invoice.payment_iban = self.source.bank_iban
        invoice.reference_type = "SCOR"
        invoice.payment_reference = "RF18539007547034"
        invoice.issuer = {"iban": self.source.bank_iban}
        invoice.save()
        return invoice

    def test_structured_reference_round_trip(self):
        self.source.scor_enabled = True
        self.source.qr_creditor_number = "001234"
        self.source.save(update_fields=["scor_enabled", "qr_creditor_number"])
        invoice = self.set_structured_reference()
        imported = Zev.objects.get(pk=self._import()["zev_id"])
        copied = imported.invoices.get()
        self.assertEqual((copied.reference_type, copied.payment_reference, copied.issuer), (
            invoice.reference_type, invoice.payment_reference, invoice.issuer,
        ))
        self.assertTrue(imported.scor_enabled)
        self.assertEqual(imported.qr_creditor_number, "001234")
        self.assertEqual(copied.payment_iban, invoice.payment_iban)

    def test_draft_reference_tracks_the_imported_issuer(self):
        invoice = self.set_structured_reference()
        invoice.status = InvoiceStatus.DRAFT
        invoice.issuer["party"] = str(invoice.participant.party_id)
        invoice.save(update_fields=["status", "issuer"])
        imported = Zev.objects.get(pk=self._import()["zev_id"])
        draft = imported.invoices.get()
        self.assertEqual(draft.issuer["party"], str(draft.participant.party_id))
        self.assertEqual(draft.payment_reference, invoice.payment_reference)

    def test_an_import_cannot_duplicate_a_reference_on_an_existing_account(self):
        invoice = self.set_structured_reference()
        raw = export_to_bytes(self.source, ["zev", "participants", "invoices"])
        with self.assertRaises(ImportFailed) as failure:
            self._import(raw)
        self.assertIn("already uses this payment reference", str(failure.exception.errors))
        self.assertEqual(failure.exception.errors[0]["diagnostics"]["__all__"], [
            {"code": "duplicate_payment_reference", "params": {}},
        ])
        self.assertEqual(Invoice.objects.filter(payment_reference=invoice.payment_reference).count(), 1)

    def test_legacy_settings_without_scor_keep_it_disabled(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            settings = json.loads(archive.read("zev.json"))
        del settings["scor_enabled"]
        legacy = as_format_version(raw, 15, replace={"zev.json": settings})

        imported = Zev.objects.get(pk=self._import(legacy)["zev_id"])
        self.assertFalse(imported.scor_enabled)

    def test_archived_payment_data_must_match_the_account_and_issuer(self):
        self.set_structured_reference()
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            row, = json.loads(archive.read("invoices.json"))
        for changes, expected in [
            ({"payment_reference": "RF17539007547034"}, "Invalid payment reference"),
            ({"reference_type": "QRR"}, "Invalid payment reference"),
            ({"issuer": {"iban": "CH4431999123000889012"}}, "must match"),
        ]:
            with self.subTest(changes=changes):
                altered = rewrite_archive(raw, replace={"invoices.json": [{**row, **changes}]})
                with self.assertRaises(ImportFailed) as failure:
                    self._import(altered)
                self.assertIn(expected, str(failure.exception.errors))

    def test_legacy_reference_fields_can_only_be_absent_in_older_archives(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        for field in ("payment_reference", "reference_type", "payment_iban"):
            del invoices[0][field]
        without_references = rewrite_archive(raw, replace={"invoices.json": invoices})
        with self.assertRaises(ImportFailed) as failure:
            self._import(without_references)
        self.assertIn("Missing reference fields", str(failure.exception.errors))
        imported = self._import(as_format_version(without_references, 15))
        invoice = Invoice.objects.get(zev_id=imported["zev_id"])
        self.assertEqual((invoice.reference_type, invoice.payment_reference, invoice.payment_iban), ("NON", "", ""))

    def test_an_imported_invoice_reports_no_document(self):
        """The PDF does not travel, so its status must not either.

        An imported invoice claiming "ready" would point the UI at a file the
        archive never carried, and would keep the row out of the regeneration
        the new instance actually needs.
        """
        from invoices.models import InvoicePdfStatus

        result = self._import()
        imported = Zev.objects.get(pk=result["zev_id"])

        for invoice in imported.invoices.all():
            self.assertEqual(invoice.pdf_status, InvoicePdfStatus.NONE)
            self.assertFalse(invoice.pdf_file)

    def test_assignments_follow_the_right_participant_not_the_matching_surname(self):
        result = self._import()
        imported = Zev.objects.get(pk=result["zev_id"])
        holders = {
            assignment.metering_point.meter_id: assignment.participant.first_name
            for assignment in MeteringPointAssignment.objects.filter(
                metering_point__zev=imported
            )
        }
        self.assertEqual(holders, {"RT-CONS-1": "Bob", "RT-PROD-1": "Alice"})

    def test_behind_meter_generation_round_trips_and_defaults_false_when_absent(self):
        """The flagged production meter keeps its flag; the unflagged one imports False."""
        self.source.metering_points.filter(meter_id="RT-PROD-1").update(
            has_behind_meter_generation=True
        )
        result = self._import()
        imported_points = {
            mp.meter_id: mp.has_behind_meter_generation
            for mp in MeteringPoint.objects.filter(zev_id=result["zev_id"])
        }
        self.assertEqual(
            imported_points, {"RT-CONS-1": False, "RT-PROD-1": True}
        )

    def test_metering_points_json_without_the_field_imports_as_false(self):
        """An archive written before this field existed must still import cleanly."""
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            points = json.loads(archive.read("metering_points.json"))
        for point in points:
            point.pop("has_behind_meter_generation", None)

        rewritten = rewrite_archive(raw, replace={"metering_points.json": points})
        result = import_archive(io.BytesIO(rewritten), owner=self.importer)
        self.assertTrue(
            MeteringPoint.objects.filter(
                zev_id=result["zev_id"], has_behind_meter_generation=False
            ).exists()
        )

    def test_participants_arrive_unlinked_even_when_an_account_shares_the_email(self):
        """Re-linking by email would let an edited archive hand over an account."""
        existing = make_user("alice_account", UserRole.USER)
        Party.objects.filter(participations__in=self.source.participants.filter(party__first_name="Alice")).update(
            email=existing.email,
        )
        result = self._import()
        imported = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(imported.participants.filter(user__isnull=False).count(), 0)

    def test_readings_keep_their_resolution_and_values(self):
        result = self._import()
        readings = MeterReading.objects.filter(
            metering_point__zev_id=result["zev_id"], metering_point__meter_id="RT-CONS-1"
        ).order_by("timestamp")
        self.assertEqual([r.energy_kwh for r in readings], [Decimal("1.2500"), Decimal("2.5000")])
        self.assertEqual({r.resolution for r in readings}, {ReadingResolution.HOURLY})

    def test_half_hour_archive_restores_kwh_without_power_conversion(self):
        MeterReading.objects.filter(metering_point__zev=self.source).update(resolution=ReadingResolution.HALF_HOUR)
        result = self._import()
        readings = MeterReading.objects.filter(metering_point__zev_id=result["zev_id"]).order_by("energy_kwh")
        self.assertEqual(list(readings.values_list("energy_kwh", flat=True)), [Decimal("1.25"), Decimal("2.5"), Decimal("4")])
        self.assertEqual({r.resolution for r in readings}, {ReadingResolution.HALF_HOUR})

    def test_tariff_periods_round_trip_with_their_time_bands(self):
        result = self._import()
        period = TariffPeriod.objects.get(tariff__zev_id=result["zev_id"])
        self.assertEqual(period.price_chf_per_kwh, Decimal("0.18500"))
        self.assertEqual(period.time_from, time(7, 0))
        self.assertEqual(period.weekdays, "0,1,2,3,4")

    def test_invoice_items_travel_but_pdfs_do_not(self):
        result = self._import()
        invoice = Invoice.objects.get(zev_id=result["zev_id"])
        self.assertEqual(invoice.invoice_number, "TRF-00002")
        self.assertEqual(invoice.total_chf, Decimal("45.36"))
        self.assertEqual(invoice.items.count(), 1)
        self.assertIs(invoice.items.get().is_local_sale, False)
        self.assertFalse(invoice.pdf_file)

    def test_the_local_sale_figures_behind_the_producer_uplift_round_trip(self):
        result = self._import()
        invoice = Invoice.objects.get(zev_id=result["zev_id"])
        self.assertEqual(invoice.total_local_sold_kwh, Decimal("200.0000"))
        self.assertEqual(invoice.local_sale_chf, Decimal("40.00"))
        self.assertEqual(invoice.local_sale_feed_in_chf, Decimal("16.00"))

    def test_payments_and_approval_round_trip(self):
        result = self._import()
        invoice = Invoice.objects.get(zev_id=result["zev_id"])
        self.assertEqual(invoice.approved_at, datetime(2026, 2, 2, 8, 0, tzinfo=timezone.utc))
        self.assertEqual((invoice.invoice_date, invoice.due_date), (date(2026, 2, 1), date(2026, 3, 3)))
        payment = invoice.payments.get(source=Payment.Source.MANUAL)
        self.assertEqual(
            (payment.amount_chf, payment.paid_on, payment.note), (Decimal("20.00"), date(2026, 2, 20), "Teilzahlung"),
        )

    def test_bank_transactions_round_trip_with_the_payments_booked_from_them(self):
        """Without the row, a bank file imported again on the new instance would book the money twice."""
        result = self._import()
        row = BankTransaction.objects.get(zev_id=result["zev_id"])
        self.assertEqual(
            (row.dedupe_key, row.amount, row.status, row.reason, row.debtor_name),
            ("a" * 64, Decimal("7.00"), "open", "overpaid", "Alice Muster"),
        )
        self.assertEqual(ItemisedBankEntry.objects.get(zev_id=result["zev_id"]).entry_key, "b" * 64)
        self.assertEqual(row.remaining(), Decimal("2.00"))
        self.assertEqual(row.payments.get().source, Payment.Source.BANK_FILE)
        self.assertEqual(result["counts"]["bank_transactions"], 1)

    def test_bank_entries_and_foreign_exclusions_survive_transfer(self):
        self.source.bank_payment_references.create(dedupe_key="d" * 64)
        zev = Zev.objects.get(pk=self._import()["zev_id"])
        self.assertEqual(zev.itemised_bank_entries.get().detail_key, "a" * 64)
        self.assertEqual(zev.bank_payment_references.get().dedupe_key, "d" * 64)

    def test_a_spent_total_blocks_its_detail_even_when_the_communities_move_separately(self):
        self.source.bank_transactions.get().payments.all().delete()
        other = build_populated_zev(self.owner, name="Other", meter_prefix="OTHER")
        other.bank_transactions.update(dedupe_key="b" * 64)
        peer_raw = export_to_bytes(other)
        raw = export_and_clear(self.source)
        export_and_clear(other)
        detail = BankTransaction.objects.get(zev_id=self._import(raw)["zev_id"])
        self.assertEqual(detail.remaining(), 0)
        total = BankTransaction.objects.get(zev_id=self._import(peer_raw)["zev_id"])
        self.assertEqual(total.remaining(), Decimal("2.00"))
        self.assertEqual(detail.remaining(), 0)
        total.payments.all().delete()
        self.assertEqual(detail.remaining(), Decimal("7.00"))
        self.assertEqual(total.remaining(), 0)

    def test_shared_spending_is_written_in_cents_even_on_sqlite(self):
        self.source.bank_transactions.get().payments.update(amount_chf=Decimal("5.10"))
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            row, = json.loads(archive.read("bank_transactions.json"))["transactions"]
        self.assertEqual((row["transferred_total_chf"], row["transferred_local_chf"]), ("5.10", "5.10"))
        imported = BankTransaction.objects.get(zev_id=self._import(raw)["zev_id"])
        self.assertEqual(imported.remaining(), Decimal("1.90"))

    def test_copying_invoices_alongside_the_live_bank_bookings_is_refused(self):
        raw = export_to_bytes(self.source, sections=["participants", "invoices"])
        with self.assertRaises(ImportFailed) as caught:
            self._import(raw)
        self.assertIn("Conflicting spending", str(caught.exception.errors))
        self.assertEqual(BankTransaction.objects.get().zev, self.source)

    def test_an_old_archive_cannot_spend_a_credit_now_used_in_another_community(self):
        raw = export_and_clear(self.source)
        other = build_populated_zev(self.owner, name="Other", meter_prefix="OTHER")
        with self.assertRaises(ImportFailed) as caught:
            self._import(raw)
        self.assertIn("Conflicting spending", str(caught.exception.errors))
        self.assertEqual(BankTransaction.objects.get().zev, other)

    def test_an_archive_cannot_reintroduce_a_spent_batch_detail_or_reversed_credit(self):
        raw = export_and_clear(self.source)
        other = build_populated_zev(self.owner, name="Other", meter_prefix="OTHER")
        other.bank_transactions.update(dedupe_key="b" * 64)
        with self.assertRaises(ImportFailed):
            self._import(raw)
        other.bank_transactions.get().payments.all().delete()
        other.bank_transactions.update(dedupe_key="a" * 64, status=BankTransaction.Status.REVERSED)
        with self.assertRaises(ImportFailed):
            self._import(raw)

    def test_a_transfer_keeps_the_original_payer_retention_date(self):
        imported_at = datetime(2024, 1, 8, 12, tzinfo=timezone.utc)
        self.source.bank_transactions.update(created_at=imported_at)
        result = self._import()
        self.assertEqual(BankTransaction.objects.get(zev_id=result["zev_id"]).created_at, imported_at)

    def test_a_transfer_keeps_spending_outside_the_transferred_community_reserved(self):
        other = build_populated_zev(self.owner, name="Other", meter_prefix="OTHER")
        other.bank_transactions.get().payments.update(amount_chf=Decimal("1.25"))
        # Both snapshots come from the same account before either community moves.
        other_raw = export_to_bytes(other)
        raw = export_and_clear(self.source)
        export_and_clear(other)
        result = self._import(raw)
        row = BankTransaction.objects.get(zev_id=result["zev_id"])
        self.assertEqual(row.remaining(), Decimal("0.75"))
        self.assertEqual(row.payments.count(), 1)
        second = self._import(other_raw)
        peer = BankTransaction.objects.get(zev_id=second["zev_id"])
        self.assertEqual((peer.remaining(), row.remaining()), (Decimal("0.75"), Decimal("0.75")))
        # The live payment now replaces the reservation. Correcting it releases its amount.
        peer.payments.all().delete()
        self.assertEqual(row.remaining(), Decimal("2.00"))

    def test_a_reversal_in_another_community_still_blocks_the_credit_after_a_move(self):
        other = create_managed_zev(name="Other", owner=self.owner)
        BankTransaction.objects.create(
            zev=other, dedupe_key="a" * 64, amount="7.00", currency="CHF", booked_on=date(2026, 3, 2),
            status=BankTransaction.Status.REVERSED,
        )
        raw = export_and_clear(self.source)
        other.delete()
        result = self._import(raw)
        self.assertEqual(BankTransaction.objects.get(zev_id=result["zev_id"]).remaining(), 0)

    def test_bank_transaction_ids_are_required_and_unique(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            data = json.loads(archive.read("bank_transactions.json"))
        row, = data["transactions"]
        for records in ([{**row, "id": None}], [row, {**row, "dedupe_key": "c" * 64}]):
            with self.subTest(records=len(records)), self.assertRaises(ImportFailed) as failure:
                self._import(rewrite_archive(raw, replace={"bank_transactions.json": {**data, "transactions": records}}))
            self.assertIn("Missing or duplicate bank transaction id", str(failure.exception.errors))
            self.assertFalse(BankTransaction.objects.exists())

    def test_unknown_or_missing_payment_links_reject_the_whole_transfer(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        bank = next(row for row in invoices[0]["payments"] if row["source"] == "bank_file")
        for source_id in ("unknown", None):
            bank["bank_transaction_id"] = source_id
            with self.subTest(source_id=source_id), self.assertRaises(ImportFailed) as failure:
                self._import(rewrite_archive(raw, replace={"invoices.json": invoices}))
            self.assertIn("bank_transaction_id", str(failure.exception.errors))
            self.assertFalse(BankTransaction.objects.exists())

    def test_bank_allocations_must_be_positive_even_when_the_net_total_matches(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        payments = invoices[0]["payments"]
        bank = next(row for row in payments if row["source"] == "bank_file")
        bank["amount_chf"] = "6.00"
        payments.append({**bank, "amount_chf": "-1.00"})
        with self.assertRaises(ImportFailed) as failure:
            self._import(rewrite_archive(raw, replace={"invoices.json": invoices}))
        self.assertIn("positive allocation", str(failure.exception.errors))
        self.assertFalse(BankTransaction.objects.exists())

    def test_only_a_chf_credit_can_fund_a_transferred_payment(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            data = json.loads(archive.read("bank_transactions.json"))
        row, = data["transactions"]
        for change in ({"currency": "EUR"}, {"is_entry_total": True}, {"is_reversal": True}):
            replacement = {**data, "transactions": [{**row, **change}]}
            with self.subTest(change=change), self.assertRaises(ImportFailed):
                self._import(rewrite_archive(raw, replace={"bank_transactions.json": replacement}))
            self.assertFalse(BankTransaction.objects.exists())

    def test_a_missing_booking_cannot_free_a_shared_balance(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        invoices[0]["payments"] = []
        with self.assertRaises(ImportFailed) as failure:
            self._import(rewrite_archive(raw, replace={"invoices.json": invoices}))
        self.assertIn("Bank payment amounts do not match", str(failure.exception.errors))
        self.assertFalse(BankTransaction.objects.exists())

    def test_an_older_archive_cannot_claim_a_bank_payment(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        payment = next(row for row in invoices[0]["payments"] if row.get("bank_transaction_id"))
        for source, link in [("bank_file", None), ("manual", "unexpected")]:
            payment.update(source=source, bank_transaction_id=link)
            with self.assertRaises(ImportFailed) as failure:
                self._import(as_format_version(raw, 18, replace={"invoices.json": invoices}))
            self.assertIn("bank_transaction_id", str(failure.exception.errors))
            self.assertFalse(Payment.objects.exists())

    def test_an_archive_from_before_bank_files_imports_without_them(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        for entry in invoices:
            for payment in entry["payments"]:
                payment.pop("bank_transaction_id")
                payment["source"] = Payment.Source.MANUAL
        result = self._import(as_format_version(raw, 18, replace={"invoices.json": invoices}))
        self.assertEqual(Payment.objects.filter(invoice__zev_id=result["zev_id"]).count(), 2)
        self.assertFalse(BankTransaction.objects.filter(zev_id=result["zev_id"]).exists())

    def test_an_archive_without_invoice_dates_counts_back_from_the_due_date(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        for entry in invoices:
            entry.pop("invoice_date")
        result = self._import(rewrite_archive(raw, replace={"invoices.json": invoices}))
        self.assertEqual(Invoice.objects.get(zev_id=result["zev_id"]).invoice_date, date(2026, 2, 1))

    def test_credits_round_trip_and_push_the_counter(self):
        result = self._import()
        invoice = Invoice.objects.get(zev_id=result["zev_id"])
        credit = invoice.credits.get()
        self.assertEqual(
            (credit.credit_number, credit.kind, credit.amount_chf, credit.vat_chf, credit.reason),
            ("CN-00001", "adjustment", Decimal("5.40"), Decimal("0.40"), "Overcharged"),
        )
        self.assertEqual(credit.participant_id, invoice.participant_id)
        self.assertEqual(credit.zev.credit_note_counter, 2)

    def test_credit_applications_and_refunds_round_trip(self):
        credit = Credit.objects.get(zev=self.source)
        Credit.objects.filter(pk=credit.pk).update(
            refunded_chf=Decimal("1.00"), refunded_on=date(2026, 3, 1), refund_note="Bank transfer",
        )
        later = Invoice.objects.create(
            zev=self.source, participant=credit.participant, invoice_number="TRF-00003",
            period_start=date(2026, 2, 1), period_end=date(2026, 2, 28), status=InvoiceStatus.DRAFT,
            total_chf=Decimal("10.00"), credit_applied_chf=Decimal("2.00"),
        )
        CreditApplication.objects.create(credit=credit, invoice=later, amount_chf=Decimal("2.00"))
        released = Invoice.objects.create(
            zev=self.source, participant=credit.participant, invoice_number="TRF-00004",
            period_start=date(2026, 3, 1), period_end=date(2026, 3, 31), status=InvoiceStatus.CANCELLED,
            approved_at=datetime(2026, 4, 1, 8, 0, tzinfo=timezone.utc),
            total_chf=Decimal("1.00"), credit_applied_chf=Decimal("1.00"),
        )
        CreditApplication.objects.create(
            credit=credit, invoice=released, amount_chf=Decimal("1.00"),
            released_at=datetime(2026, 4, 2, 8, 0, tzinfo=timezone.utc),
        )

        result = self._import()

        imported = Credit.objects.get(zev_id=result["zev_id"])
        self.assertEqual(
            (imported.refunded_chf, imported.refunded_on, imported.refund_note),
            (Decimal("1.00"), date(2026, 3, 1), "Bank transfer"),
        )
        self.assertEqual(result["counts"]["credit_applications"], 2)
        applied = imported.applications.get(released_at__isnull=True)
        self.assertEqual((applied.invoice.invoice_number, applied.amount_chf), ("TRF-00003", Decimal("2.00")))
        self.assertEqual(applied.invoice.credit_applied_chf, Decimal("2.00"))
        self.assertEqual(imported.applications.exclude(released_at__isnull=True).get().invoice.invoice_number, "TRF-00004")
        self.assertEqual(imported.remaining(), Decimal("5.40") - Decimal("2.00") - Decimal("1.00"))

    def test_an_archive_from_before_payments_settles_its_paid_invoices(self):
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        for entry in invoices:
            entry.pop("payments")
            entry.pop("approved_at")
            entry["status"] = InvoiceStatus.PAID
        result = self._import(as_format_version(raw, 17, replace={"invoices.json": invoices}))
        invoice = Invoice.objects.get(zev_id=result["zev_id"])
        self.assertIsNotNone(invoice.approved_at)
        payment = invoice.payments.get()
        self.assertEqual(payment.amount_chf, invoice.total_chf)
        self.assertEqual(payment.source, Payment.Source.BACKFILL)

    def test_the_counter_is_pushed_past_the_imported_numbering(self):
        """Otherwise the first billing run mints a number the ZEV already has."""
        result = self._import()
        imported = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(imported.next_invoice_number(), "TRF-00003")

    def test_readings_are_recorded_as_an_import_log(self):
        result = self._import()
        log = ImportLog.objects.get(zev_id=result["zev_id"])
        self.assertEqual(log.rows_imported, 3)

    def test_importing_the_same_archive_twice_collides_on_the_meter_ids(self):
        """Import is not idempotent, and instance-wide meter ids make that visible."""
        raw = export_and_clear(self.source)
        first = self._import(raw)
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        self.assertIn("RT-CONS-1", json.dumps(ctx.exception.errors))
        self.assertEqual(Zev.objects.filter(pk=first["zev_id"]).count(), 1)

    def test_a_structure_only_archive_can_be_imported_twice(self):
        """Nothing in it is unique instance-wide, so two copies is the outcome."""
        raw = export_and_clear(self.source, ["zev", "tariffs"])
        first = self._import(raw)
        second = self._import(raw)
        self.assertNotEqual(first["zev_id"], second["zev_id"])
        self.assertEqual(Zev.objects.filter(name=self.source.name).count(), 2)

    def test_a_subset_can_be_imported_from_a_full_archive(self):
        result = self._import(sections=["zev", "tariffs"])
        imported = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(imported.tariffs.count(), 1)
        self.assertEqual(imported.participants.count(), 0)
        self.assertEqual(imported.metering_points.count(), 0)

    def test_a_name_override_renames_the_imported_zev(self):
        result = self._import(name_override="Copy of RT")
        self.assertEqual(Zev.objects.get(pk=result["zev_id"]).name, "Copy of RT")

    def test_a_structure_only_archive_still_names_the_zev(self):
        """The name falls back to the manifest when the settings section is absent."""
        name = self.source.name
        result = self._import(export_and_clear(self.source, ["tariffs"]))
        self.assertEqual(Zev.objects.get(pk=result["zev_id"]).name, name)


class RejectedArchiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("rej_owner", UserRole.USER)
        cls.importer = make_user("rej_importer", UserRole.ADMIN)
        cls.source = build_populated_zev(cls.owner, meter_prefix="REJ")

    def _import(self, raw, **kwargs):
        return import_archive(io.BytesIO(raw), owner=self.importer, **kwargs)

    def _archive(self, sections=None, **rewrite):
        """An archive of the source ZEV, with the source then removed."""
        raw = export_and_clear(self.source, sections)
        return rewrite_archive(raw, **rewrite) if rewrite else raw

    def test_a_file_that_is_not_a_zip_is_refused(self):
        with self.assertRaises(ArchiveError):
            self._import(b"this is not a zip file")

    def test_a_zip_without_a_manifest_is_refused(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("zev.json", b"{}")
        with self.assertRaises(ArchiveError) as ctx:
            self._import(buffer.getvalue())
        self.assertIn("not an openZEV export", str(ctx.exception))

    def test_an_unknown_format_version_fails_loudly(self):
        """Better than importing something half-understood."""
        raw = self._archive(replace={MANIFEST_NAME: {"format_version": 99, "sections": ["zev"]}})
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("99", str(ctx.exception))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_a_manifest_promising_a_missing_file_is_refused(self):
        raw = self._archive(["tariffs"], drop=("tariffs.json",))
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("tariffs.json", str(ctx.exception))

    def test_a_section_absent_from_the_archive_cannot_be_selected(self):
        with self.assertRaises(ValueError) as ctx:
            self._import(self._archive(["tariffs"]), sections=["tariffs", "participants"])
        self.assertIn("participants", str(ctx.exception))

    def test_a_colliding_meter_id_is_reported_by_name(self):
        raw = export_and_clear(self.source)
        MeteringPoint.objects.create(
            zev=create_managed_zev(name="Other", owner=self.owner),
            meter_id="REJ-CONS-1",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        errors = ctx.exception.errors
        self.assertEqual([entry["label"] for entry in errors], ["REJ-CONS-1"])
        self.assertIn("unique instance-wide", errors[0]["errors"]["meter_id"][0])

    def test_nothing_is_created_when_any_entry_fails(self):
        """The whole import is one transaction: no half-populated ZEV survives."""
        raw = self._archive(
            replace={
                "participants.json": [
                    {"first_name": "Broken", "last_name": "Entry", "valid_from": "not-a-date"}
                ]
            }
        )
        before = set(Zev.objects.values_list("pk", flat=True))
        with self.assertRaises(ImportFailed):
            self._import(raw)
        self.assertEqual(set(Zev.objects.values_list("pk", flat=True)), before)
        # The metering-point section runs after participants, so these rows had
        # already been written when the rollback took them away again.
        self.assertFalse(MeteringPoint.objects.filter(meter_id="REJ-CONS-1").exists())
        self.assertFalse(MeterReading.objects.exists())

    def test_structure_import_rejects_flat_timed_overlap(self):
        tariff = self.source.tariffs.get()
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.FLAT, months="1",
            price_chf_per_kwh=Decimal("0.10"),
        )
        # Imported first, so the rollback has a successful tariff to undo.
        Tariff.objects.create(
            zev=self.source, name="Earlier tariff", energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        raw = self._archive(["zev", "tariffs"])
        with self.assertRaises(ImportFailed) as caught:
            self._import(raw)

        error, = caught.exception.errors
        self.assertEqual(error["section"], "tariffs")
        self.assertEqual(error["position"], 2)
        self.assertEqual(error["label"], tariff.name)
        self.assertIn("months 1:", error["errors"]["period_type"][0])
        self.assertFalse(Zev.objects.filter(name=self.source.name).exists())
        self.assertFalse(Tariff.objects.exists())
        self.assertFalse(TariffPeriod.objects.exists())

    def test_every_bad_entry_is_reported_in_one_response(self):
        # A format-4 archive: participants carry their names flat.
        raw = as_format_version(
            self._archive(["zev", "participants"]),
            4,
            replace={
                "participants.json": [
                    {"first_name": "A", "last_name": "One", "valid_from": "nope"},
                    {"first_name": "B", "last_name": "Two", "valid_from": "also-nope"},
                    {"first_name": "C", "last_name": "Three", "valid_from": "still-nope"},
                ]
            },
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        self.assertEqual(ctx.exception.total_errors, 3)
        self.assertEqual(
            [entry["label"] for entry in ctx.exception.errors], ["A One", "B Two", "C Three"]
        )

    def test_an_assignment_pointing_at_nothing_is_reported_rather_than_dropped(self):
        raw = self._archive(replace={"participants.json": []})
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        orphaned = [
            entry for entry in ctx.exception.errors if "participant_id" in entry["errors"]
        ]
        # Both assignments and the invoice: every reference is reported, so one
        # response says what the archive is actually missing.
        self.assertEqual(
            sorted(entry["section"] for entry in orphaned),
            ["invoices", "metering_points", "metering_points"],
        )

    def test_a_bad_reading_row_names_its_line(self):
        raw = self._archive(
            replace={
                reading_member("REJ-CONS-1"): (
                    READING_CSV_HEADER +
                    b"REJ-CONS-1,2026-01-01T00:00:00+00:00,notanumber,in,hourly,csv\n"
                )
            }
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entry = next(e for e in ctx.exception.errors if e["section"] == "readings")
        self.assertEqual(entry["position"], 2)
        self.assertIn("energy_kwh", entry["errors"])

    def test_a_duplicated_reading_is_named_rather_than_crashing_the_batch(self):
        row = b"REJ-CONS-1,2026-01-01T00:00:00+00:00,1.0,in,hourly,csv\n"
        raw = self._archive(
            replace={
                reading_member("REJ-CONS-1"): (
                    READING_CSV_HEADER + row + row
                )
            }
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entry = next(e for e in ctx.exception.errors if e["section"] == "readings")
        self.assertIn("Duplicate", json.dumps(entry["errors"]))

    def test_a_readings_file_missing_a_column_is_reported_once_not_per_row(self):
        raw = self._archive(
            replace={reading_member("REJ-CONS-1"): b"meter_id,timestamp\nREJ-CONS-1,2026-01-01T00:00:00+00:00\n"}
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entries = [e for e in ctx.exception.errors if e["section"] == "readings"]
        self.assertEqual(len(entries), 1)
        self.assertIn("energy_kwh", json.dumps(entries[0]["errors"]))

    def _stored_copy(self, raw):
        """Recompress ``raw`` with no compression, so a corrupted payload is
        caught by the CRC check on read instead of being absorbed by zlib."""
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(
            out, "w", zipfile.ZIP_STORED
        ) as target:
            for name in source.namelist():
                target.writestr(name, source.read(name))
        return out.getvalue()

    def _corrupt_member_payload(self, raw, member):
        """Flip a byte inside ``member``'s payload, leaving the ZIP structure intact."""
        data = bytearray(raw)
        pos = 0
        while True:
            pos = data.find(b"PK\x03\x04", pos)
            if pos == -1:
                raise AssertionError(f"{member} not found in archive")
            name_len, extra_len = struct.unpack_from("<HH", data, pos + 26)
            name = data[pos + 30 : pos + 30 + name_len].decode("utf-8")
            if name == member:
                payload_start = pos + 30 + name_len + extra_len
                data[payload_start + 5] ^= 0xFF
                return bytes(data)
            pos += 4 + name_len + extra_len

    def test_a_corrupt_manifest_is_refused_cleanly(self):
        raw = self._corrupt_member_payload(self._stored_copy(self._archive()), MANIFEST_NAME)
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("corrupt", str(ctx.exception))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_a_corrupt_readings_member_is_reported_not_a_crash(self):
        raw = self._corrupt_member_payload(
            self._stored_copy(self._archive()), reading_member("REJ-CONS-1")
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entries = [e for e in ctx.exception.errors if e["section"] == "readings"]
        self.assertEqual(len(entries), 1)
        self.assertIn("Unreadable readings file", json.dumps(entries[0]["errors"]))

    def test_a_readings_member_with_binary_garbage_is_reported_once(self):
        """Not valid UTF-8: decoding fails mid-file, and that must be one
        collected error, not an unhandled exception taking the import down."""
        raw = self._archive(
            replace={
                reading_member("REJ-CONS-1"): (
                    READING_CSV_HEADER +
                    b"REJ-CONS-1,2026-01-01T00:00:00+00:00,1.0,in,hourly,csv\n"
                    b"\xff\xfe\x00\x80garbage\n"
                )
            }
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entries = [e for e in ctx.exception.errors if e["section"] == "readings"]
        self.assertEqual(len(entries), 1)
        self.assertIn("Unreadable readings file", json.dumps(entries[0]["errors"]))

    def test_an_energy_value_beyond_the_column_width_is_rejected_by_row(self):
        """99999999.99995 rounds to 100000000.0000, which overflows the
        DecimalField — the database would reject it as a DataError and take the
        whole import down; the row check must catch it first."""
        raw = self._archive(
            replace={
                reading_member("REJ-CONS-1"): (
                    READING_CSV_HEADER +
                    b"REJ-CONS-1,2026-01-01T00:00:00+00:00,99999999.99995,in,hourly,csv\n"
                )
            }
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entries = [e for e in ctx.exception.errors if e["section"] == "readings"]
        self.assertEqual(len(entries), 1)
        self.assertIn("exceeds", json.dumps(entries[0]["errors"]))

    def test_a_duplicate_across_two_members_is_rejected(self):
        """The dedup set spans every readings member: two members naming the
        same meter must not slip past it and die on the unique constraint."""
        rows = (
            READING_CSV_HEADER +
            b"REJ-CONS-1,2026-01-01T00:00:00+00:00,1.2500,in,hourly,csv\n"
            b"REJ-CONS-1,2026-01-01T01:00:00+00:00,2.5000,in,hourly,csv\n"
        )
        raw = self._archive(replace={"readings/sneaky-extra.csv": rows})
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        duplicates = [
            e for e in ctx.exception.errors if "Duplicate reading" in json.dumps(e["errors"])
        ]
        self.assertEqual(len(duplicates), 2)
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_an_archive_with_readings_missing_from_the_zip_is_rejected(self):
        """The manifest declares 3 readings; the ZIP has none. Importing must
        not quietly succeed with zero readings — the archive is corrupt or was
        modified, and a backup feature has to say so."""
        raw = export_and_clear(self.source)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            to_drop = tuple(name for name in archive.namelist() if name.startswith("readings/"))
        self.assertTrue(to_drop)
        raw = rewrite_archive(raw, drop=to_drop)
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        entries = [e for e in ctx.exception.errors if e.get("label") == "manifest"]
        self.assertEqual(len(entries), 1)
        self.assertIn("declares 3 readings", json.dumps(entries[0]["errors"]))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_the_error_list_is_capped_but_the_total_is_not(self):
        raw = self._archive(
            ["zev", "participants"],
            replace={
                "participants.json": [
                    {"first_name": f"P{index}", "last_name": "Bad", "valid_from": "nope"}
                    for index in range(120)
                ]
            },
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        self.assertEqual(ctx.exception.total_errors, 120)
        self.assertEqual(len(ctx.exception.errors), 50)
        self.assertIn("showing the first 50", ctx.exception.summary)

    def test_a_non_object_assignment_is_refused_not_a_crash(self):
        """A ``null`` or string entry inside ``assignments`` must surface as a
        readable ``ArchiveError`` (400 at the endpoint), not an unhandled
        ``AttributeError`` (500) from ``raw.get(...)`` on a non-dict value."""
        raw = self._archive(
            replace={
                "metering_points.json": [
                    {
                        "id": "mp-1",
                        "meter_id": "REJ-CONS-1",
                        "meter_type": "consumption",
                        "assignments": [None, "not-an-object"],
                    }
                ]
            }
        )
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("Assignment", str(ctx.exception))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_duplicate_invoice_numbers_are_reported_not_a_crash(self):
        """The per-ZEV ``(zev, invoice_number)`` constraint sits outside what
        ``full_clean(exclude=[\"zev\", ...])`` sees, so a duplicate number hits
        ``save()`` as an ``IntegrityError`` - it must be a collected per-entry
        failure, not an unhandled 500."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
        invoice = {
            "participant_id": participants[0]["id"],
            "invoice_number": "REJ-00001",
            "reference_type": "NON",
            "payment_reference": "",
            "payment_iban": "",
            "reading_impacts": [],
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "status": "sent",
            "subtotal_chf": "42.00",
            "total_chf": "45.36",
            "vat_rate": "0.0800",
            "vat_chf": "3.36",
        }
        raw = rewrite_archive(raw, replace={"invoices.json": [dict(invoice), dict(invoice)]})
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        self.assertEqual(len(ctx.exception.errors), 1)
        self.assertEqual(ctx.exception.errors[0]["label"], "REJ-00001")
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_a_manifest_missing_counts_is_refused(self):
        """An archive without ``counts`` defeats the manifest verification step;
        ``read_manifest`` must require it up front."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        manifest.pop("counts")
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("counts", str(ctx.exception))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_a_manifest_with_a_non_integer_count_is_refused(self):
        """``counts`` values must be non-negative integers; a malformed value is
        a structural failure, not an ``AttributeError`` from ``.items()``."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        manifest["counts"]["participants"] = "two"
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("participants", str(ctx.exception))

    def test_a_manifest_missing_a_count_for_a_declared_section_is_refused(self):
        """The importer cannot verify an archive whose manifest omits the count
        for a declared section — the check would silently pass and a tampered
        archive could slip through. The guard must reject it outright."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        del manifest["counts"]["participants"]
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("participants", str(ctx.exception))

    def test_a_manifest_with_a_non_object_source_zev_is_refused(self):
        """A truthy non-object ``source_zev`` (e.g. ``[1]``) used to reach
        ``.get(\"name\")`` and crash with an unhandled ``AttributeError``."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        manifest["source_zev"] = [1]
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaises(ArchiveError) as ctx:
            self._import(raw)
        self.assertIn("source_zev", str(ctx.exception))

    def test_reversed_participant_dates_reject_the_archive(self):
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
        participants[0].update(valid_from="2026-06-10", valid_to="2026-06-01")
        raw = rewrite_archive(raw, replace={"participants.json": participants})

        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        self.assertTrue(any(
            entry["section"] == "participants" and "valid_to" in entry["errors"]
            for entry in ctx.exception.errors
        ))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_duplicate_participant_source_ids_are_rejected(self):
        """Two participants sharing an archive id would silently rewire every
        assignment and invoice to the last one; the duplicate must be reported
        instead of silently remapping."""
        raw = self._archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
        raw = rewrite_archive(
            raw,
            replace={"participants.json": [participants[0], dict(participants[0])]},
        )
        with self.assertRaises(ImportFailed) as ctx:
            self._import(raw)
        duplicates = [
            e for e in ctx.exception.errors if "Duplicate participant" in json.dumps(e["errors"])
        ]
        self.assertEqual(len(duplicates), 1)
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())


class PercentageBandArchiveTests(TestCase):
    """SPEC-2026-percentage-tariff-bands §5.6: format version 4 carries a
    percentage band's percentage on ``TariffPeriod``; older archives carried
    it on the tariff itself."""

    def setUp(self):
        self.owner = make_user("pct_archive_owner", UserRole.USER)

    def _zev_with_percentage_bands(self):
        zev = create_managed_zev(name="Percentage Archive ZEV", owner=self.owner)
        tariff = Tariff.objects.create(
            zev=zev, name="Local Surcharge", category=TariffCategory.LEVIES,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.HIGH, percentage=Decimal("90.00"),
            time_from=time(10, 0), time_to=time(16, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.LOW, percentage=Decimal("60.00"),
            time_from=time(16, 0), time_to=time(10, 0),
        )
        return zev

    def test_v4_round_trips_band_percentages(self):
        zev = self._zev_with_percentage_bands()
        raw = export_and_clear(zev, ["zev", "tariffs"])

        result = import_archive(io.BytesIO(raw), owner=self.owner)

        imported = Zev.objects.get(pk=result["zev_id"])
        tariff = imported.tariffs.get(name="Local Surcharge")
        periods = list(tariff.periods.all())
        self.assertEqual(sorted(p.percentage for p in periods), [Decimal("60.00"), Decimal("90.00")])
        self.assertTrue(all(p.price_chf_per_kwh is None for p in periods))

    def test_a_v3_archive_with_a_top_level_percentage_imports_as_a_flat_band(self):
        zev = self._zev_with_percentage_bands()
        raw = export_and_clear(zev, ["zev", "tariffs"])

        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
            tariffs = json.loads(archive.read("tariffs.json"))
        manifest["format_version"] = 3
        entry = next(t for t in tariffs if t["name"] == "Local Surcharge")
        # A v3 archive carried the percentage on the tariff, and any archived
        # periods were never billed under this mode.
        entry["percentage"] = "42.00"
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest, "tariffs.json": tariffs})

        result = import_archive(io.BytesIO(raw), owner=self.owner)

        imported = Zev.objects.get(pk=result["zev_id"])
        tariff = imported.tariffs.get(name="Local Surcharge")
        periods = list(tariff.periods.all())
        self.assertEqual(len(periods), 1)
        self.assertEqual(periods[0].period_type, PeriodType.FLAT)
        self.assertEqual(periods[0].percentage, Decimal("42.00"))
        self.assertIsNone(periods[0].price_chf_per_kwh)
        self.assertTrue(
            any("carried price bands from before percentage bands" in w for w in result["warnings"])
        )

    def test_a_v3_archive_without_a_percentage_imports_no_band(self):
        zev = create_managed_zev(name="Percentage Archive ZEV 2", owner=self.owner)
        Tariff.objects.create(
            zev=zev, name="Empty Surcharge", category=TariffCategory.LEVIES,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        raw = export_and_clear(zev, ["zev", "tariffs"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        manifest["format_version"] = 3
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})

        result = import_archive(io.BytesIO(raw), owner=self.owner)

        imported = Zev.objects.get(pk=result["zev_id"])
        tariff = imported.tariffs.get(name="Empty Surcharge")
        self.assertEqual(tariff.periods.count(), 0)


class DynamicTariffTransferTests(TestCase):
    """A dynamic tariff's price source has to survive the move.

    Its link is a foreign key to a globally shared row, so the surrogate id
    cannot travel — and dropping the link silently would import a tariff that
    looks configured and prices nothing at all.
    """

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("dyn_owner", UserRole.USER)
        cls.importer = make_user("dyn_importer", UserRole.ADMIN)

    def test_fixed_share_settings_survive_transfer(self):
        zev = create_managed_zev(name="Fixed share", owner=self.owner)
        Tariff.objects.create(
            zev=zev, name="Solar", billing_mode=BillingMode.FIXED_SHARE,
            energy_type=EnergyType.LOCAL, valid_from=date(2026, 1, 1),
            producer_share_percent=Decimal("12.34"), include_feed_in_add_ons=True, local_zero_floor=True,
            grid_price_cap_percent=Decimal("80"),
        )
        raw = export_and_clear(zev)
        for version, archive in ((18, as_format_version(raw, 18)), (19, as_format_version(raw, 19)), (20, raw)):
            with self.subTest(version=version):
                result = import_archive(io.BytesIO(archive), owner=self.importer)
                restored = Tariff.objects.get(zev_id=result["zev_id"])
                self.assertEqual(restored.producer_share_percent, Decimal("12.34"))
                self.assertTrue(restored.include_feed_in_add_ons)
                self.assertTrue(restored.local_zero_floor)
                self.assertEqual(restored.grid_price_cap_percent, Decimal("80"))

    def _zev_with_dynamic_tariff(self):
        from tariffs.dynamic.models import DynamicTariffSource

        zev = build_populated_zev(self.owner, meter_prefix="DYN")
        source = DynamicTariffSource.objects.create(
            label="Groupe E vario — grid", url="https://api.tariffs.groupe-e.ch/v2/tariffs",
            api_version="v1_0_5", tariff_type="grid", tariff_name="vario",
        )
        Tariff.objects.create(
            zev=zev, name="Grid usage (dynamic)", category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1), dynamic_source=source,
        )
        return zev, source

    def test_the_source_is_matched_by_its_natural_key_not_its_id(self):
        zev, source = self._zev_with_dynamic_tariff()
        raw = export_and_clear(zev)

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        imported = Zev.objects.get(pk=result["zev_id"])
        dynamic = imported.tariffs.get(name="Grid usage (dynamic)")
        # The very same shared row, because this instance already had it.
        self.assertEqual(dynamic.dynamic_source_id, source.pk)

    def _hkn_tariff(self, zev, valid_from=date(2026, 1, 1)):
        """A fixed HKN supplement credited beside the base feed-in remuneration."""
        return Tariff.objects.create(
            zev=zev, name="HKN", category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.FEED_IN, valid_from=valid_from, feed_in_role=FeedInRole.ADD_ON,
        )

    def _premium_archive(self):
        """An exported premium tariff and its HKN add-on, with an invoice that retains both sources."""
        from tariffs.dynamic.evidence import record_invoice_evidence

        zev = build_populated_zev(self.owner, meter_prefix="PREMIUM")
        market = DynamicTariffSource(
            label="Synthetic BFE day-ahead prices", url="https://example.invalid/market-prices",
            api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=True,
        )
        # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
        DynamicTariffSource.objects.bulk_create([market])
        reference = DynamicTariffSource.objects.create(
            label="Quarterly PV reference", url=QUARTERLY_URL, tariff_name="pv",
            api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN, enabled=False,
        )
        invoice = zev.invoices.first()
        tariff = Tariff.objects.create(
            zev=zev, name="Statutory feed-in", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.FEED_IN,
            valid_from=invoice.period_start, dynamic_source=market, rmp_source=reference,
            feed_in_settlement_confirmed=True,
            feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM,
            minimum_price_chf_per_kwh=Decimal("0.06000"),
        )
        self._hkn_tariff(zev, valid_from=invoice.period_start)
        record_invoice_evidence(invoice, [tariff])
        return export_and_clear(zev), tariff, market, reference, invoice

    def test_premium_tariff_and_invoice_evidence_round_trip_both_sources(self):
        raw, tariff, market, reference, invoice = self._premium_archive()

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        imported = Zev.objects.get(pk=result["zev_id"])
        restored = imported.tariffs.get(name=tariff.name)
        self.assertTrue(restored.feed_in_settlement_confirmed)
        self.assertEqual(restored.feed_in_pricing_mode, FeedInPricingMode.STATUTORY_PREMIUM)
        self.assertEqual(restored.minimum_price_chf_per_kwh, Decimal("0.06000"))
        self.assertEqual((restored.dynamic_source_id, restored.rmp_source_id), (market.pk, reference.pk))
        self.assertEqual(
            dict(imported.tariffs.filter(energy_type=EnergyType.FEED_IN).values_list("name", "feed_in_role")),
            {tariff.name: FeedInRole.BASE, "HKN": FeedInRole.ADD_ON},
        )
        evidence = imported.invoices.get(invoice_number=invoice.invoice_number).dynamic_evidence
        self.assertCountEqual(evidence.values_list("source_id", flat=True), [market.pk, reference.pk])

    def test_disabled_market_source_blocks_tariff_restore_but_preserves_invoice_history(self):
        raw, tariff, market, reference, invoice = self._premium_archive()
        DynamicTariffSource.objects.filter(pk=market.pk).update(enabled=False)
        with self.assertRaises(ImportFailed) as ctx:
            import_archive(io.BytesIO(raw), owner=self.importer)
        failed = next(entry for entry in ctx.exception.errors if entry["label"] == tariff.name)
        self.assertIn("dynamic_source", failed["errors"])

        result = import_archive(io.BytesIO(raw), owner=self.importer, sections=["participants", "invoices"])
        restored = Zev.objects.get(pk=result["zev_id"])
        evidence = restored.invoices.get(invoice_number=invoice.invoice_number).dynamic_evidence
        self.assertCountEqual(evidence.values_list("source_id", flat=True), [market.pk, reference.pk])

    def test_format_14_preserves_tariff_confirmation_without_anonymisation_markers(self):
        raw, tariff, *_ = self._premium_archive()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
        for participant in participants:
            del participant["anonymized_at"]
        legacy = as_format_version(raw, 14, replace={"participants.json": participants})

        result = import_archive(io.BytesIO(legacy), owner=self.importer, sections=["participants", "tariffs"])
        restored = Zev.objects.get(pk=result["zev_id"])
        self.assertTrue(restored.tariffs.get(name=tariff.name).feed_in_settlement_confirmed)
        self.assertEqual(restored.participants.filter(anonymized_at__isnull=True).count(), len(participants))

    def _format_13(self, raw):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tariffs = json.loads(archive.read("tariffs.json"))
        for entry in tariffs:
            del entry["feed_in_settlement_confirmed"]
        return as_format_version(raw, 13, replace={"tariffs.json": tariffs})

    def test_format_13_imports_ordinary_tariffs_without_confirmation(self):
        zev, source = self._zev_with_dynamic_tariff()
        self._hkn_tariff(zev)
        raw = self._format_13(export_and_clear(zev))
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        tariffs = Tariff.objects.filter(zev_id=result["zev_id"])
        self.assertTrue(tariffs.filter(dynamic_source=source).exists())
        self.assertEqual(tariffs.get(name="HKN").feed_in_role, FeedInRole.ADD_ON)
        self.assertFalse(tariffs.filter(feed_in_settlement_confirmed=True).exists())

    def test_format_13_rejects_unconfirmed_premium_but_preserves_invoice_history(self):
        raw, tariff, market, reference, invoice = self._premium_archive()
        legacy = self._format_13(raw)
        with self.assertRaises(ImportFailed) as ctx:
            import_archive(io.BytesIO(legacy), owner=self.importer)
        failed = next(entry for entry in ctx.exception.errors if entry["label"] == tariff.name)
        self.assertIn("feed_in_settlement_confirmed", failed["errors"])

        result = import_archive(io.BytesIO(legacy), owner=self.importer, sections=["participants", "invoices"])
        restored = Zev.objects.get(pk=result["zev_id"])
        self.assertFalse(restored.tariffs.exists())
        evidence = restored.invoices.get(invoice_number=invoice.invoice_number).dynamic_evidence
        self.assertCountEqual(evidence.values_list("source_id", flat=True), [market.pk, reference.pk])

    def test_premium_tariff_with_a_monthly_reference_is_rejected(self):
        raw, tariff, *_ = self._premium_archive()
        monthly_url = "https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv"
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tariffs = json.loads(archive.read("tariffs.json"))
        next(entry for entry in tariffs if entry["name"] == tariff.name)["rmp_source"]["url"] = monthly_url
        raw = rewrite_archive(raw, replace={"tariffs.json": tariffs})

        with self.assertRaises(ImportFailed) as ctx:
            import_archive(io.BytesIO(raw), owner=self.importer)

        failed = next(entry for entry in ctx.exception.errors if entry["label"] == tariff.name)
        self.assertIn("rmp_source", failed["errors"])
        self.assertFalse(DynamicTariffSource.objects.filter(url=monthly_url).exists())

    def test_format_11_tariffs_default_to_floor_pricing(self):
        zev, source = self._zev_with_dynamic_tariff()
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tariffs = json.loads(archive.read("tariffs.json"))
        for tariff in tariffs:
            del tariff["feed_in_pricing_mode"], tariff["rmp_source"], tariff["feed_in_role"]
        raw = as_format_version(raw, 11, replace={"tariffs.json": tariffs})

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        restored = Tariff.objects.get(zev_id=result["zev_id"], dynamic_source=source)
        self.assertEqual(restored.feed_in_pricing_mode, FeedInPricingMode.FLOOR)
        self.assertIsNone(restored.rmp_source_id)

    def test_format_12_tariffs_default_to_the_base_role(self):
        zev = build_populated_zev(self.owner, meter_prefix="ROLE")
        self._hkn_tariff(zev)
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tariffs = json.loads(archive.read("tariffs.json"))
        self.assertEqual(next(entry for entry in tariffs if entry["name"] == "HKN")["feed_in_role"], "add_on")
        for tariff in tariffs:
            del tariff["feed_in_role"]
        raw = as_format_version(raw, 12, replace={"tariffs.json": tariffs})

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        restored = Tariff.objects.get(zev_id=result["zev_id"], name="HKN")
        self.assertEqual(restored.feed_in_role, FeedInRole.BASE)

    def test_invoice_provenance_survives_without_the_tariff_section(self):
        from tariffs.dynamic.evidence import record_invoice_evidence

        zev, source = self._zev_with_dynamic_tariff()
        invoice = zev.invoices.first()
        record_invoice_evidence(invoice, list(zev.tariffs.all()))
        evidence_from = invoice.dynamic_evidence.get().evidence_from
        raw = export_and_clear(zev, sections=["participants", "invoices"])
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        imported = Zev.objects.get(pk=result["zev_id"])
        evidence = imported.invoices.get(invoice_number=invoice.invoice_number).dynamic_evidence.get()
        self.assertEqual(evidence.source_id, source.pk)
        self.assertEqual(evidence.evidence_from, evidence_from)
        self.assertFalse(imported.tariffs.exists())

    def test_a_source_the_importing_instance_does_not_have_is_recreated(self):
        from tariffs.dynamic.models import DynamicTariffSource

        zev, _source = self._zev_with_dynamic_tariff()
        raw = export_and_clear(zev)
        # Nothing references the source any more, so this instance can forget
        # it entirely — which is the state a fresh instance starts in.
        DynamicTariffSource.objects.all().delete()

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        imported = Zev.objects.get(pk=result["zev_id"])
        dynamic = imported.tariffs.get(name="Grid usage (dynamic)")
        self.assertEqual(dynamic.dynamic_source.url, "https://api.tariffs.groupe-e.ch/v2/tariffs")
        self.assertEqual(dynamic.dynamic_source.tariff_name, "vario")
        # Recreated empty: the archive carries the link, never the series.
        self.assertIsNone(dynamic.dynamic_source.covers_from)

    def test_reusing_a_disabled_source_returns_warnings(self):
        zev, source = self._zev_with_dynamic_tariff()
        raw = export_and_clear(zev)
        source.enabled = False
        source.save(update_fields=["enabled"])
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertTrue(any("different settings" in warning for warning in result["warnings"]))
        self.assertTrue(any("disabled" in warning for warning in result["warnings"]))
        self.assertEqual([entry["code"] for entry in result["warning_diagnostics"]], [
            "source_settings_kept", "source_disabled",
        ])
        source.refresh_from_db()
        self.assertFalse(source.enabled)

    def test_a_static_tariff_still_arrives_without_a_source(self):
        zev, _source = self._zev_with_dynamic_tariff()
        raw = export_and_clear(zev)

        result = import_archive(io.BytesIO(raw), owner=self.importer)

        imported = Zev.objects.get(pk=result["zev_id"])
        static = imported.tariffs.exclude(name="Grid usage (dynamic)").first()
        self.assertIsNotNone(static)
        self.assertIsNone(static.dynamic_source_id)


class DynamicSourceImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("dynval_owner", UserRole.USER)

    def test_an_invalid_dynamic_source_is_rejected(self):
        from zev.transfer.importer import _Collector, _dynamic_source_for

        with self.assertRaises(ValueError):
            _dynamic_source_for({
                "dynamic_source": {
                    "label": "bad", "url": "https://example.test/prices",
                    "tariff_type": "grid", "tariff_name": "",
                    "request_mode": "invalid",
                }
            }, _Collector())

    def test_a_blank_v2_source_is_rejected_even_without_tariffs(self):
        from zev.transfer.importer import _Collector, _dynamic_source_for

        with self.assertRaisesRegex(ValueError, "product name"):
            _dynamic_source_for({"dynamic_source": {
                "label": "Blank", "url": "https://example.test/prices", "api_version": "v2_0_0",
                "tariff_type": "grid", "tariff_name": "",
            }}, _Collector())

    def test_a_format_version_2_archive_imports(self):
        zev = build_populated_zev(self.owner, meter_prefix="V2OK")
        raw = export_and_clear(zev)
        result = import_archive(io.BytesIO(raw), owner=self.owner)
        self.assertIn("zev_id", result)

    def test_a_format_version_1_static_archive_still_imports(self):
        zev = build_populated_zev(self.owner, meter_prefix="V1STATIC")
        raw = as_format_version(export_and_clear(zev), 1)

        result = import_archive(io.BytesIO(raw), owner=self.owner)

        imported = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(imported.tariffs.count(), 1)

    def test_a_format_version_1_legacy_adapter_dynamic_descriptor_imports(self):
        from tariffs.dynamic.models import DynamicTariffSource

        zev = build_populated_zev(self.owner, meter_prefix="V1DYNAMIC")
        source = DynamicTariffSource.objects.create(
            label="Legacy grid", url="https://prices.example.test/v1",
            api_version="v1_0_5", tariff_type="grid", tariff_name="",
        )
        Tariff.objects.create(
            zev=zev, name="Legacy dynamic", category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1), dynamic_source=source,
        )
        raw = export_and_clear(zev)
        DynamicTariffSource.objects.all().delete()

        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tariffs = json.loads(archive.read("tariffs.json"))
        descriptor = next(item["dynamic_source"] for item in tariffs if item["dynamic_source"])
        for field in ("api_version", "request_mode", "query_tariff_type", "supports_range"):
            descriptor.pop(field, None)
        descriptor["adapter"] = "vse_v1"
        raw = as_format_version(raw, 1, replace={"tariffs.json": tariffs})

        result = import_archive(io.BytesIO(raw), owner=self.owner)

        imported = Zev.objects.get(pk=result["zev_id"])
        dynamic = imported.tariffs.get(name="Legacy dynamic")
        self.assertEqual(dynamic.dynamic_source.api_version, "v1_0_5")
        self.assertEqual(dynamic.dynamic_source.request_mode, "standard")
        self.assertEqual(dynamic.dynamic_source.query_tariff_type, "grid")
        self.assertTrue(dynamic.dynamic_source.supports_range)


class SchemaParityTests(TestCase):
    """The archive's hand-written field lists are a file format, not a mirror
    of the serializers — but they must stay true to the models. A field renamed
    or removed on a model silently stops travelling unless this catches it."""

    MODEL_BY_SECTION = {
        "DYNAMIC_SOURCE_FIELDS": DynamicTariffSource,
        "ZEV_FIELDS": Zev,
        "PARTY_FIELDS": Party,
        "PARTY_ROLE_FIELDS": ZevPartyRole,
        "BUILDING_FIELDS": Building,
        "PARTICIPANT_FIELDS": Participant,
        "METERING_POINT_FIELDS": MeteringPoint,
        "ASSIGNMENT_FIELDS": MeteringPointAssignment,
        "TARIFF_FIELDS": Tariff,
        "TARIFF_PERIOD_FIELDS": TariffPeriod,
        "INVOICE_FIELDS": Invoice,
        "INVOICE_ITEM_FIELDS": InvoiceItem,
        "PAYMENT_FIELDS": Payment,
        "CREDIT_FIELDS": Credit,
        "CREDIT_APPLICATION_FIELDS": CreditApplication,
        "SUPPLEMENTARY_SOURCE_FIELDS": SupplementarySource,
        "PV_PLANE_FIELDS": PvPlane,
        "CHARGE_FIELDS": Charge,
        "DELIVERED_DOCUMENT_FIELDS": DeliveredDocument,
        "BANK_TRANSACTION_FIELDS": BankTransaction,
    }

    # The participant layout of formats 1–4, which no current model matches.
    UNCHECKED_FIELD_LISTS = {"LEGACY_PARTICIPANT_FIELDS"}

    # Exclude IDs and parent references represented separately, audit fields
    # and local file paths. The optional invoice_pdfs section carries PDF bytes.
    # Keep participant_invoice_access off until the operator enables it.
    FIELDS_EXCLUDED_FROM_ARCHIVE = {
        "DYNAMIC_SOURCE_FIELDS": {
            "id",
            "created_at",
            "updated_at",
            "last_fetch_status",
            "last_fetch_at",
            "last_success_at",
            "last_fetch_error",
            "last_fetch_diagnostics",
            "covers_from",
            "covers_to",
            "recovery_from",
        },
        "ZEV_FIELDS": {
            "id",
            "created_at",
            "updated_at",
            "participant_invoice_access",
            "disabled_at",
            "disabled_by",
            "disabled_reason",
        },
        # ``sort_name`` is derived on save; a party, a role and a participant
        # point at each other through archive ids (``id``, ``party_id``).
        # ``user`` is an account reference: accounts never travel.
        "PARTY_FIELDS": {"id", "zev", "user", "team", "sort_name", "created_at", "updated_at"},
        # A role and a metering point point at their building through the
        # archive id ``building_id`` (format 6).
        "PARTY_ROLE_FIELDS": {"id", "zev", "party", "building", "created_at", "updated_at"},
        "BUILDING_FIELDS": {"id", "zev", "created_at", "updated_at"},
        "PARTICIPANT_FIELDS": {"id", "zev", "user", "party", "created_at", "updated_at"},
        "METERING_POINT_FIELDS": {"id", "zev", "building", "created_at", "updated_at"},
        "ASSIGNMENT_FIELDS": {"id", "metering_point", "participant", "created_at", "updated_at"},
        # Source links travel as nested natural keys, not as their FK ids,
        # because the source row is shared across communities and instances.
        "TARIFF_FIELDS": {"id", "zev", "created_at", "updated_at", "dynamic_source", "rmp_source"},
        "TARIFF_PERIOD_FIELDS": {"id", "tariff"},
        # ``pdf_status`` rides with ``pdf_file``: the document does not travel, so
        # an imported invoice has none, and carrying the exporter's "ready"
        # would describe a file that is not in the archive.
        "INVOICE_FIELDS": {
            "id",
            "zev",
            "participant",
            "pdf_file",
            "pdf_status",
            "pdf_pending_until",
            "created_at",
            "updated_at",
        },
        "INVOICE_ITEM_FIELDS": {"id", "invoice"},
        # Nested under its invoice; ``created_by`` is an account. The bank transaction
        # travels as ``bank_transaction_id``.
        "PAYMENT_FIELDS": {"id", "invoice", "bank_transaction", "paid_notice_pending", "created_by", "created_at"},
        # Nested under its invoice; the PDF travels in ``invoice_pdfs``.
        "CREDIT_FIELDS": {
            "id", "zev", "participant", "source_invoice", "pdf_file", "pdf_status", "pdf_pending_until",
            "created_by",
        },
        # Nested under the invoice that used the credit; the credit travels by ``credit_number``.
        "CREDIT_APPLICATION_FIELDS": {"id", "credit", "invoice"},
        # A source travels by ``meter_id`` and the archive ``participant_id``. Nothing that holds
        # a secret or describes a live connection travels: the credential and push token, the
        # on/off switch and status, the sync bookkeeping and the last comparison with the meter all
        # belong to the instance that held the connection. ``created_by`` is an account.
        "SUPPLEMENTARY_SOURCE_FIELDS": {
            "id",
            "zev",
            "live_last_seen_at",
            "metering_point",
            "participant",
            "credential_encrypted",
            "push_token_prefix",
            "push_token_hash",
            "push_token_created_at",
            "push_token_last_used_at",
            "enabled",
            "status",
            "last_sync_at",
            "last_success_at",
            "last_error",
            "reconciliation",
            "created_by",
            "created_at",
            "updated_at",
        },
        "PV_PLANE_FIELDS": {"id", "metering_point", "created_at", "updated_at"},
        # Its participants (many-to-many) travel as ``participant_ids``.
        "CHARGE_FIELDS": {"id", "zev", "created_at", "updated_at"},
        # The importer stores the archived PDF and sets ``file`` and ``size_bytes``
        # from it. Links travel as ``participant_id``, ``invoice_number`` and
        # ``superseded_by_id``; ``contract_issue`` is not in the archive.
        "DELIVERED_DOCUMENT_FIELDS": {
            "id",
            "zev",
            "participant",
            "file",
            "size_bytes",
            "invoice",
            "contract_issue",
            "delivered_by",
            "batch_id",
            "superseded_by",
            "withdrawn_by",
        },
        # Payments point at it through its archive id. Which file it came from, which credit a
        # reversal took back and who decided on it stay behind.
        "BANK_TRANSACTION_FIELDS": {
            "id", "zev", "bank_import", "reverses", "resolved_by", "resolved_at", "purged_shares",
        },
    }

    def test_every_field_list_is_checked_or_exempt(self):
        from zev.transfer import schema

        declared = {name for name in vars(schema) if name.endswith("_FIELDS")}
        checked = set(self.MODEL_BY_SECTION)
        self.assertEqual(checked & self.UNCHECKED_FIELD_LISTS, set())
        self.assertEqual(declared, checked | self.UNCHECKED_FIELD_LISTS)

    def test_field_lists_match_their_models_exactly(self):
        from zev.transfer import schema

        for list_name, model in self.MODEL_BY_SECTION.items():
            declared = set(getattr(schema, list_name))
            model_fields = {field.name for field in model._meta.fields}
            excluded = self.FIELDS_EXCLUDED_FROM_ARCHIVE[list_name]
            self.assertEqual(
                declared,
                model_fields - excluded,
                (
                    f"{list_name} has drifted from {model.__name__}. "
                    "Remove fields that stopped travelling or stop excluding "
                    "fields that now do — either way the archive's format "
                    "description and the model disagree."
                ),
            )

    def test_reading_csv_columns_exist_on_the_reading_model(self):
        from zev.transfer import schema

        model_fields = {field.name for field in MeterReading._meta.fields}
        for name in schema.READING_CSV_COLUMNS:
            if name == "meter_id":
                continue  # the meter column names the owning metering point
            self.assertIn(
                name,
                model_fields,
                f"READING_CSV_COLUMNS names {name!r}, which is not a MeterReading field.",
            )


    def test_boundary_csv_includes_all_revision_fields(self):
        from metering.models import BoundaryReading
        from zev.transfer import schema

        model_fields = {field.attname for field in BoundaryReading._meta.fields}
        self.assertEqual(set(schema.BOUNDARY_READING_CSV_COLUMNS), model_fields - {"id"})

    def test_supplementary_reading_columns_exist_on_the_reading_model(self):
        from metering.models import SupplementaryReading
        from zev.transfer import schema

        model_fields = {field.name for field in SupplementaryReading._meta.fields}
        for name in schema.SUPPLEMENTARY_READING_CSV_COLUMNS:
            if name == "meter_id":
                continue
            self.assertIn(name, model_fields)


class TransferEndpointTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("tx_admin", UserRole.ADMIN)
        cls.owner = make_user("tx_owner", UserRole.USER)
        cls.other_owner = make_user("tx_other", UserRole.USER)
        create_managed_zev(name="Somebody else's ZEV", owner=cls.other_owner)
        cls.zev = build_populated_zev(cls.owner, meter_prefix="TX")

    def setUp(self):
        self.client = APIClient()

    def test_an_owner_can_export_their_own_zev(self):
        auth(self.client, self.owner)
        response = self.client.get(f"{ZEV_URL}/{self.zev.id}/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("openzev-export-transfer-zev-", response["Content-Disposition"])
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertIn(MANIFEST_NAME, archive.namelist())

    def test_an_owner_cannot_export_somebody_elses_zev(self):
        auth(self.client, self.other_owner)
        response = self.client.get(f"{ZEV_URL}/{self.zev.id}/export/")
        self.assertEqual(response.status_code, 404)

    def test_export_accepts_a_section_selection(self):
        auth(self.client, self.admin)
        response = self.client.get(f"{ZEV_URL}/{self.zev.id}/export/?sections=tariffs")
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertEqual(set(archive.namelist()), {MANIFEST_NAME, "tariffs.json"})

    def test_export_rejects_an_incomplete_selection_with_a_reason(self):
        auth(self.client, self.admin)
        response = self.client.get(f"{ZEV_URL}/{self.zev.id}/export/?sections=readings")
        self.assertEqual(response.status_code, 400)
        self.assertIn("metering_points", response.json()["detail"])

    def test_export_rejects_an_unknown_section(self):
        auth(self.client, self.admin)
        response = self.client.get(f"{ZEV_URL}/{self.zev.id}/export/?sections=secrets")
        self.assertEqual(response.status_code, 400)
        self.assertIn("secrets", response.json()["detail"])

    def test_the_dependency_graph_is_served_rather_than_hard_coded_client_side(self):
        auth(self.client, self.owner)
        response = self.client.get(f"{ZEV_URL}/transfer-sections/")
        self.assertEqual(response.status_code, 200)
        graph = {entry["name"]: entry["requires"] for entry in response.json()["sections"]}
        self.assertEqual(graph["readings"], ["metering_points"])
        self.assertEqual(list(graph), list(SECTIONS))

    def _upload(self, raw, name="archive.zip"):
        upload = io.BytesIO(raw)
        upload.name = name
        return upload

    def test_an_admin_can_import_an_archive(self):
        raw = export_and_clear(self.zev)
        auth(self.client, self.admin)
        response = self.client.post(
            f"{ZEV_URL}/import-archive/",
            {"file": self._upload(raw), "name": "Imported TX"},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["zev_name"], "Imported TX")
        self.assertEqual(body["counts"]["participants"], 2)
        self.assertTrue(ZevAccessGrant.objects.filter(zev_id=body["zev_id"], user=self.admin, role="manager").exists())

    def test_a_zev_owner_cannot_import(self):
        """Import creates a ZEV, and only admins create ZEVs on this instance."""
        auth(self.client, self.owner)
        response = self.client.post(
            f"{ZEV_URL}/import-archive/",
            {"file": self._upload(export_to_bytes(self.zev))},
            format="multipart",
        )
        self.assertEqual(response.status_code, 403)

    def test_import_reports_every_failure_in_the_response_body(self):
        raw = as_format_version(
            export_and_clear(self.zev, ["zev", "participants"]),
            4,
            replace={"participants.json": [{"first_name": "X", "last_name": "Y", "valid_from": "nope"}]},
        )
        auth(self.client, self.admin)
        response = self.client.post(
            f"{ZEV_URL}/import-archive/", {"file": self._upload(raw)}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body["total_errors"], 1)
        self.assertEqual(body["errors"][0]["section"], "participants")
        self.assertEqual(body["errors"][0]["label"], "X Y")

    def test_import_without_a_file_says_so(self):
        auth(self.client, self.admin)
        response = self.client.post(f"{ZEV_URL}/import-archive/", {}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_import_accepts_repeated_sections_fields(self):
        """The documented ``sections=zev&sections=participants`` form must not
        silently drop all but the last value for want of a ``getlist()``."""
        raw = export_and_clear(self.zev)
        auth(self.client, self.admin)
        response = self.client.post(
            f"{ZEV_URL}/import-archive/",
            {"file": self._upload(raw), "sections": ["zev", "participants"]},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["sections"], ["zev", "participants"])
        self.assertEqual(list(body["counts"]), ["parties", "party_roles", "participants"])

    def test_export_accepts_repeated_sections_query_params(self):
        auth(self.client, self.owner)
        response = self.client.get(
            f"{ZEV_URL}/{self.zev.id}/export/",
            {"sections": ["zev", "participants"]},
        )
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        self.assertEqual(manifest["sections"], ["zev", "participants"])

    def test_inspect_returns_the_manifest_without_creating_anything(self):
        before = Zev.objects.count()
        auth(self.client, self.admin)
        response = self.client.post(
            f"{ZEV_URL}/inspect-archive/",
            {"file": self._upload(export_to_bytes(self.zev))},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200)
        # A request that names no sections carries everything except the opt-in ones.
        self.assertEqual(response.json()["sections"], [name for name in SECTIONS if name not in OPT_IN_SECTIONS])
        self.assertEqual(Zev.objects.count(), before)

    def test_inspect_refuses_a_file_that_is_not_an_archive(self):
        auth(self.client, self.admin)
        response = self.client.post(
            f"{ZEV_URL}/inspect-archive/", {"file": self._upload(b"nope")}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)


class PartyTransferTests(TestCase):
    """Format 5 carries a ZEV's parties and their dated roles (#761)."""

    def setUp(self):
        self.owner = make_user("pt_owner", UserRole.USER)
        self.importer = make_user("pt_importer", UserRole.ADMIN)
        self.zev = create_managed_zev(name="Parties", owner=self.owner, invoice_prefix="PT")
        self.tenant = Participant.objects.create(
            zev=self.zev, first_name="Ann", last_name="Muster", name_addition="und Max Muster",
            email="ann@example.com", city="Bern", valid_from=date(2026, 1, 1), valid_to=date(2026, 6, 30),
        )
        # The same household again after moving within the ZEV.
        Participant.objects.create(zev=self.zev, party=self.tenant.party, valid_from=date(2026, 7, 1))
        self.company = Participant.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Sonne AG",
            email="info@sonne.example", valid_from=date(2026, 1, 1),
        )
        self.agency = Party.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Verwaltung Nord", notes="Not a participant",
        )
        assign_role(self.zev, self.company.party, PartyRole.ISSUER, date(2026, 1, 1))
        assign_role(self.zev, self.tenant.party, PartyRole.ISSUER, date(2026, 7, 1))
        assign_role(self.zev, self.agency, PartyRole.REPRESENTATIVE, date(2026, 1, 1))
        assign_role(self.zev, self.tenant.party, PartyRole.LANDOWNER, date(2026, 1, 1))
        assign_role(self.zev, self.company.party, PartyRole.LANDOWNER, date(2026, 1, 1))

    def _import(self, raw):
        return import_archive(io.BytesIO(raw), owner=self.importer, name_override="Copy")

    def test_parties_and_roles_survive_a_round_trip(self):
        result = self._import(export_to_bytes(self.zev, ["zev", "participants"]))
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual((result["counts"]["parties"], result["counts"]["party_roles"]), (3, 5))
        self.assertEqual(
            sorted(copy.parties.values_list("sort_name", "kind", "notes")),
            [("Muster", "person", ""), ("Sonne AG", "organisation", ""), ("Verwaltung Nord", "organisation", "Not a participant")],
        )
        household = copy.parties.get(last_name="Muster")
        self.assertEqual(household.name_addition, "und Max Muster")
        self.assertEqual(household.participations.count(), 2)
        self.assertFalse(copy.parties.get(organisation_name="Verwaltung Nord").participations.exists())
        self.assertEqual(
            sorted(copy.party_roles.values_list("role", "party__sort_name", "valid_from", "valid_to")),
            [
                ("issuer", "Muster", date(2026, 7, 1), None),
                ("issuer", "Sonne AG", date(2026, 1, 1), date(2026, 6, 30)),
                ("landowner", "Muster", date(2026, 1, 1), None),
                ("landowner", "Sonne AG", date(2026, 1, 1), None),
                ("representative", "Verwaltung Nord", date(2026, 1, 1), None),
            ],
        )
        self.assertEqual(issuer_on(copy, date(2026, 3, 1)).display_name, "Sonne AG")

    def test_a_format_4_archive_gives_each_participant_a_party_and_no_roles(self):
        result = self._import(as_format_version(export_to_bytes(self.zev, ["zev", "participants"]), 4))
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(copy.participants.count(), 3)
        self.assertEqual(copy.parties.count(), 3)
        self.assertFalse(copy.party_roles.exists())
        self.assertEqual(copy.participants.get(party__kind="organisation").display_name, "Sonne AG")

    def test_a_participant_naming_an_unknown_party_is_rejected(self):
        raw = export_to_bytes(self.zev, ["zev", "participants"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            participants = json.loads(archive.read("participants.json"))
        participants[0]["party_id"] = "not-a-party"
        with self.assertRaises(ImportFailed) as ctx:
            self._import(rewrite_archive(raw, replace={"participants.json": participants}))
        self.assertEqual(ctx.exception.errors[0]["errors"], {"party_id": ["Unknown party."]})

    def test_overlapping_issuers_are_rejected(self):
        raw = export_to_bytes(self.zev, ["zev", "participants"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            roles = json.loads(archive.read("party_roles.json"))
        for role in roles:
            if role["role"] == "issuer":
                role["valid_to"] = None
        with self.assertRaises(ImportFailed) as ctx:
            self._import(rewrite_archive(raw, replace={"party_roles.json": roles}))
        self.assertIn("Overlaps another holder of this role.", str(ctx.exception.errors))
        self.assertFalse(Zev.objects.filter(name="Copy").exists())


class BuildingTransferTests(TestCase):
    """Format 6 carries a ZEV's buildings (#890)."""

    def setUp(self):
        self.owner = make_user("bt_owner", UserRole.USER)
        self.importer = make_user("bt_importer", UserRole.ADMIN)
        self.zev = create_managed_zev(name="Sites", owner=self.owner, invoice_prefix="BT", zev_type="vzev")
        self.anna = Participant.objects.create(
            zev=self.zev, first_name="Anna", last_name="Eins", email="anna@example.com",
            address_line1="Weg 1", postal_code="3000", city="Bern", valid_from=date(2026, 1, 1),
        )
        self.ben = Participant.objects.create(
            zev=self.zev, first_name="Ben", last_name="Zwei", email="ben@example.com",
            address_line1="Weg 2", postal_code="3000", city="Bern", valid_from=date(2026, 1, 1),
        )
        self.house_a = Building.objects.create(zev=self.zev, name="Haus A", address_line1="Weg 1", postal_code="3000", city="Bern", egid=101)
        self.house_b = Building.objects.create(zev=self.zev, name="Haus B", address_line1="Weg 2", postal_code="3000", city="Bern", notes="Hinten")
        self.point_a = MeteringPoint.objects.create(zev=self.zev, meter_id="BT-A", building=self.house_a)
        self.point_b = MeteringPoint.objects.create(zev=self.zev, meter_id="BT-B", building=self.house_b)
        # Holders are the other way round from the addresses: only the stored
        # building decides after a format 6 round trip.
        MeteringPointAssignment.objects.create(metering_point=self.point_a, participant=self.ben, valid_from=date(2026, 1, 1))
        MeteringPointAssignment.objects.create(metering_point=self.point_b, participant=self.anna, valid_from=date(2026, 1, 1))
        assign_role(self.zev, self.anna.party, PartyRole.ISSUER, date(2026, 1, 1))
        assign_role(self.zev, self.anna.party, PartyRole.LANDOWNER, date(2026, 1, 1), building=self.house_b)
        assign_role(self.zev, self.ben.party, PartyRole.LANDOWNER, date(2026, 1, 1))

    def _import(self, raw, sections=None):
        return import_archive(io.BytesIO(raw), owner=self.importer, name_override="Copy", sections=sections)

    def test_buildings_points_and_landowner_buildings_survive_a_round_trip(self):
        raw = export_and_clear(self.zev, ["zev", "participants", "metering_points"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertIn("buildings.json", archive.namelist())
            self.assertEqual(json.loads(archive.read(MANIFEST_NAME))["counts"]["buildings"], 2)
        result = self._import(raw)
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(result["counts"]["buildings"], 2)
        self.assertEqual(
            sorted(copy.buildings.values_list("name", "address_line1", "egid", "notes")),
            [("Haus A", "Weg 1", 101, ""), ("Haus B", "Weg 2", None, "Hinten")],
        )
        self.assertEqual(
            sorted(copy.metering_points.values_list("meter_id", "building__name")), [("BT-A", "Haus A"), ("BT-B", "Haus B")],
        )
        self.assertEqual(
            sorted(copy.party_roles.filter(role="landowner").values_list("party__sort_name", "building__name"),
                   key=lambda row: row[0]),
            [("Eins", "Haus B"), ("Zwei", None)],
        )

    def test_coordinates_and_pv_planes_survive_a_round_trip(self):
        self.house_a.latitude, self.house_a.longitude = Decimal("47.37691"), Decimal("8.54169")
        self.house_a.save()
        self.point_a.meter_type = "production"
        self.point_a.save()
        PvPlane.objects.create(metering_point=self.point_a, label="South", peak_power_kwp=Decimal("8.50"), tilt_deg=30, azimuth_deg=-10)
        PvPlane.objects.create(metering_point=self.point_a, label="West", peak_power_kwp=Decimal("4"), tilt_deg=15, azimuth_deg=90)

        result = self._import(export_and_clear(self.zev, ["zev", "participants", "metering_points"]))

        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(
            copy.buildings.values_list("latitude", "longitude").get(name="Haus A"), (Decimal("47.37691"), Decimal("8.54169"))
        )
        self.assertEqual(
            sorted(PvPlane.objects.filter(metering_point__zev=copy).values_list("label", "peak_power_kwp", "tilt_deg", "azimuth_deg")),
            [("South", Decimal("8.50"), 30, -10), ("West", Decimal("4.00"), 15, 90)],
        )

    def test_an_archive_without_planes_or_coordinates_still_imports(self):
        result = self._import(export_and_clear(self.zev, ["zev", "participants", "metering_points"]))
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertIsNone(copy.buildings.get(name="Haus A").latitude)
        self.assertFalse(PvPlane.objects.filter(metering_point__zev=copy).exists())

    def test_non_imported_ids_survive_a_round_trip(self):
        virtual = [f"CH99999012345000000000000000000{n}" for n in (91, 92)]
        for meter_id in virtual:
            NonImportedMeterId.objects.create(zev=self.zev, meter_id=meter_id)
        raw = export_and_clear(self.zev, ["zev", "participants", "metering_points"])

        result = self._import(raw)

        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(list(copy.non_imported_meter_ids.values_list("meter_id", flat=True)), virtual)
        self.assertEqual(result["counts"]["non_imported_meter_ids"], 2)
        copy.delete()
        older = Zev.objects.get(pk=self._import(as_format_version(raw, 20))["zev_id"])
        self.assertFalse(older.non_imported_meter_ids.exists())

    def test_a_non_imported_id_that_is_a_metering_point_here_refuses_the_archive(self):
        virtual = "CH9999901234500000000000000000091"
        NonImportedMeterId.objects.create(zev=self.zev, meter_id=virtual)
        raw = export_and_clear(self.zev, ["zev", "participants", "metering_points"])
        MeteringPoint.objects.create(zev=create_managed_zev(name="Elsewhere"), meter_id=virtual)
        with self.assertRaises(ImportFailed) as caught:
            self._import(raw)
        self.assertEqual([error["label"] for error in caught.exception.errors], [virtual])
        self.assertFalse(Zev.objects.filter(name="Copy").exists())

    def test_a_format_5_archive_applies_the_participant_address_rule(self):
        raw = as_format_version(export_and_clear(self.zev), 5)
        result = self._import(raw)
        copy = Zev.objects.get(pk=result["zev_id"])
        # Rewritten as format 5, so the archive's buildings are not read: the
        # rule builds one per participant address instead, and the points go to
        # the building of their holder.
        self.assertNotIn("buildings", result["counts"])
        self.assertEqual(sorted(copy.buildings.values_list("address_line1", flat=True)), ["Weg 1", "Weg 2"])
        self.assertEqual(
            sorted(copy.metering_points.values_list("meter_id", "building__address_line1")),
            [("BT-A", "Weg 2"), ("BT-B", "Weg 1")],
        )
        self.assertFalse(copy.party_roles.filter(building__isnull=False).exists())

    def test_metering_points_not_selected_leaves_a_default_building(self):
        raw = export_to_bytes(self.zev, ["zev", "participants"])
        result = self._import(raw)
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(copy.buildings.count(), 1)
        self.assertEqual(copy.buildings.get().address_line1, "Weg 1")  # the issuer's

    def test_a_landowner_keeps_no_building_when_buildings_are_not_imported(self):
        raw = export_to_bytes(self.zev, ["zev", "participants"])
        result = self._import(raw)
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(copy.party_roles.filter(role="landowner").count(), 2)
        self.assertFalse(copy.party_roles.filter(building__isnull=False).exists())

    def test_a_point_naming_an_unknown_building_falls_back_to_the_default(self):
        raw = export_and_clear(self.zev, ["zev", "participants", "metering_points"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            points = json.loads(archive.read("metering_points.json"))
        points[0]["building_id"] = "not-a-building"
        result = self._import(rewrite_archive(raw, replace={"metering_points.json": points}))
        copy = Zev.objects.get(pk=result["zev_id"])
        self.assertEqual(copy.metering_points.count(), 2)
        self.assertEqual(copy.buildings.count(), 2)


SEL_CONS_ID = "CH9999901234500000000000000000042"
SEL_ALIAS_ID = "CH9999901234500000000000000000099"
SEL_OTHER_ID = "CH9999901234500000000000000000077"
SEL_C38 = '<rsm:VSENationalCode>C38</rsm:VSENationalCode>'
SEL_CREATION = "2025-06-05T15:40:05+00:00"


def _sdat_file(content, name="delivery.xml"):
    return SimpleUploadedFile(name, content, content_type="application/xml")


class ProvenanceQuarantineTransferTests(TestCase):
    """Format 9: billable provenance, aliases and held observations round-trip."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("pq_owner", UserRole.USER)
        cls.importer = make_user("pq_importer", UserRole.ADMIN)

    def _build_zev(self, prefix="PQ"):
        zev = create_managed_zev(name=f"{prefix} ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="PQ")
        Participant.objects.create(
            zev=zev, first_name="Provenance", last_name="Case", email=f"{prefix.lower()}@example.com",
            valid_from=date(2026, 1, 1),
        )
        cons = MeteringPoint.objects.create(
            zev=zev, meter_id=f"{prefix}-CONS-1", secondary_meter_id=SEL_ALIAS_ID,
            meter_type=MeteringPointType.CONSUMPTION,
        )
        other = MeteringPoint.objects.create(
            zev=zev, meter_id=f"{prefix}-OTHER-1", meter_type=MeteringPointType.CONSUMPTION,
        )
        MeterReading.objects.create(
            metering_point=cons, timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.2500"), direction="in", resolution="15min",
            import_source="sdatch",
            source_creation=datetime.fromisoformat(SEL_CREATION),
            source_document_id="PROV-BLK", source_delivery_id="PROV-DEL",
            business_reason="E88", condition="56",
            source_product="8716867000030", source_unit="KWH",
            source_meter_id=SEL_ALIAS_ID,
        )
        QuarantinedReading.objects.create(
            metering_point=cons, timestamp=datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("9.5000"), direction="in", resolution="15min",
            import_source="sdatch",
            source_creation=datetime.fromisoformat(SEL_CREATION),
            source_document_id="HELD-BLK", source_delivery_id="HELD-DEL",
            business_reason="C38", condition="21",
            source_product="8716867000030", source_unit="KWH",
            source_meter_id=f"{prefix}-CONS-1",
        )
        return zev, cons, other

    def test_export_carries_current_format_with_quarantine_counts(self):
        zev, cons, other = self._build_zev()
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(zev))) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
            names = archive.namelist()
        self.assertEqual(manifest["format_version"], FORMAT_VERSION)
        self.assertEqual(manifest["counts"]["quarantined_readings"], 1)
        quarantine_members = [name for name in names if name.startswith(f"{QUARANTINE_DIR}/")]
        self.assertEqual(len(quarantine_members), 1)
        reading_members = [name for name in names if name.startswith("readings/")]
        self.assertEqual(len(reading_members), 2)

    def test_round_trip_preserves_provenance_aliases_and_held_rows(self):
        zev, cons, other = self._build_zev()
        result = import_archive(io.BytesIO(export_and_clear(zev)), owner=self.importer)
        copy = Zev.objects.get(pk=result["zev_id"])

        point = copy.metering_points.get(meter_id="PQ-CONS-1")
        self.assertEqual(point.secondary_meter_id, SEL_ALIAS_ID)
        reading = MeterReading.objects.get(metering_point=point)
        self.assertEqual(reading.energy_kwh, Decimal("1.2500"))
        self.assertEqual(reading.source_creation, datetime.fromisoformat(SEL_CREATION))
        self.assertEqual(reading.source_document_id, "PROV-BLK")
        self.assertEqual(reading.source_delivery_id, "PROV-DEL")
        self.assertEqual(reading.business_reason, "E88")
        self.assertEqual(reading.condition, "56")
        self.assertEqual(reading.source_product, "8716867000030")
        self.assertEqual(reading.source_unit, "KWH")
        self.assertEqual(reading.source_meter_id, SEL_ALIAS_ID)

        held = QuarantinedReading.objects.get(metering_point=point)
        self.assertEqual(held.energy_kwh, Decimal("9.5000"))
        self.assertEqual(held.business_reason, "C38")
        self.assertEqual(held.condition, "21")
        self.assertEqual(held.source_document_id, "HELD-BLK")
        self.assertEqual(held.source_delivery_id, "HELD-DEL")
        self.assertEqual(held.source_creation, datetime.fromisoformat(SEL_CREATION))
        self.assertEqual(held.source_meter_id, "PQ-CONS-1")

    def test_invoice_correction_state_survives_transfer(self):
        from invoices.models import InvoiceReadingImpact
        zev, _, _ = self._build_zev()
        participant = zev.participants.first()
        invoice = Invoice.objects.create(zev=zev, participant=participant, invoice_number="PQ-123",
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31), total_chf=Decimal("42"))
        impact = InvoiceReadingImpact.objects.create(invoice=invoice, evidence={"source": "sdat-import", "delivery_id": "DEL-OLD"})
        created = impact.created_at
        resolved = InvoiceReadingImpact.objects.create(invoice=invoice, evidence={"source": "import-deletion"},
            resolved_at=created, resolution="cancelled")
        result = import_archive(io.BytesIO(export_and_clear(zev)), owner=self.importer)
        restored = InvoiceReadingImpact.objects.get(invoice__zev_id=result["zev_id"], resolved_at__isnull=True)
        self.assertEqual(restored.evidence, {"source": "sdat-import", "delivery_id": "DEL-OLD"})
        self.assertEqual(restored.created_at, created)
        self.assertIsNone(restored.import_log_id)
        closed = InvoiceReadingImpact.objects.get(invoice__zev_id=result["zev_id"], resolved_at__isnull=False)
        self.assertEqual(closed.resolution, resolved.resolution)
        self.assertEqual(closed.resolved_at, resolved.resolved_at)

    def test_format10_invalid_correction_state_rejects_archive(self):
        zev, _, _ = self._build_zev()
        Invoice.objects.create(zev=zev, participant=zev.participants.first(), invoice_number="PQ-123",
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31), total_chf=Decimal("42"))
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoice = json.loads(archive.read("invoices.json"))[0]
        for state in (None,
                      [{"evidence": {"source": float("nan")}, "created_at": "2026-01-01T00:00:00Z"}],
                      [{"evidence": {"source": "sdat-import"}, "created_at": "2026-01-01T00:00:00Z", "resolution": "cancelled"}]):
            with self.subTest(state=state):
                entry = {key: value for key, value in invoice.items() if key != "reading_impacts"}
                if state is not None:
                    entry["reading_impacts"] = state
                damaged = rewrite_archive(raw, replace={"invoices.json": [entry]})
                with self.assertRaises(ImportFailed):
                    import_archive(io.BytesIO(damaged), owner=self.importer)
                self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())
        legacy = as_format_version(raw, 9, replace={"invoices.json": [{key: value for key, value in invoice.items() if key != "reading_impacts"}]})
        result = import_archive(io.BytesIO(legacy), owner=self.importer)
        from invoices.models import InvoiceReadingImpact
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice__zev_id=result["zev_id"]).exists())

    def test_v9_requires_quarantine_count(self):
        zev, _, _ = self._build_zev()
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        del manifest["counts"]["quarantined_readings"]
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaisesRegex(ArchiveError, "quarantined_readings"):
            import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_bad_provenance_in_either_stream_rejects_the_entire_archive(self):
        zev, _, _ = self._build_zev()
        raw = export_and_clear(zev)
        for directory in ("readings", QUARANTINE_DIR):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                name = next(name for name in archive.namelist() if name.startswith(f"{directory}/PQ-CONS-1-"))
                reader = csv.DictReader(io.StringIO(archive.read(name).decode()))
                rows = list(reader)
                columns = reader.fieldnames
            for field, value in (("source_creation", "not-a-date"), ("source_delivery_id", "D" * 65), ("source_meter_id", "M" * 65)):
                with self.subTest(directory=directory, field=field):
                    edited = io.StringIO()
                    writer = csv.DictWriter(edited, fieldnames=columns)
                    writer.writeheader()
                    writer.writerows([{**row, field: value} for row in rows])
                    damaged = rewrite_archive(raw, replace={name: edited.getvalue().encode()})
                    with self.assertRaises(ImportFailed) as caught:
                        import_archive(io.BytesIO(damaged), owner=self.importer)
                    self.assertIn(field, caught.exception.errors[0]["errors"])
                    self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_v9_missing_provenance_header_is_rejected(self):
        zev, _, _ = self._build_zev()
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            name = next(name for name in archive.namelist() if name.startswith("readings/PQ-CONS-1-"))
            reader = csv.DictReader(io.StringIO(archive.read(name).decode()))
            rows = list(reader)
            columns = [column for column in reader.fieldnames if column != "source_creation"]
        edited = io.StringIO()
        writer = csv.DictWriter(edited, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        damaged = rewrite_archive(raw, replace={name: edited.getvalue().encode()})
        with self.assertRaises(ImportFailed) as caught:
            import_archive(io.BytesIO(damaged), owner=self.importer)
        self.assertIn("source_creation", str(caught.exception.errors))
        self.assertFalse(Zev.objects.filter(access_grants__user=self.importer).exists())

    def test_quarantine_row_naming_another_meter_is_stored_not_rebound(self):
        zev, cons, other = self._build_zev()
        raw = export_to_bytes(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = [name for name in archive.namelist() if name.startswith(f"{QUARANTINE_DIR}/")]
            self.assertEqual(len(names), 1)
            payload = archive.read(names[0]).decode()
        lines = payload.splitlines()
        header = lines[0].split(",")
        source_idx = header.index("source_meter_id")
        rewritten = [lines[0]]
        for line in lines[1:]:
            cells = line.split(",")
            cells[source_idx] = "PQ-OTHER-1"
            rewritten.append(",".join(cells))
        raw = rewrite_archive(raw, replace={names[0]: ("\n".join(rewritten) + "\n").encode()})
        Invoice.objects.filter(zev=zev).delete()
        zev.delete()
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        copy = Zev.objects.get(pk=result["zev_id"])
        held = QuarantinedReading.objects.get(metering_point__zev=copy)
        self.assertEqual(held.metering_point.meter_id, "PQ-CONS-1")
        self.assertEqual(held.source_meter_id, "PQ-OTHER-1")


class SelectionParityTransferTests(TestCase):
    """Stale/new/equal-Creation deliveries select identically after restore."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("sel_owner", UserRole.USER)
        cls.importer = make_user("sel_importer", UserRole.ADMIN)

    def _delivery(self, zev, values, *, creation, status="9", reason="E88", delivery_id, doc="SEL-BLK", meter=SEL_CONS_ID):
        obs = "".join(
            f"<rsm:Observation><rsm:Position><rsm:Sequence>{seq}</rsm:Sequence></rsm:Position>"
            f"<rsm:Volume>{value}</rsm:Volume></rsm:Observation>"
            for seq, value in zip(range(1, 5), values)
        )
        reason_xml = SEL_C38 if reason == "C38" else '<rsm:ebIXCode>E88</rsm:ebIXCode>'
        content = build_e66(
            [build_block(meter, obs, doc=doc)],
            status=status, creation=creation, delivery_id=delivery_id, reason_xml=reason_xml,
        )
        return import_sdatch(_sdat_file(content), zev, self.owner)

    def test_replay_new_stale_and_conflict_match_before_and_after_restore(self):
        zev = create_managed_zev(name="Sel ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="SL")
        MeteringPoint.objects.create(zev=zev, meter_id=SEL_CONS_ID, meter_type=MeteringPointType.CONSUMPTION)
        base = self._delivery(zev, ["101", "102", "103", "104"], creation="2025-06-04T10:00:00Z", delivery_id="SEL-D0")
        self.assertEqual(base.result_status, "accepted")
        held_base = self._delivery(zev, ["50", "51", "52", "53"], creation="2025-06-05T10:00:00Z",
                                   reason="C38", delivery_id="SEL-H0", doc="SEL-H0-BLK")
        self.assertEqual(held_base.result_status, "held")

        before = self._delivery(zev, ["101", "102", "103", "104"], creation="2025-06-04T10:00:00Z", delivery_id="SEL-D0R")
        self.assertEqual(before.result_status, "unchanged")
        before_held = self._delivery(zev, ["50", "51", "52", "53"], creation="2025-06-05T10:00:00Z",
                                     reason="C38", delivery_id="SEL-H0R", doc="SEL-H0-BLK")
        self.assertEqual(before_held.result_status, "unchanged")

        result = import_archive(io.BytesIO(export_and_clear(zev)), owner=self.importer)
        copy = Zev.objects.get(pk=result["zev_id"])

        after = self._delivery(copy, ["101", "102", "103", "104"], creation="2025-06-04T10:00:00Z", delivery_id="SEL-D0R2")
        self.assertEqual(after.result_status, before.result_status)
        self.assertEqual(after.result_counts["duplicate"], before.result_counts["duplicate"])
        self.assertEqual(after.reading_changes, [])
        after_held = self._delivery(copy, ["50", "51", "52", "53"], creation="2025-06-05T10:00:00Z",
                                    reason="C38", delivery_id="SEL-H0R2", doc="SEL-H0-BLK")
        self.assertEqual(after_held.result_status, before_held.result_status)
        self.assertEqual(after_held.result_counts["duplicate"], before_held.result_counts["duplicate"])

        held_update = self._delivery(copy, ["60", "61", "62", "63"], creation="2025-06-07T10:00:00Z",
                                     reason="C38", status="5", delivery_id="SEL-H1", doc="SEL-H1-BLK")
        self.assertEqual(held_update.result_status, "held")
        self.assertEqual(held_update.result_counts["quarantine_overwritten"], 4)

        newer = self._delivery(copy, ["201", "202", "203", "204"], creation="2025-06-06T10:00:00Z",
                               status="5", delivery_id="SEL-D1", doc="SEL-D1-BLK")
        self.assertEqual(newer.result_status, "accepted")
        self.assertEqual(newer.result_counts["overwritten"], 4)
        self.assertEqual(newer.result_counts["promoted"], 0)
        held_kept = list(QuarantinedReading.objects.filter(metering_point__zev=copy).order_by("timestamp").values_list("energy_kwh", flat=True))
        self.assertEqual(held_kept, [Decimal("60"), Decimal("61"), Decimal("62"), Decimal("63")])

        conflict = self._delivery(copy, ["301", "302", "303", "304"], creation="2025-06-06T10:00:00Z",
                                  status="5", delivery_id="SEL-D1X", doc="SEL-D1X-BLK")
        self.assertEqual(conflict.result_status, "rejected")
        self.assertTrue(any(issue["code"] == "equal_creation_conflict" for issue in conflict.issues))
        kept = list(MeterReading.objects.filter(metering_point__zev=copy).order_by("timestamp").values_list("energy_kwh", flat=True))
        self.assertEqual(kept, [Decimal("201"), Decimal("202"), Decimal("203"), Decimal("204")])

        stale = self._delivery(copy, ["1", "2", "3", "4"], creation="2025-06-02T10:00:00Z",
                               status="5", delivery_id="SEL-STALE", doc="SEL-STALE-BLK")
        self.assertEqual(stale.result_counts["stale"], 4)
        kept = list(MeterReading.objects.filter(metering_point__zev=copy).order_by("timestamp").values_list("energy_kwh", flat=True))
        self.assertEqual(kept, [Decimal("201"), Decimal("202"), Decimal("203"), Decimal("204")])


class LegacyArchiveTransferTests(TestCase):
    """Format 7 archives restore with documented defaults and no held rows."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("leg_owner", UserRole.USER)
        cls.importer = make_user("leg_importer", UserRole.ADMIN)

    def _downgrade_to_v7(self, raw):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
            names = archive.namelist()
            replace = {}
            for name in names:
                if name.startswith("readings/"):
                    lines = archive.read(name).decode().splitlines()
                    replace[name] = ("\n".join(",".join(line.split(",")[:8]) for line in lines) + "\n").encode()
            manifest["format_version"] = 7
            manifest["counts"].pop("quarantined_readings", None)
            replace[MANIFEST_NAME] = manifest
            drop = tuple(name for name in names if name.startswith(f"{QUARANTINE_DIR}/"))
        return rewrite_archive(raw, replace=replace, drop=drop)

    def test_v7_archive_restores_billable_with_defaults_and_no_held_rows(self):
        zev = create_managed_zev(name="Leg ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="LG")
        point = MeteringPoint.objects.create(
            zev=zev, meter_id="LEG-CONS-1", secondary_meter_id=SEL_ALIAS_ID,
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeterReading.objects.create(
            metering_point=point, timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.2500"), direction="in", resolution="15min",
            import_source="sdatch", source_creation=datetime.fromisoformat(SEL_CREATION),
            source_document_id="LEG-BLK",
        )
        QuarantinedReading.objects.create(
            metering_point=point, timestamp=datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("9.5000"), direction="in", resolution="15min",
            business_reason="C38", condition="21",
        )
        raw = self._downgrade_to_v7(export_and_clear(zev))
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        copy = Zev.objects.get(pk=result["zev_id"])
        reading = MeterReading.objects.get(metering_point__zev=copy)
        self.assertEqual(reading.energy_kwh, Decimal("1.2500"))
        self.assertEqual(reading.source_creation, datetime.fromisoformat(SEL_CREATION))
        self.assertEqual(reading.source_document_id, "LEG-BLK")
        self.assertEqual(reading.source_delivery_id, "")
        self.assertEqual(reading.business_reason, "")
        self.assertEqual(reading.condition, "")
        self.assertEqual(QuarantinedReading.objects.filter(metering_point__zev=copy).count(), 0)
        self.assertEqual(copy.metering_points.get().secondary_meter_id, SEL_ALIAS_ID)

    def test_unknown_format_version_is_rejected(self):
        zev = create_managed_zev(name="LegV ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="LV")
        raw = export_to_bytes(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
        manifest["format_version"] = 99
        raw = rewrite_archive(raw, replace={MANIFEST_NAME: manifest})
        with self.assertRaises(ArchiveError):
            import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertFalse(Zev.objects.filter(name="LegV ZEV").exclude(pk=zev.pk).exists())


class UnsafeArchiveTransferTests(TestCase):
    """Malformed rows and cross-tenant identities fail safe with nothing created."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("unsafe_owner", UserRole.USER)
        cls.importer = make_user("unsafe_importer", UserRole.ADMIN)

    def test_malformed_reading_timestamp_fails_safe(self):
        zev = create_managed_zev(name="Unsafe ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="US")
        point = MeteringPoint.objects.create(zev=zev, meter_id="US-CONS-1", meter_type=MeteringPointType.CONSUMPTION)
        MeterReading.objects.create(
            metering_point=point, timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.2500"), direction="in",
        )
        raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = [name for name in archive.namelist() if name.startswith("readings/")]
            payload = archive.read(names[0]).decode()
        lines = payload.splitlines()
        bad = lines[1].split(",")
        bad[1] = "not-a-timestamp"
        raw = rewrite_archive(raw, replace={names[0]: ("\n".join([lines[0], ",".join(bad)]) + "\n").encode()})
        before = Zev.objects.count()
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertEqual(Zev.objects.count(), before)

    def test_colliding_alias_is_rejected_and_nothing_is_created(self):
        zev = create_managed_zev(name="Alias ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="AX")
        MeteringPoint.objects.create(zev=zev, meter_id="AX-CONS-1", meter_type=MeteringPointType.CONSUMPTION)
        MeteringPoint.objects.create(zev=zev, meter_id="AX-CONS-2", meter_type=MeteringPointType.CONSUMPTION)
        raw = export_to_bytes(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            points = json.loads(archive.read("metering_points.json"))
        points[1]["secondary_meter_id"] = "AX-CONS-1"
        raw = rewrite_archive(raw, replace={"metering_points.json": points})
        before = Zev.objects.count()
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertEqual(Zev.objects.count(), before)

    def test_archive_alias_taken_by_another_community_is_rejected(self):
        live = create_managed_zev(name="Live ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="LZ")
        MeteringPoint.objects.create(zev=live, meter_id="LZ-CONS-1", meter_type=MeteringPointType.CONSUMPTION)
        zev = create_managed_zev(name="AliasLive ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="AL")
        MeteringPoint.objects.create(zev=zev, meter_id="AL-CONS-1",
                                     meter_type=MeteringPointType.CONSUMPTION)
        raw = export_to_bytes(zev)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            points = json.loads(archive.read("metering_points.json"))
        points[0]["secondary_meter_id"] = "LZ-CONS-1"
        raw = rewrite_archive(raw, replace={"metering_points.json": points})
        before = Zev.objects.count()
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertEqual(Zev.objects.count(), before)
