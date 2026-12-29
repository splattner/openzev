"""The archive contract: format version, sections, and their dependencies.

Everything about *what an archive looks like* lives here so the export and the
import agree by construction rather than by convention.

The field lists are written out by hand rather than derived from the API
serializers on purpose. An archive is a file format with a version number — a
field added to ``ParticipantSerializer`` for the UI must not silently change
what a v1 archive contains, and a field removed from the API must not silently
break every archive already sitting on someone's disk.
"""

# Version 22 identifies the source of each supplementary reading. A meter's
# current history source need not be the one that supplied its older readings.
# Version 21 carries demand tariffs, operator statements and historical invoice evidence.
# Version 20 carries physical grid meter identities, profiles and all revisions.
# Version 19 carries the payments of imported bank files. Without them, a bank
# file imported again after a move would book the same money twice.
# Version 18 carries the price cap of a fixed-share local tariff.
# Version 17 carries its other pricing fields and the sale direction of invoice lines.
# Version 16 preserves structured payment references and creditor settings.
# Version 15 carries the anonymisation marker and one-off charge revisions.
# Older importers must reject it to keep archived participants from being
# linked to accounts with access to old PDFs.
# Version 14 records the operator's agreement to distribute a common feed-in premium.
# Version 13 adds a feed-in tariff's role (base remuneration or add-on).
# Version 12 preserves feed-in premium tariffs and both source links.
# Version 11 adds the delivered_documents section: the participant document
# inbox (ADR 0045), rows and files. Version 10 preserves invoice reading-impact
# evidence and resolution state.
# Bumped whenever the archive layout changes in a way an older importer cannot
# read. Version 9 carries the SDAT-CH replace provenance and held
# observations: readings rows gain the delivery-identity, quality and
# observed-meter columns, and quarantined rows travel in ``quarantine/``.
# Older importers reject version 9 outright rather than restoring it without
# that state. Version 8 adds the charges section (#924): one-off costs passed
# on to participants. Version 7 adds the opt-in supplementary_data section (a participant's
# own energy data sources and readings, never their credentials). Version 6 carries the ZEV's buildings (#890): metering points and
# landowner roles point at one. Version 5 carries the ZEV's parties and their dated roles (#761):
# participants point at a party instead of carrying its name and address.
# Version 4 moves the percentage of a percentage-of-energy tariff onto
# its periods. Version 3 adds the invoice_pdfs section (issued invoice
# documents, opt-in — see SECTION_INVOICE_PDFS). Version 2 adds
# enabled/empty_on_not_found source settings and frozen invoice-to-source
# provenance. Version 1 remains readable for static exports and legacy
# adapter-based dynamic descriptors. An archive naming a version that is not
# listed here is rejected outright rather than imported half-understood.
FORMAT_VERSION = 22
SUPPORTED_FORMAT_VERSIONS = frozenset(range(1, FORMAT_VERSION + 1))

MANIFEST_NAME = "manifest.json"
READINGS_DIR = "readings"
QUARANTINE_DIR = "quarantine"
SUPPLEMENTARY_READINGS_DIR = "supplementary_readings"
INVOICE_PDFS_DIR = "invoices/pdf"
DELIVERED_DOCUMENTS_DIR = "delivered_documents"

SECTION_ZEV = "zev"
SECTION_PARTICIPANTS = "participants"
SECTION_METERING_POINTS = "metering_points"
SECTION_TARIFFS = "tariffs"
SECTION_CHARGES = "charges"
SECTION_READINGS = "readings"
SECTION_SUPPLEMENTARY = "supplementary_data"
SECTION_INVOICES = "invoices"
SECTION_INVOICE_PDFS = "invoice_pdfs"
SECTION_DELIVERED_DOCUMENTS = "delivered_documents"

# Ordered: this is also the order in which sections are written and imported,
# and ordering is a correctness constraint, not presentation. Participants must
# exist before the assignments that point at them, metering points before their
# readings, participants before the invoices billed to them, invoices before
# their PDFs.
SECTIONS = (
    SECTION_ZEV,
    SECTION_PARTICIPANTS,
    SECTION_METERING_POINTS,
    SECTION_TARIFFS,
    SECTION_CHARGES,
    SECTION_READINGS,
    SECTION_SUPPLEMENTARY,
    SECTION_INVOICES,
    SECTION_INVOICE_PDFS,
    SECTION_DELIVERED_DOCUMENTS,
)

# Sections an export only includes when asked for by name. Supplementary data is
# a participant's own 15-minute household profile, shared with the ZEV's
# managers as statistics under that participant's consent (ADR 0030), not as raw
# data, so a request that names no sections must not carry it out of the
# instance.
OPT_IN_SECTIONS = (SECTION_SUPPLEMENTARY,)

# What a section cannot be imported without. These mirror actual foreign keys,
# so the check is enforceable rather than advisory:
#
#   * assignments live inside the metering-point section and point at participants
#   * readings point at metering points
#   * invoices point at participants
#   * invoice PDFs point at invoices (by invoice_number, not a foreign key —
#     see _pdf_member_name in export.py/importer.py)
#
# Invoices deliberately do *not* depend on tariffs. ``InvoiceItem`` stores
# ``tariff_category`` as a value, not a foreign key — an invoice is a finished
# document that records what was charged, not a live reference to the tariff
# that produced it. Requiring tariffs here would block the legitimate case of
# migrating billing history without the pricing structure.
SECTION_DEPENDENCIES = {
    SECTION_ZEV: (),
    SECTION_PARTICIPANTS: (),
    SECTION_METERING_POINTS: (SECTION_PARTICIPANTS,),
    SECTION_TARIFFS: (),
    # A charge may name the participants who bear it.
    SECTION_CHARGES: (SECTION_PARTICIPANTS,),
    SECTION_READINGS: (SECTION_METERING_POINTS,),
    SECTION_SUPPLEMENTARY: (SECTION_METERING_POINTS, SECTION_PARTICIPANTS),
    SECTION_INVOICES: (SECTION_PARTICIPANTS,),
    SECTION_INVOICE_PDFS: (SECTION_INVOICES,),
    # A document is addressed to a participant. It does not need the invoices
    # section: an invoice document holds its own bytes, and the link to the
    # invoice row is made only when that section travels too.
    SECTION_DELIVERED_DOCUMENTS: (SECTION_PARTICIPANTS,),
}

# The file each section occupies inside the archive. ``readings`` is absent
# because it is a directory of CSVs, not a single JSON document.
SECTION_FILES = {
    SECTION_ZEV: "zev.json",
    SECTION_PARTICIPANTS: "participants.json",
    SECTION_METERING_POINTS: "metering_points.json",
    SECTION_TARIFFS: "tariffs.json",
    SECTION_CHARGES: "charges.json",
    SECTION_INVOICES: "invoices.json",
    SECTION_SUPPLEMENTARY: "supplementary_sources.json",
    SECTION_DELIVERED_DOCUMENTS: "delivered_documents.json",
}

# Format 5: the participants section is three files. Parties come first (a
# participant and a role point at one), and a party travels whether or not it
# is a participant (an outside representative, a landowner).
PARTIES_FILE = "parties.json"
PARTY_ROLES_FILE = "party_roles.json"

# Format 6: the buildings of the ZEV travel with the metering-point section.
BUILDINGS_FILE = "buildings.json"

# Format 19: the payments of imported bank files travel with the invoices they paid.
BANK_TRANSACTIONS_FILE = "bank_transactions.json"

BOUNDARY_CONFIG_FILE = "boundary_config.json"
BOUNDARY_READINGS_FILE = "boundary_readings.csv"
BOUNDARY_COUNTS = ("boundary_meters", "boundary_profiles", "boundary_readings")
BOUNDARY_READING_CSV_COLUMNS = (
    "meter_id", "timestamp", "import_kwh", "export_kwh", "quality", "batch_id", "filename", "created_at", "current",
)
# Use the section label for a file-specific error, including files kept in directories.
MEMBER_SECTIONS = {
    **{filename: section for section, filename in SECTION_FILES.items()},
    PARTIES_FILE: SECTION_PARTICIPANTS,
    PARTY_ROLES_FILE: SECTION_PARTICIPANTS,
    BUILDINGS_FILE: SECTION_METERING_POINTS,
    BANK_TRANSACTIONS_FILE: SECTION_INVOICES,
    BOUNDARY_CONFIG_FILE: SECTION_READINGS,
    BOUNDARY_READINGS_FILE: SECTION_READINGS,
    READINGS_DIR: SECTION_READINGS,
    QUARANTINE_DIR: SECTION_READINGS,
    SUPPLEMENTARY_READINGS_DIR: SECTION_SUPPLEMENTARY,
    INVOICE_PDFS_DIR: SECTION_INVOICE_PDFS,
    DELIVERED_DOCUMENTS_DIR: SECTION_DELIVERED_DOCUMENTS,
}

# Manifest counts that belong to a section without being one.
SUBCOUNT_SECTIONS = {
    "assignments": SECTION_METERING_POINTS,
    "parties": SECTION_PARTICIPANTS,
    "party_roles": SECTION_PARTICIPANTS,
    "buildings": SECTION_METERING_POINTS,
    "credits": SECTION_INVOICES,
    "credit_applications": SECTION_INVOICES,
    "bank_transactions": SECTION_INVOICES,
    "supplementary_readings": SECTION_SUPPLEMENTARY,
    "quarantined_readings": SECTION_READINGS,
    **dict.fromkeys(BOUNDARY_COUNTS, SECTION_READINGS),
}

# ── Field lists ────────────────────────────────────────────────────────────
#
# No account reference travels (``user`` is absent from PARTICIPANT_FIELDS by
# design): importing an archive can never grant anybody access to anything. The
# importing account becomes the ZEV's manager and participants arrive unlinked,
# to be connected by hand. (Archives written while ``Zev.owner`` existed never
# carried it either.)
#
# ``participant_invoice_access`` is absent for the same reason. It serves
# invoice data to anyone holding a link, so letting it ride in on an archive
# would be an import granting access — the one thing the rule above forbids.
# It arrives off, and an operator turns it on for the instance they run.
#
# ``disabled_at``/``disabled_by``/``disabled_reason`` are absent for two
# reasons at once: ``disabled_by`` is an account reference (the rule above),
# and an import always creates a new, active ZEV — carrying disabled state
# across would hand the new owner a community that is inert on arrival for a
# reason that happened to a different ZEV on a different instance.

ZEV_FIELDS = (
    "name",
    "start_date",
    "zev_type",
    "postal_code",
    "grid_operator",
    "grid_operator_elcom_id",
    "tariff_source_url",
    "grid_connection_point",
    "billing_interval",
    "invoice_prefix",
    "invoice_counter",
    # Optional (#388): an older archive keeps the defaults.
    "credit_note_prefix",
    "credit_note_counter",
    "contract_counter",
    "invoice_language",
    "payment_term_days",
    "bank_iban",
    "qr_creditor_number",
    "scor_enabled",
    "bank_name",
    "vat_mode",
    "vat_number",
    # Optional: an older archive keeps the default (no rounding).
    "invoice_rounding",
    "itemize_tariff_bands",
    "notes",
    "email_subject_template",
    "email_body_template",
    "local_tariff_notes",
    "additional_contract_notes",
    # Optional: an older archive has none.
    "tariff_overview_note",
)

# A person or organisation of the ZEV (ADR 0028), with an archive ``id`` that
# participants and roles point at.
PARTY_FIELDS = (
    "kind",
    "title",
    "first_name",
    "last_name",
    "organisation_name",
    "name_addition",
    "email",
    "phone",
    "address_line1",
    "address_line2",
    "postal_code",
    "city",
    "notes",
)

# A party's dated role in the ZEV, with the archive ``party_id`` it belongs to.
PARTY_ROLE_FIELDS = (
    "role",
    "valid_from",
    "valid_to",
)

# A building of the ZEV (format 6), with an archive ``id`` that metering points
# and landowner roles point at.
BUILDING_FIELDS = (
    "name",
    "address_line1",
    "address_line2",
    "postal_code",
    "city",
    "egid",
    "notes",
    # The plant's location for the production forecast; absent in older archives.
    "latitude",
    "longitude",
)

# A roof plane of a producing metering point, nested under it as ``pv_planes`` (SPEC-2026-live-energy-data §4.3).
# Absent in older archives.
PV_PLANE_FIELDS = (
    "label",
    "peak_power_kwp",
    "tilt_deg",
    "azimuth_deg",
)

# A participant from format 5 on: the billing relationship, plus the archive
# ``party_id`` of its party.
PARTICIPANT_FIELDS = (
    "anonymized_at",
    "valid_from",
    "valid_to",
    "notes",
    "allocation_weight",
)

# A participant in formats 1–4, which carried its party's name, contact and
# address flat. ``kind``, ``organisation_name`` and ``name_addition`` are
# optional (format 4 from #761 on): older archives import everyone as a person.
LEGACY_PARTICIPANT_FIELDS = (
    "kind",
    "organisation_name",
    "name_addition",
    "title",
    "first_name",
    "last_name",
    "email",
    "phone",
    "address_line1",
    "address_line2",
    "postal_code",
    "city",
    "valid_from",
    "valid_to",
    "notes",
    "allocation_weight",
)

METERING_POINT_FIELDS = (
    "meter_id",
    "secondary_meter_id",
    "meter_type",
    "is_active",
    "location_description",
    "has_behind_meter_generation",
)

# A supplementary energy data source (format 7), pointing at its metering point
# by ``meter_id`` and at its participant by the archive ``participant_id``.
#
# No credential or push token travels, and neither does anything that describes
# a live connection: ``enabled``, ``status``, ``last_*`` and ``reconciliation``
# belong to the instance that held the connection. An imported source arrives
# disconnected, and its participant connects again (a new key, or a new push
# token) on the instance that now holds the data. ``created_by`` is an account
# reference, and accounts never travel.
#
# The capability fields (``target``, ``held_by``, ``provides_*``) travel too; an archive without
# them (older format-7+ exports) means a participant-held, history-only source on a metering
# point. A participant-held source has ``participant_id``, a ZEV-held one ``null``; the grid
# connection point has ``meter_id`` ``null``. ``zev`` is ownership and ``live_last_seen_at``
# describes a live connection, so neither travels.
SUPPLEMENTARY_SOURCE_FIELDS = (
    "target",
    "held_by",
    "provides_history",
    "provides_live",
    "provides_forecast",
    "provider",
    "label",
    "external_id",
    "consented_at",
    "covers_from",
    "synced_through",
)

# One CSV per meter. Through version 21 only its current history source
# contributed rows, so the meter alone identified their source.
SUPPLEMENTARY_READING_PROVIDERS = ("push", "solar_manager")
LEGACY_SUPPLEMENTARY_READING_CSV_COLUMNS = (
    "meter_id",
    "timestamp",
    "consumption_kwh",
    "production_kwh",
    "import_kwh",
    "export_kwh",
)
SUPPLEMENTARY_READING_CSV_COLUMNS = (*LEGACY_SUPPLEMENTARY_READING_CSV_COLUMNS, "source_id")

ASSIGNMENT_FIELDS = (
    "valid_from",
    "valid_to",
    "allocation_mode",
)

# A one-off charge (#924). The participants who bear it travel as archive
# participant ids (``participant_ids``), not as a field.
CHARGE_FIELDS = (
    "billing_revision",
    "description",
    "amount_chf",
    "charge_date",
    "allocation",
    "split_key",
    "vat_treatment",
)

TARIFF_FIELDS = (
    "name",
    "category",
    "billing_mode",
    "energy_type",
    "fixed_price_chf",
    "price_chf_per_kw",
    "published_power",
    "demand_months",
    "feed_in_pricing_mode",
    "feed_in_role",
    "producer_share_percent",
    "include_feed_in_add_ons",
    "local_zero_floor",
    "grid_price_cap_percent",
    "feed_in_settlement_confirmed",
    "minimum_price_chf_per_kwh",
    "split_key",
    "valid_from",
    "valid_to",
    "notes",
    "source_component",
    "source_series_name",
)

# A dynamic tariff's price comes from a globally shared source row rather than
# from its own periods, so the link cannot travel as the FK's surrogate id: that
# id means nothing on the instance importing it. What travels instead is the
# source's natural key — endpoint, API version, component and product — enough
# for the importer to find or recreate the same source there.
#
# The price *points* deliberately do not travel. They are a global series
# measured in tens of thousands of rows per year, not part of one community's
# data, and the importing instance can fetch them itself. Invoices already
# issued are unaffected: an ``InvoiceItem`` records what was charged as values,
# not as a live reference to the price that produced it.
DYNAMIC_SOURCE_FIELDS = (
    "label",
    "url",
    "api_version",
    "request_mode",
    "query_tariff_type",
    "supports_range",
    "empty_on_not_found",
    "enabled",
    "tariff_type",
    "tariff_name",
)

TARIFF_PERIOD_FIELDS = (
    "period_type",
    "price_chf_per_kwh",
    "percentage",
    "time_from",
    "time_to",
    "weekdays",
    "months",
    "label",
)

# ``pdf_file``/``pdf_status`` are absent from this field list regardless: the
# document travels, when it travels at all, through the separate opt-in
# ``invoice_pdfs`` section (SECTION_INVOICE_PDFS) as raw bytes keyed by
# ``invoice_number``, not as fields on this JSON record. Without that section
# selected, an imported invoice reports "not generated" and gets a document
# when one is next rendered on the new instance — a regenerated PDF uses
# today's template, which is why retaining the original bytes needed its own
# section rather than just letting the next render stand in for it.
INVOICE_FIELDS = (
    "payment_iban",
    "payment_reference",
    "reference_type",
    "invoice_number",
    "period_start",
    "period_end",
    "status",
    "total_local_kwh",
    "total_grid_kwh",
    "total_feed_in_kwh",
    "total_local_sold_kwh",
    "local_sale_chf",
    "local_sale_feed_in_chf",
    "subtotal_chf",
    "vat_rate",
    "vat_base_chf",
    # Optional (#924): the pass-through charges inside the subtotal.
    "pass_through_chf",
    "vat_chf",
    "embedded_vat_chf",
    # Optional: the 5-Rappen rounding inside the total and of the amount due
    # after credit; an older archive has none.
    "rounding_chf",
    "total_chf",
    # Optional (#388): the credit applied; an older archive has none.
    "credit_applied_chf",
    "due_rounding_chf",
    "sent_at",
    # Optional (#388): an archive written before it existed infers it on
    # import from status and ``sent_at``.
    "approved_at",
    # Optional: an older archive's is worked out from ``due_date`` on import.
    "invoice_date",
    "due_date",
    "notes",
    # The issuer/recipient copy (#761). Optional: an archive written before
    # it existed imports without it, and the copy is built at the next render.
    "issuer",
    "recipient",
)

# Nested under each invoice as ``payments`` (#388). Optional: an older
# archive's paid invoice imports with one payment for its total.
PAYMENT_FIELDS = (
    "amount_chf",
    "paid_on",
    "note",
    "source",
)

# A payment from a bank file (format 19), with an archive ``id`` that the
# payments booked from it point at (``bank_transaction_id``).
BANK_TRANSACTION_FIELDS = (
    "dedupe_key",
    "transferred_total_chf",
    "transferred_local_chf",
    "created_at",
    "account",
    "amount",
    "currency",
    "is_reversal",
    "is_entry_total",
    "has_transaction_id",
    "booked_on",
    "value_date",
    "reference",
    "debtor_name",
    "remittance",
    "status",
    "reason",
    "note",
)

# Nested under each invoice as ``credits`` (#388), the credit notes issued for
# it. Optional: an older archive has none. The PDF bytes travel in the
# ``invoice_pdfs`` section, keyed by ``credit_number``.
CREDIT_FIELDS = (
    "credit_number",
    "kind",
    "reason",
    "amount_chf",
    "vat_mode",
    "vat_rate",
    "vat_chf",
    "embedded_vat_chf",
    # Optional: the 5-Rappen rounding inside ``amount_chf``.
    "rounding_chf",
    # Optional: an archive from before refunds imports a credit nobody paid out.
    "refunded_chf",
    "refunded_on",
    "refund_note",
    "issuer",
    "recipient",
    "created_at",
)

# Nested under the invoice that used the credit as ``credit_applications``
# (#388), next to the ``credit_number`` that names the credit. The credit may
# sit under another invoice, so these are imported once every credit exists.
# Optional: an older archive has none.
CREDIT_APPLICATION_FIELDS = (
    "amount_chf",
    "released_at",
    "created_at",
)

INVOICE_ITEM_FIELDS = (
    "is_local_sale",
    "charge_revision",
    "demand_evidence",
    "item_type",
    "tariff_category",
    "description",
    "quantity_kwh",
    "unit",
    "unit_price_chf",
    "total_chf",
    "sort_order",
)

# ``resolution`` and ``import_source`` extend the layout ``csv_importer`` reads.
# It maps columns by name and ignores the ones it does not know, so these files
# stay loadable through the normal metering import — but a backup that silently
# turned hourly readings into 15-minute ones would not be a backup, so the
# archive carries them and the archive's own reader restores them.
#
# ``source_creation``/``source_document_id`` are the SDAT-CH replace provenance
# (metering import and quality spec §4.2): without them a transferred ZEV would treat every pre-transfer
# reading as the oldest delivery and let the next VNB replacement overwrite
# unconditionally. Format 9 carries the full provenance set, so a restored ZEV
# keeps its freshness guards: delivery identity (``source_delivery_id``),
# quality (``business_reason``, ``condition``), product/unit and the observed
# meter identity (``source_meter_id``, stored as data, never resolved).
# Archives older than 9 carry only the first two and import with documented
# defaults (no Creation, blank identity/quality fields).
#
# Held (quarantined) observations travel in ``quarantine/`` members with the
# same columns, counted as ``quarantined_readings`` under the readings
# section; older archives hold none and import zero held rows. Only meters
# with held rows get a member (unlike readings, where every meter gets one).
#
# Format 10 adds invoice-impact state because older importers would silently
# drop it. Only additive optional fields with safe defaults need no version bump.
READING_CSV_COLUMNS = (
    "meter_id",
    "timestamp",
    "energy_kwh",
    "direction",
    "resolution",
    "import_source",
    "source_creation",
    "source_document_id",
    "source_delivery_id",
    "business_reason",
    "condition",
    "source_product",
    "source_unit",
    "source_meter_id",
)

# Held observations share the billable column layout: same provenance,
# same defaults for older archives.
QUARANTINE_CSV_COLUMNS = READING_CSV_COLUMNS

# Format 11: the participant document inbox. One record per delivered document;
# the bytes travel as ``delivered_documents/<id>.pdf``, named by the document's
# own archive id (a UUID, so there is nothing to sanitise and nothing to
# collide). Besides these fields a record carries ``id``, ``participant_id``
# (``null`` for a document whose participant was removed), ``invoice_number``
# (resolved against the invoices section, when it travels) and
# ``superseded_by_id``. Account references (``delivered_by``, ``withdrawn_by``)
# and ``batch_id`` do not travel: delivery is history, not a way to grant or
# find anybody. A contract is exported with its issued bytes and arrives as a
# document that holds its own file, because ``ContractIssue`` is not in the archive.
DELIVERED_DOCUMENT_FIELDS = (
    "kind",
    "title",
    "document_number",
    "period_start",
    "period_end",
    "file_name",
    "content_type",
    "sha256",
    "delivered_at",
    "superseded_at",
    "withdrawn_at",
)


class ArchiveError(ValueError):
    """The archive cannot be read: not a ZIP, no manifest, unknown version."""


def normalise_sections(requested, *, available=None):
    """Return ``requested`` as an ordered, de-duplicated tuple of known sections.

    Raises ``ValueError`` naming every unknown section at once, and — when
    ``available`` is given — every section that is not in the archive.
    """
    if requested is None:
        if available is not None:
            return tuple(available)
        return tuple(name for name in SECTIONS if name not in OPT_IN_SECTIONS)

    if isinstance(requested, str) or not hasattr(requested, "__iter__"):
        raise ValueError("sections must be a list of section names.")

    requested = [str(name) for name in requested]
    unknown = [name for name in requested if name not in SECTIONS]
    if unknown:
        raise ValueError(
            f"Unknown section(s): {', '.join(sorted(set(unknown)))}. "
            f"Valid sections are: {', '.join(SECTIONS)}."
        )

    if available is not None:
        missing = [name for name in requested if name not in available]
        if missing:
            raise ValueError(
                f"Section(s) not present in this archive: {', '.join(sorted(set(missing)))}."
            )

    return tuple(name for name in SECTIONS if name in set(requested))


def missing_dependencies(sections):
    """Map each selected section to the prerequisites it is missing.

    Empty when the selection is coherent. The UI is expected to grey out a
    section whose prerequisite is unselected; this is the check that makes the
    rule enforced rather than assumed.
    """
    selected = set(sections)
    return {
        section: [dep for dep in SECTION_DEPENDENCIES[section] if dep not in selected]
        for section in sections
        if any(dep not in selected for dep in SECTION_DEPENDENCIES[section])
    }


def check_dependencies(sections):
    problems = missing_dependencies(sections)
    if not problems:
        return
    detail = "; ".join(
        f"{section} requires {', '.join(deps)}" for section, deps in sorted(problems.items())
    )
    raise ValueError(f"Incomplete section selection: {detail}.")


def check_format_version(version):
    if version not in SUPPORTED_FORMAT_VERSIONS:
        raise ArchiveError(
            f"Unsupported archive format version {version!r}. "
            f"This instance reads version(s): {', '.join(str(v) for v in sorted(SUPPORTED_FORMAT_VERSIONS))}."
        )
