import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import DecimalField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce, Round
from django.utils import timezone
from zev.models import Zev, Participant, VatMode
from tariffs.models import SplitKey, TariffCategory
from .payment_reference import validate_reference


class InvoiceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"
    SENT = "sent", "Sent"
    PAID = "paid", "Paid"
    CANCELLED = "cancelled", "Cancelled"


def sent_to_participant() -> models.Q:
    """Invoices that have reached their participant (#861).

    A draft is the operator's working state and an approved invoice is final
    but not yet delivered; neither is the participant's to see. ``sent_at`` is
    the delivery fact (``mark_invoice_sent`` and ``record_email_delivery`` stamp
    it), and a sent invoice that was cancelled afterwards stays visible as
    cancelled. The status clause covers a ``sent``/``paid`` row whose
    ``sent_at`` was never stamped, so no data migration is needed to rely on it.
    """
    return models.Q(sent_at__isnull=False) | models.Q(
        status__in=(InvoiceStatus.SENT, InvoiceStatus.PAID)
    )


def issued() -> models.Q:
    """Invoices that were ever approved (ADR 0037).

    ``approved_at`` is stamped on approval and never cleared, so it survives a
    later cancellation: an issued invoice may have left openZEV (its PDF can be
    downloaded from approval on) and is never deleted by regeneration. The
    status clause covers an approved/sent/paid row whose ``approved_at`` was
    never stamped, as ``sent_to_participant`` does for ``sent_at``.
    """
    return models.Q(approved_at__isnull=False) | models.Q(
        status__in=(InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PAID)
    )


def billed_invoices(zev, start, end, participant=None):
    """The invoices a report counts as billed in a window: issued and not
    cancelled, for one participant or (``None``) the whole ZEV. The one rule
    shared by the financial summary, the annual statement and the annual
    report, so they agree on a participant's year."""
    invoices = Invoice.objects.filter(
        issued(), zev=zev, period_start__gte=start, period_end__lte=end,
    ).exclude(status=InvoiceStatus.CANCELLED)
    if participant is not None:
        invoices = invoices.filter(participant=participant)
    return invoices


class InvoicePdfStatus(models.TextChoices):
    """Where the invoice's document is, as distinct from the invoice's own status.

    Rendering happens off the request, so ``pdf_file`` being empty answers
    "is there a document" but not "is one coming". Without that second answer a
    queued render and a failed one look identical, and the UI can only offer a
    timeout. Shaped after ``EmailLog.Status``, which solved the same problem for
    the other artifact an invoice produces asynchronously.
    """

    NONE = "none", "Not generated"
    PENDING = "pending", "Generating"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


class Invoice(models.Model):
    """A billing document for one participant for one period."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Unique per ZEV, not globally — see the Meta constraint below.
    invoice_number = models.CharField(max_length=50)
    # Structured Swiss QR slips use a 21-character CH/LI account.
    payment_iban = models.CharField(max_length=21, blank=True, editable=False)
    payment_reference = models.CharField(max_length=27, blank=True, editable=False)
    reference_type = models.CharField(
        max_length=4, choices=[("NON", "NON"), ("QRR", "QRR"), ("SCOR", "SCOR")],
        default="NON", editable=False,
    )
    zev = models.ForeignKey(Zev, on_delete=models.PROTECT, related_name="invoices")
    participant = models.ForeignKey(Participant, on_delete=models.PROTECT, related_name="invoices")
    period_start = models.DateField()
    period_end = models.DateField()
    status = models.CharField(max_length=20, choices=InvoiceStatus.choices, default=InvoiceStatus.DRAFT)
    # Totals (computed by engine)
    total_local_kwh = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    total_grid_kwh = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    total_feed_in_kwh = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    # The producer's local sales, for the annual report's uplift (what selling
    # inside the ZEV earned over feeding the grid). ``total_local_sold_kwh`` is
    # the energy sold locally and ``local_sale_chf`` what the ZEV credited for
    # it (positive). ``local_sale_feed_in_chf`` is what those same kWh would
    # have earned at the feed-in tariff, interval by interval; null when that
    # cannot be priced (no feed-in tariff, or a gap in a fetched series) and on
    # invoices issued before the feature existed.
    total_local_sold_kwh = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    local_sale_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    local_sale_feed_in_chf = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    subtotal_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0)
    # Registered VAT base after local credits, feed-in and pass-through expenses.
    # Null in other modes and on invoices predating this field.
    vat_base_chf = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    # The pass-through charges (#924) inside ``subtotal_chf``, which stay out of
    # ``vat_base_chf`` and are listed apart from the VAT on the invoice.
    pass_through_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    vat_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Non-recoverable VAT already contained in the line totals, for a ZEV on
    # VatMode.INCLUSIVE. Not charged and not shown on the participant invoice
    # (a non-registered issuer must not show a VAT figure); recorded for the
    # operator's own bookkeeping and the annual statement. Null for the other
    # VAT modes and for invoices issued before the feature existed.
    embedded_vat_chf = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    # Rounding of the payable figures to 5 Rappen (``Zev.invoice_rounding``).
    # ``rounding_chf`` is what was added to ``subtotal_chf + vat_chf`` to reach
    # ``total_chf``; it is outside the VAT base. ``due_rounding_chf`` is what was
    # added to ``total_chf - credit_applied_chf`` to reach the amount due. Both
    # are frozen as issued, so changing the ZEV setting later changes nothing
    # already generated. Zero when the ZEV does not round.
    rounding_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    due_rounding_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Open credit notes set against this invoice at generation, after VAT (#388).
    # Frozen as issued: releasing the applications on a cancellation leaves it,
    # so a cancelled invoice keeps showing what it said. The amount due is
    # derived (``amount_due_chf``), never stored, because many code paths write
    # ``total_chf`` directly and a second column would drift.
    credit_applied_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Document
    pdf_file = models.FileField(upload_to="invoices/pdf/", blank=True, null=True)
    # Set to READY inside the same conditional UPDATE that stores the file, so
    # the status can never claim a document the row does not have.
    pdf_status = models.CharField(
        max_length=20,
        choices=InvoicePdfStatus.choices,
        default=InvoicePdfStatus.NONE,
    )
    # While pending: when the render counts as lost (invoices.job_recovery).
    # Queueing sets it and the worker keeps moving it. Meaningless otherwise.
    pdf_pending_until = models.DateTimeField(null=True, blank=True, editable=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    # Stamped on approval and never cleared, not even on cancellation: from
    # here on the invoice counts as issued and is never deleted (ADR 0037).
    approved_at = models.DateTimeField(null=True, blank=True)
    # Printed on the invoice; the payment term counts from it. Both dates are
    # provisional on a draft and set for good on approval.
    invoice_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    # Who the invoice is from and to, copied like the amounts are: refreshed
    # while a draft, frozen from approval on (invoices.document_parties, #761).
    issuer = models.JSONField(default=dict, blank=True)
    recipient = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-period_end", "participant", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["zev", "payment_reference"], condition=~models.Q(payment_reference=""),
                name="unique_payment_reference_per_zev",
            ),
            models.UniqueConstraint(
                fields=["payment_iban", "payment_reference"], condition=~models.Q(payment_reference=""),
                name="unique_reference_per_creditor_account",
                violation_error_code="duplicate_payment_reference",
                violation_error_message="An invoice already uses this payment reference on this creditor account.",
            ),
            # Numbering is per-ZEV: each community counts its invoices from 1,
            # so the number only needs to be unique within the ZEV.
            models.UniqueConstraint(
                fields=["zev", "invoice_number"],
                name="unique_invoice_number_per_zev",
            ),
        ]

    def clean(self):
        validate_reference(self.reference_type, self.payment_reference, self.payment_iban)
        if self.payment_reference and (
            not isinstance(self.issuer, dict) or self.issuer.get("iban") != self.payment_iban
        ):
            raise ValidationError({"payment_iban": "The creditor account must match the invoice issuer copy."})

    def __str__(self):
        return f"Invoice {self.invoice_number} - {self.participant.full_name} ({self.period_start} – {self.period_end})"

    @property
    def amount_due_chf(self):
        """What the participant is asked to pay: the total less the credit
        applied, never below zero, plus the rounding of that difference
        (``due_rounding_chf``, zero unless the ZEV rounds). A payout
        (total <= 0) is not reduced."""
        if self.total_chf > 0:
            return max(self.total_chf - self.credit_applied_chf, Decimal("0")) + self.due_rounding_chf
        return self.total_chf


class Payment(models.Model):
    """Money received for an invoice (#388).

    The invoice is ``paid`` once its payments cover the amount due; a payment
    short of that leaves it ``sent`` and partly paid. ``amount_chf`` carries
    the sign of the invoice: a producer payout (negative total) is paid with
    one negative payment.
    """

    class Source(models.TextChoices):
        MANUAL = "manual", "Recorded payment"
        MARK_PAID = "mark_paid", "Marked as paid"
        BACKFILL = "backfill", "Backfilled"
        BANK_FILE = "bank_file", "Matched from a bank file"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # CASCADE so the ZEV purge still works; the API refuses to delete or
    # cancel an invoice that has payments.
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount_chf = models.DecimalField(max_digits=10, decimal_places=2)
    paid_on = models.DateField()
    note = models.CharField(max_length=500, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    paid_notice_pending = models.BooleanField(default=False, db_default=False, editable=False)
    # The bank credit this payment was booked from. One credit can fund several payments.
    bank_transaction = models.ForeignKey(
        "BankTransaction", on_delete=models.SET_NULL, null=True, blank=True, related_name="payments",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_on", "created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(amount_chf=0), name="payment_amount_not_zero"
            ),
        ]

    def __str__(self):
        return f"Payment {self.amount_chf} CHF on {self.paid_on} for {self.invoice_id}"


class CreditKind(models.TextChoices):
    REVERSAL = "reversal", "Full reversal"
    ADJUSTMENT = "adjustment", "Partial credit"


class CreditStatus(models.TextChoices):
    OPEN = "open", "Open"
    USED = "used", "Used"
    REFUNDED = "refunded", "Refunded"


def credit_status(remaining: Decimal, refunded: Decimal) -> str:
    """The derived state of a credit: money left, used up, or paid out."""
    if remaining > 0:
        return CreditStatus.OPEN
    return CreditStatus.REFUNDED if refunded > 0 else CreditStatus.USED


class CreditQuerySet(models.QuerySet):
    def with_balance(self):
        """Annotate ``remaining_chf`` = amount - active applications - refunded.

        A correlated subquery rather than a join + Sum, so rows don't multiply
        and the queryset stays safe to combine with other joins.
        """
        applied = (
            CreditApplication.objects.filter(credit=OuterRef("pk"), released_at__isnull=True)
            .order_by()
            .values("credit")
            .annotate(total=Sum("amount_chf"))
            .values("total")
        )
        money = DecimalField(max_digits=10, decimal_places=2)
        # SQLite uses floating point for the subtraction. A fraction of a
        # centime must not leave a settled credit open and block contact removal.
        return self.annotate(
            remaining_chf=Round(
                models.F("amount_chf")
                - Coalesce(Subquery(applied, output_field=money), Decimal("0"), output_field=money)
                - models.F("refunded_chf"),
                precision=2,
            )
        )

    def with_status(self, status: str):
        """Filter by the derived status (``open``, ``used`` or ``refunded``)."""
        queryset = self.with_balance()
        if status == CreditStatus.OPEN:
            return queryset.filter(remaining_chf__gt=0)
        queryset = queryset.filter(remaining_chf__lte=0)
        if status == CreditStatus.REFUNDED:
            return queryset.filter(refunded_chf__gt=0)
        return queryset.filter(refunded_chf__lte=0)


class Credit(models.Model):
    """A credit note (Gutschrift): money owed back for an invoice (#388).

    A reversal credits what was received for an invoice and cancels it; an
    adjustment corrects an overcharge and leaves the invoice in place. The
    document is frozen at issue: ``issuer``/``recipient`` are copies of the
    invoice's, and the VAT figures are worked out once from the source
    invoice's own VAT mode, never from the ZEV's current one.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    credit_number = models.CharField(max_length=50)
    # PROTECT like Invoice.zev; ``zev/purge.py`` deletes credits first.
    zev = models.ForeignKey(Zev, on_delete=models.PROTECT, related_name="credits")
    participant = models.ForeignKey(Participant, on_delete=models.PROTECT, related_name="credits")
    kind = models.CharField(max_length=20, choices=CreditKind.choices)
    # Corrections require a source invoice. The schema allows future standalone credits.
    source_invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, null=True, blank=True, related_name="credits"
    )
    reason = models.TextField()
    # Gross, including ``rounding_chf``.
    amount_chf = models.DecimalField(max_digits=10, decimal_places=2)
    # What rounding to 5 Rappen added to the credited amount (``Zev.invoice_rounding``
    # at issue). The VAT and the creditable cap are worked out on
    # ``amount_chf - rounding_chf``. Zero when the ZEV does not round.
    rounding_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    vat_mode = models.CharField(max_length=20, choices=VatMode.choices)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0)
    # The VAT contained in ``amount_chf`` (registered mode).
    vat_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Non-recoverable VAT contained in ``amount_chf`` (inclusive mode).
    embedded_vat_chf = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # A refund pays out the remaining balance once (workflow.refund_credit).
    refunded_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    refunded_on = models.DateField(null=True, blank=True)
    refund_note = models.CharField(max_length=500, blank=True, default="")
    pdf_file = models.FileField(upload_to="invoices/credits/", blank=True, null=True)
    pdf_status = models.CharField(
        max_length=20, choices=InvoicePdfStatus.choices, default=InvoicePdfStatus.NONE,
    )
    pdf_pending_until = models.DateTimeField(null=True, blank=True, editable=False)  # as on Invoice
    issuer = models.JSONField(default=dict, blank=True)
    recipient = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = CreditQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["zev", "credit_number"], name="unique_credit_number_per_zev"),
            models.CheckConstraint(condition=models.Q(amount_chf__gt=0), name="credit_amount_positive"),
        ]

    def __str__(self):
        return f"Credit {self.credit_number} ({self.amount_chf} CHF)"

    def remaining(self) -> Decimal:
        """Amount left, from the (prefetched) applications."""
        applied = sum((a.amount_chf for a in self.applications.all() if a.released_at is None), Decimal("0"))
        return self.amount_chf - applied - self.refunded_chf

    @property
    def status(self) -> str:
        return credit_status(self.remaining(), self.refunded_chf)


class CreditApplication(models.Model):
    """Part of a credit note set against an invoice at generation (#388).

    Active while ``released_at`` is empty. Deleting a never-issued draft
    removes its applications (CASCADE) and so frees the credit; cancelling an
    issued invoice stamps ``released_at`` instead, keeping the history.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    credit = models.ForeignKey(Credit, on_delete=models.PROTECT, related_name="applications")
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="credit_applications")
    amount_chf = models.DecimalField(max_digits=10, decimal_places=2)
    released_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_chf__gt=0), name="credit_application_amount_positive"),
        ]

    def __str__(self):
        return f"{self.amount_chf} CHF of {self.credit_id} on {self.invoice_id}"


class InvoiceDynamicSourceEvidence(models.Model):
    """Frozen source/window provenance, independent of later tariff edits."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="dynamic_evidence")
    source = models.ForeignKey(
        "tariffs.DynamicTariffSource", on_delete=models.PROTECT, related_name="invoice_evidence"
    )
    tariff_id_snapshot = models.UUIDField()
    evidence_from = models.DateTimeField()
    evidence_to = models.DateTimeField()

    class Meta:
        ordering = ["invoice_id", "source_id", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["invoice", "tariff_id_snapshot", "source"], name="unique_invoice_dynamic_tariff_evidence"
            ),
            models.CheckConstraint(
                condition=models.Q(evidence_to__gt=models.F("evidence_from")),
                name="invoice_dynamic_evidence_valid_range",
            ),
        ]


class InvoiceReadingImpactResolution(models.TextChoices):
    REGENERATED = "regenerated", "Regenerated"
    CANCELLED = "cancelled", "Cancelled"


class InvoiceReadingImpact(models.Model):
    """A committed billing-input change that may have outdated an invoice.

    Importing data never rewrites an invoice; it records one row per affected
    invoice and source import instead (invoice-lifecycle spec §4.6). The row
    survives on its own: invoice deletion cascades, import-log deletion
    nulls the link while ``evidence`` keeps the delivery identity.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="reading_impacts")
    import_log = models.ForeignKey(
        "metering.ImportLog", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    evidence = models.JSONField(
        default=dict,
        help_text="Source delivery identity and change summary: {source, delivery_id, creation, change_count, kinds, day_from, day_to, ...}.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution = models.CharField(
        max_length=20, choices=InvoiceReadingImpactResolution.choices, blank=True, default=""
    )

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["invoice", "import_log"],
                name="uniq_invoice_reading_impact_log",
            ),
        ]

    def __str__(self):
        return f"reading impact on {self.invoice_id} ({self.resolution or 'open'})"


class InvoiceItem(models.Model):
    """A line item on an invoice."""

    class ItemType(models.TextChoices):
        LOCAL_ENERGY = "local_energy", "Local Energy (Solar)"
        GRID_ENERGY = "grid_energy", "Grid Energy (Netzstrom)"
        FEED_IN = "feed_in", "Feed-in Credit"
        FEE = "fee", "Fee"
        CREDIT = "credit", "Credit"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    item_type = models.CharField(max_length=20, choices=ItemType.choices)
    tariff_category = models.CharField(max_length=20, choices=TariffCategory.choices, default=TariffCategory.ENERGY)
    description = models.CharField(max_length=500)
    quantity_kwh = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    unit = models.CharField(max_length=20, default="kWh")
    # Wide enough for a one-off charge billed as one flat line (up to a charge's
    # own CHF 99,999,999.99), not just for a per-kWh rate.
    unit_price_chf = models.DecimalField(max_digits=13, decimal_places=5, default=0)
    total_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    sort_order = models.PositiveSmallIntegerField(default=0)
    # Physical direction survives negative and zero rates. NULL for older and non-local lines.
    is_local_sale = models.BooleanField(null=True, blank=True, editable=False)
    # Immutable billing evidence. Draft charges can change or disappear independently.
    charge_revision = models.UUIDField(null=True, blank=True, editable=False)

    @property
    def sold(self) -> bool:
        """Whether a local line is a producer's sale. Older lines have no direction, so a negative total decides."""
        return self.total_chf < 0 if self.is_local_sale is None else self.is_local_sale

    class Meta:
        ordering = ["sort_order", "item_type", "description", "id"]

    def __str__(self):
        return f"{self.description}: {self.quantity_kwh} {self.unit} × {self.unit_price_chf} = {self.total_chf} CHF"


class ChargeAllocation(models.TextChoices):
    ALL_PARTICIPANTS = "all_participants", "All participants"
    SELECTED_PARTICIPANTS = "selected_participants", "Selected participants"


class ChargeVatTreatment(models.TextChoices):
    TAXABLE = "taxable", "Taxable"
    # An expense passed on at cost in the participant's name and for their
    # account: kept out of the VAT base of a registered ZEV.
    PASS_THROUGH = "pass_through", "Pass-through"


class Charge(models.Model):
    """A one-off cost passed on to participants (#924): postage, a repair.

    Not a tariff: it has no validity range and never appears on the contract
    or the tariff overview. The engine reads it when it generates an invoice,
    so a regenerated draft carries it again; an issued invoice keeps its line
    whatever happens to the charge afterwards.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="charges")
    description = models.CharField(max_length=200)
    billing_revision = models.UUIDField(default=uuid.uuid4, editable=False)
    # The total passed on, before it is split between the participants.
    amount_chf = models.DecimalField(max_digits=10, decimal_places=2)
    charge_date = models.DateField()
    allocation = models.CharField(
        max_length=24, choices=ChargeAllocation.choices, default=ChargeAllocation.ALL_PARTICIPANTS,
    )
    split_key = models.CharField(max_length=10, choices=SplitKey.choices, default=SplitKey.EQUAL)
    vat_treatment = models.CharField(
        max_length=12, choices=ChargeVatTreatment.choices, default=ChargeVatTreatment.TAXABLE,
    )
    participants = models.ManyToManyField(Participant, blank=True, related_name="charges")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-charge_date", "-created_at", "id"]
        indexes = [models.Index(fields=["zev", "charge_date"], name="charge_zev_date_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_chf__gt=0), name="charge_amount_positive"),
            models.UniqueConstraint(fields=["zev", "billing_revision"], name="charge_revision_per_zev"),
        ]

    def __str__(self):
        return f"{self.description} ({self.amount_chf} CHF, {self.charge_date})"


class BankImport(models.Model):
    """Import history and counts. The file itself is never stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="bank_imports")
    file_name = models.CharField(max_length=255)
    file_sha256 = models.CharField(max_length=64)
    booked_count = models.PositiveIntegerField(default=0)
    review_count = models.PositiveIntegerField(default=0)
    reversed_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    # Not incoming money of this ZEV: debits, pending entries, payments of another account.
    skipped_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def __str__(self):
        return f"Bank import {self.file_name} ({self.created_at:%Y-%m-%d})"


class ItemisedBankEntry(models.Model):
    """A numbered total whose details were seen, even if all payments were already known."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="itemised_bank_entries")
    entry_key = models.CharField(max_length=64)
    detail_key = models.CharField(max_length=64, db_index=True)
    # The community holding the spent total may not have moved here yet.
    transferred_cover = models.BooleanField(default=False)

    @classmethod
    def covered(cls):
        totals = BankTransaction.objects.filter(dedupe_key=OuterRef("entry_key"))
        transferred = totals.filter(transferred_total_chf__gt=0)
        return cls.objects.filter(
            models.Exists(BankTransaction.used().filter(dedupe_key=OuterRef("entry_key")))
            | (models.Q(transferred_cover=True) & ~models.Exists(transferred)),
        )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["entry_key", "detail_key", "zev"], name="unique_itemised_entry_per_zev"),
        ]


class BankPaymentReference(models.Model):
    """Local invoice candidates, or just the opaque payment key for a foreign payment."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="bank_payment_references")
    dedupe_key = models.CharField(max_length=64)
    reference = models.CharField(max_length=35, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["dedupe_key", "zev", "reference"], name="unique_bank_payment_reference"),
        ]


class BankTransaction(models.Model):
    """One incoming payment from a bank file, or the reversal of one."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        BOOKED = "booked", "Booked"
        REVERSED = "reversed", "Reversed"
        DISMISSED = "dismissed", "Dismissed"

    class Reason(models.TextChoices):
        """Why an open transaction was not booked in full."""

        NO_REFERENCE = "no_reference", "No payment reference"
        UNKNOWN_REFERENCE = "unknown_reference", "No invoice has this reference"
        BATCH_WITHOUT_DETAILS = "batch_without_details", "Payment details missing or inconsistent"
        POSSIBLE_DUPLICATE = "possible_duplicate", "Check for a previous payment"
        FOREIGN_CURRENCY = "foreign_currency", "Not in CHF"
        INVOICE_NOT_SENT = "invoice_not_sent", "The invoice has not been sent"
        INVOICE_PAID = "invoice_paid", "The invoice is already paid"
        INVOICE_CANCELLED = "invoice_cancelled", "The invoice is cancelled"
        NOTHING_TO_COLLECT = "nothing_to_collect", "The invoice asks for no payment"
        OVERPAID = "overpaid", "More than the invoice asks for"
        PARTLY_ASSIGNED = "partly_assigned", "Part of the payment is not assigned yet"
        USED_ELSEWHERE = "used_elsewhere", "Another ZEV has already booked the payment"
        FUTURE_DATED = "future_dated", "The booking date is in the future"
        PAYMENT_REMOVED = "payment_removed", "The payment was removed from its invoice"
        NOT_BOOKABLE = "not_bookable", "The payment could not be booked"
        REVERSAL_UNMATCHED = "reversal_unmatched", "No matching payment to take back"
        REVERSAL_BLOCKED = "reversal_blocked", "The payment to take back cannot be removed"
        REVERSAL_MANUAL = "reversal_manual", "The payment to take back was entered by hand"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="bank_transactions")
    # Null for a transaction that arrived with a ZEV archive.
    bank_import = models.ForeignKey(
        BankImport, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions",
    )
    # Identifies the payment across files and ZEVs (``camt054._Reader._dedupe_key``).
    dedupe_key = models.CharField(max_length=64)
    # Snapshot of shared spending and the part represented by this archive's own payments.
    # Moving a second community to the same installation must not count those bookings twice.
    transferred_total_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    transferred_local_chf = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Original row UUID -> reserved CHF. Only a same-instance restore can reclaim it.
    purged_shares = models.JSONField(default=dict, blank=True, editable=False)
    account = models.CharField(max_length=34, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3)
    is_reversal = models.BooleanField(default=False)
    # A numbered single detail may have the same identity as its earlier bare total.
    is_entry_total = models.BooleanField(default=False)
    has_transaction_id = models.BooleanField(default=False)
    booked_on = models.DateField()
    value_date = models.DateField(null=True, blank=True)
    reference = models.CharField(max_length=35, blank=True)
    debtor_name = models.CharField(max_length=140, blank=True)
    remittance = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    reason = models.CharField(max_length=30, choices=Reason.choices, blank=True)
    # The credit a reversal took back.
    reverses = models.OneToOneField(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="reversed_by",
    )
    note = models.CharField(max_length=500, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-booked_on", "-created_at", "id"]
        indexes = [models.Index(fields=["zev", "status"], name="bank_tx_zev_status_idx")]
        constraints = [
            models.UniqueConstraint(fields=["dedupe_key", "zev"], name="unique_bank_transaction_per_zev"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="bank_transaction_amount_positive"),
            models.CheckConstraint(
                condition=models.Q(
                    transferred_local_chf__gte=0, transferred_local_chf__lte=models.F("transferred_total_chf"),
                    transferred_total_chf__lte=models.F("amount"),
                ),
                name="bank_reservation_within_amount",
            ),
        ]

    def __str__(self):
        return f"{self.amount} {self.currency} on {self.booked_on}"

    @classmethod
    def with_spending(cls):
        """Include shared spending without exposing another community's invoices."""
        spent = Payment.objects.filter(bank_transaction__dedupe_key=OuterRef("dedupe_key")).order_by().values(
            "bank_transaction__dedupe_key",
        ).annotate(total=Sum("amount_chf"))
        copies = cls.objects.filter(dedupe_key=OuterRef("dedupe_key"))
        # Copies of the shared account carry the same total. Only the part not
        # represented by imported local payments still needs to be reserved.
        reservations = copies.order_by().values("dedupe_key").annotate(
            rest=Round(models.Max("transferred_total_chf") - Sum("transferred_local_chf"), 2),
        )
        return cls.objects.annotate(
            spent=Subquery(spent.values("total")),
            reserved=Subquery(reservations.values("rest")),
            foreign_copy=models.Exists(BankPaymentReference.objects.filter(
                zev_id=OuterRef("zev_id"), dedupe_key=OuterRef("dedupe_key"), reference="",
            )),
            reversed_copy=models.Exists(copies.filter(status=cls.Status.REVERSED)),
        )

    @classmethod
    def with_usage(cls):
        """A spent total blocks even separately reported copies of its details."""
        covered = ItemisedBankEntry.covered().filter(detail_key=OuterRef("dedupe_key"))
        return cls.with_spending().annotate(
            itemised=models.Exists(ItemisedBankEntry.objects.filter(entry_key=OuterRef("dedupe_key"))),
            covered=models.Exists(covered),
        )

    @classmethod
    def used(cls):
        return cls.with_spending().filter(
            models.Q(spent__gt=0) | models.Q(reserved__gt=0) | models.Q(reversed_copy=True),
        )

    @property
    def shared_spending(self) -> Decimal:
        return ((self.spent or Decimal(0)) + max(Decimal(0), self.reserved)).quantize(Decimal("0.01"))

    def remaining(self) -> Decimal:
        """Only one side of a total and its details can remain spendable."""
        zero = Decimal("0.00")
        if self.is_reversal or self.status in (self.Status.REVERSED, self.Status.DISMISSED):
            return zero
        row = self if hasattr(self, "covered") else type(self).with_usage().get(pk=self.pk)
        if row.foreign_copy or row.reversed_copy or row.covered or (row.itemised and not row.shared_spending):
            return zero
        return max(zero, self.amount - row.shared_spending)


class PdfTemplate(models.Model):
    """
    Customized PDF template stored in the database.

    The on-disk file is the default.  When a user edits a template via the
    admin UI the content is persisted here so it survives container restarts.
    Deleting the row reverts to the on-disk default.
    """

    template_name = models.CharField(max_length=200, unique=True)
    content = models.TextField()
    # Digest of the on-disk default at save time. When the shipped default
    # changes afterwards, the override becomes "stale" (computed on read,
    # never stored as state) so admins can see a customization is based on
    # an older default. Blank on legacy rows kept as unknown provenance.
    default_digest = models.CharField(max_length=64, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.template_name


def contract_issue_rendered_on_default():
    """Default ``ContractIssue.rendered_on``: today in Django's configured
    timezone.

    A named module-level function (not a lambda) so ``makemigrations`` can
    serialize it, and never server-local ``date.today``: the issuance machinery
    resolves every date through Django's timezone, and the model default must
    agree with it.
    """
    return timezone.localdate()


class ContractIssue(models.Model):
    """A frozen participation-contract version as actually issued.

    The contract is not a live render of mutable state: every data change
    (tariff, owner address, notes, VAT rate, template) produces a new numbered
    version, while unchanged re-downloads reuse the stored snapshot — so the
    document a participant signed can always be retrieved exactly as issued.
    ``context_hash`` is the sha256 of the rendered HTML and doubles as the
    change detector; re-downloads reproduce the render at ``rendered_on`` (the
    calendar date the document carries) rather than today, so the passing of
    time alone never mints a new version. Snapshots are an immutable archive:
    both foreign keys are ``SET_NULL``, so deleting a participant or ZEV
    retains the issued documents (``document_number`` + audit log keep the
    traceability).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(
        Zev, on_delete=models.SET_NULL, null=True, related_name="contract_issues"
    )
    participant = models.ForeignKey(
        Participant, on_delete=models.SET_NULL, null=True, related_name="contract_issues"
    )
    version = models.PositiveIntegerField()
    document_number = models.CharField(max_length=32)
    language = models.CharField(max_length=2)
    rendered_on = models.DateField(
        default=contract_issue_rendered_on_default,
        help_text="Calendar date the document was rendered with (its issue date)",
    )
    context_hash = models.CharField(max_length=64, help_text="sha256 of the rendered HTML")
    pdf = models.BinaryField(editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["-version", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant", "version"], name="uniq_contract_issue_participant_version"
            ),
        ]

    def save(self, *args, **kwargs):
        # ``zev`` is a denormalized copy of ``participant.zev`` (cascade and
        # per-ZEV queries without a join); derive it so the two never disagree.
        # Archived rows (participant deleted, SET_NULL) keep their stored zev.
        if self.participant_id is not None:
            self.zev = self.participant.zev
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.document_number} v{self.version} ({self.participant_id})"


# ── Email template defaults ─────────────────────────────────────────────

DEFAULT_INVOICE_EMAIL_SUBJECT = "Invoice {invoice_number} – {zev_name}"
DEFAULT_INVOICE_EMAIL_BODY = (
    "Dear {participant_name},\n\n"
    "Please find your energy invoice for the period "
    "{period_start} to {period_end} attached.\n\n"
    "Amount due: CHF {amount_due_chf}\n\n"
    "Kind regards,\n{zev_name}"
)

# Sent to one participant of one ZEV, so the shipped text follows that ZEV's
# ``invoice_language`` like the sign-in and document mails. A per-ZEV or global
# override replaces every language (one text), and the platform editor shows
# the English default.
INVOICE_EMAIL_DEFAULTS_BY_LANGUAGE = {
    "en": {
        "subject": DEFAULT_INVOICE_EMAIL_SUBJECT,
        "body": DEFAULT_INVOICE_EMAIL_BODY,
    },
    "de": {
        "subject": "Rechnung {invoice_number} – {zev_name}",
        "body": (
            "Guten Tag {participant_name}\n\n"
            "Im Anhang finden Sie Ihre Energierechnung für den Zeitraum "
            "{period_start} bis {period_end}.\n\n"
            "Zu zahlender Betrag: CHF {amount_due_chf}\n\n"
            "Freundliche Grüsse\n{zev_name}"
        ),
    },
    "fr": {
        "subject": "Facture {invoice_number} – {zev_name}",
        "body": (
            "Bonjour {participant_name},\n\n"
            "Veuillez trouver ci-joint votre facture d'énergie pour la "
            "période du {period_start} au {period_end}.\n\n"
            "Montant à payer : CHF {amount_due_chf}\n\n"
            "Cordialement,\n{zev_name}"
        ),
    },
    "it": {
        "subject": "Fattura {invoice_number} – {zev_name}",
        "body": (
            "Buongiorno {participant_name},\n\n"
            "In allegato trova la sua fattura energetica per il periodo "
            "dal {period_start} al {period_end}.\n\n"
            "Importo da pagare: CHF {amount_due_chf}\n\n"
            "Cordiali saluti,\n{zev_name}"
        ),
    },
    "rm": {
        "subject": "Quint {invoice_number} – {zev_name}",
        "body": (
            "Bun di {participant_name}\n\n"
            "En l'agiunta chattais Vus Voss quint d'energia per la perioda dals {period_start} fin ils {period_end}.\n\n"
            "Import da pajar: CHF {amount_due_chf}\n\n"
            "Cordials salids\n"
            "{zev_name}"
        ),
    },
}


def invoice_email_defaults(language: str | None) -> dict[str, str]:
    """The shipped invoice email for an invoice language (English if unknown)."""
    return INVOICE_EMAIL_DEFAULTS_BY_LANGUAGE.get(language or "", INVOICE_EMAIL_DEFAULTS_BY_LANGUAGE["en"])


DEFAULT_DOCUMENT_EMAIL_SUBJECT = "New document from {zev_name}: {title}"
DEFAULT_DOCUMENT_EMAIL_BODY = (
    "Hello {participant_name},\n\n"
    "{zev_name} has delivered a document to you: {title}.\n\n"
    "You can open and download it under My documents:\n\n"
    "{inbox_url}\n\n"
    "Best regards,\n{zev_name}"
)

# Sent to one participant of one ZEV, so the shipped text follows that ZEV's
# ``invoice_language`` like the sign-in mail. A saved override replaces every
# language (one row, one text).
DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE = {
    "en": {
        "subject": DEFAULT_DOCUMENT_EMAIL_SUBJECT,
        "body": DEFAULT_DOCUMENT_EMAIL_BODY,
    },
    "de": {
        "subject": "Neues Dokument von {zev_name}: {title}",
        "body": (
            "Guten Tag {participant_name}\n\n"
            "{zev_name} hat Ihnen ein Dokument zugestellt: {title}.\n\n"
            "Sie finden es unter «Meine Dokumente» und können es dort "
            "herunterladen:\n\n"
            "{inbox_url}\n\n"
            "Freundliche Grüsse\n{zev_name}"
        ),
    },
    "fr": {
        "subject": "Nouveau document de {zev_name} : {title}",
        "body": (
            "Bonjour {participant_name},\n\n"
            "{zev_name} vous a remis un document : {title}.\n\n"
            "Vous le trouverez sous « Mes documents », où vous pouvez le "
            "télécharger :\n\n"
            "{inbox_url}\n\n"
            "Cordialement,\n{zev_name}"
        ),
    },
    "it": {
        "subject": "Nuovo documento da {zev_name}: {title}",
        "body": (
            "Buongiorno {participant_name},\n\n"
            "{zev_name} le ha consegnato un documento: {title}.\n\n"
            "Lo trova in «I miei documenti» e può scaricarlo da lì:\n\n"
            "{inbox_url}\n\n"
            "Cordiali saluti\n{zev_name}"
        ),
    },
    "rm": {
        "subject": "Nov document da {zev_name}: {title}",
        "body": (
            "Bun di {participant_name}\n\n"
            "{zev_name} As ha tramess in document: {title}.\n\n"
            "Vus al chattais sut «Mes documents», nua che Vus al pudais telechargiar:\n\n"
            "{inbox_url}\n\n"
            "Cordials salids\n"
            "{zev_name}"
        ),
    },
}

DEFAULT_ONBOARDING_EMAIL_SUBJECT = "You have been added to {zev_name} on openZEV"
DEFAULT_ONBOARDING_EMAIL_BODY = (
    "Hello {participant_name},\n\n"
    "{inviter_name} added you as a participant of {zev_name} on openZEV. "
    "Use the link below to access your account — no password needed:\n\n"
    "{link_url}\n\n"
    "This link is valid until {expiry_date} and you can reuse it until then "
    "to check your statements or consumption. If you would rather sign in "
    "with a password, you can set one after opening the link.\n\n"
    "Best regards,\nopenZEV"
)

DEFAULT_VERIFICATION_EMAIL_SUBJECT = "Verify your openZEV account"
DEFAULT_VERIFICATION_EMAIL_BODY = (
    "Hello,\n\n"
    "Thank you for registering with openZEV.\n"
    "Please verify your email address by clicking the link below:\n\n"
    "{verify_url}\n\n"
    "This link is valid for 24 hours.\n\n"
    "If you did not register for openZEV, please ignore this email.\n\n"
    "Best regards,\nopenZEV"
)

# These two templates follow the initiating request, independent of invoice language.
REQUEST_EMAIL_DEFAULTS_IT = {
    "participant_onboarding": {
        "subject": "Invito a partecipare a {zev_name} su openZEV",
        "body": (
            "Buongiorno {participant_name},\n\n"
            "{inviter_name} ha registrato la sua partecipazione a {zev_name} su openZEV. "
            "Per accedere al suo account senza password, apra il link seguente.\n\n"
            "{link_url}\n\n"
            "Può riutilizzare il link fino al {expiry_date} per consultare i conteggi e i consumi. "
            "Se preferisce accedere con una password, può impostarla dopo aver aperto il link. "
            "Non appena imposta una password, il link non è più valido.\n\n"
            "Cordiali saluti\nopenZEV"
        ),
    },
    "email_verification": {
        "subject": "Verifichi il suo account openZEV",
        "body": (
            "Buongiorno,\n\n"
            "Grazie per la registrazione a openZEV. Per verificare il suo indirizzo e-mail, "
            "apra il link seguente.\n\n"
            "{verify_url}\n\n"
            "Il link è valido per 24 ore.\n\n"
            "Se non ha richiesto la registrazione a openZEV, ignori questa e-mail.\n\n"
            "Cordiali saluti\nopenZEV"
        ),
    },
}


DEFAULT_MAGIC_LINK_EMAIL_SUBJECT = "Your openZEV sign-in link"
DEFAULT_MAGIC_LINK_EMAIL_BODY = (
    "Hello {participant_name},\n\n"
    "Here is your sign-in link for {zev_name}. It opens your statements and "
    "consumption without a password:\n\n"
    "{link_url}\n\n"
    "The link is valid for {valid_minutes} minutes and can be used once.\n\n"
    "If you did not ask for it, you can ignore this email — nothing has "
    "changed on your account.\n\n"
    "Best regards,\nopenZEV"
)

# The sign-in mail is the one template whose recipient's language is known:
# it is always sent to a participant of one ZEV, in answer to them scanning the
# QR on a document written in that ZEV's ``invoice_language``. An English mail
# arriving seconds after an Italian invoice is the most conspicuous instance of
# a limitation the other three templates share and cannot fix — the invitation
# has a ZEV too, but the verification mail is sent before any ZEV is known.
#
# A saved override still wins for every language: one row, one text. That is
# the existing contract for ``EmailTemplate`` and this does not change it, so
# customising the template opts out of translation. The admin console says so
# on the tab.
MAGIC_LINK_EMAIL_DEFAULTS_BY_LANGUAGE = {
    "en": {
        "subject": DEFAULT_MAGIC_LINK_EMAIL_SUBJECT,
        "body": DEFAULT_MAGIC_LINK_EMAIL_BODY,
    },
    "de": {
        "subject": "Ihr openZEV-Anmeldelink",
        "body": (
            "Guten Tag {participant_name}\n\n"
            "Hier ist Ihr Anmeldelink für {zev_name}. Er öffnet Ihre "
            "Abrechnungen und Ihren Verbrauch ohne Passwort:\n\n"
            "{link_url}\n\n"
            "Der Link ist {valid_minutes} Minuten gültig und kann einmal "
            "verwendet werden.\n\n"
            "Falls Sie ihn nicht angefordert haben, können Sie diese E-Mail "
            "ignorieren — an Ihrem Konto hat sich nichts geändert.\n\n"
            "Freundliche Grüsse\nopenZEV"
        ),
    },
    "fr": {
        "subject": "Votre lien de connexion openZEV",
        "body": (
            "Bonjour {participant_name},\n\n"
            "Voici votre lien de connexion pour {zev_name}. Il ouvre vos "
            "décomptes et votre consommation sans mot de passe :\n\n"
            "{link_url}\n\n"
            "Le lien est valable {valid_minutes} minutes et ne peut être "
            "utilisé qu'une seule fois.\n\n"
            "Si vous ne l'avez pas demandé, vous pouvez ignorer cet e-mail — "
            "rien n'a changé sur votre compte.\n\n"
            "Cordialement,\nopenZEV"
        ),
    },
    "it": {
        "subject": "Il suo link di accesso a openZEV",
        "body": (
            "Buongiorno {participant_name},\n\n"
            "Ecco il suo link di accesso per {zev_name}. Apre i suoi "
            "conteggi e i suoi consumi senza password:\n\n"
            "{link_url}\n\n"
            "Il link è valido {valid_minutes} minuti e può essere usato una "
            "sola volta.\n\n"
            "Se non l’ha richiesto, può ignorare questa e-mail. Sul suo "
            "account non è cambiato nulla.\n\n"
            "Cordiali saluti\nopenZEV"
        ),
    },
    "rm": {
        "subject": "Voss link per As annunziar tar openZEV",
        "body": (
            "Bun di {participant_name}\n\n"
            "Qua è Voss link per As annunziar tar {zev_name}. El As permetta da consultar Voss quints e Voss "
            "consum senza pled-clav:\n\n"
            "{link_url}\n\n"
            "Il link vala {valid_minutes} minutas e po vegnir utilisà ina suletta giada.\n\n"
            "Sche Vus n'avais betg dumandà il link, pudais Vus ignorar quest e-mail. Voss conto è restà senza "
            "midadas.\n\n"
            "Cordials salids\n"
            "openZEV"
        ),
    },
}


# Access to a ZEV given to someone by email (#761). Two mails: an invitation
# for an address with no account yet (the link activates the account and lets
# the invitee set a password), and a notice for an existing account. Sent in
# the ZEV's invoice language unless an operator saved a custom template for the
# key, which then applies to every language (same contract as the magic link).
ZEV_ACCESS_ROLE_NAMES_BY_LANGUAGE = {
    "en": {"manager": "manager", "viewer": "viewer (read only)"},
    "de": {"manager": "Verwaltung", "viewer": "Einsicht (nur lesen)"},
    "fr": {"manager": "gestion", "viewer": "consultation (lecture seule)"},
    "it": {"manager": "gestione", "viewer": "consultazione (sola lettura)"},
    "rm": {
        "manager": "Administraziun",
        "viewer": "Invista (mo leger)",
    },
}

TEAM_INVITATION_DEFAULTS = {
    "en": {
        "subject": "Join {team_name} on openZEV",
        "body": "You are invited to join {team_name}. Set up your account within {valid_days} days.\n\n{link_url}",
    },
    "de": {
        "subject": "Einladung zum Team {team_name} auf openZEV",
        "body": "Sie sind zum Team {team_name} eingeladen. Richten Sie Ihr Konto innerhalb von {valid_days} Tagen ein.\n\n{link_url}",
    },
    "fr": {
        "subject": "Invitation à rejoindre {team_name} sur openZEV",
        "body": "Vous êtes invité à rejoindre {team_name}. Créez votre compte dans les {valid_days} jours.\n\n{link_url}",
    },
    "it": {
        "subject": "Invito al team {team_name} su openZEV",
        "body": "La invitiamo a far parte del team {team_name}. Configuri il suo account entro {valid_days} giorni.\n\n{link_url}",
    },
    "rm": {
        "subject": "Invitaziun a la squadra {team_name} sin openZEV",
        "body": (
            "Nus As envidain da far part da la squadra {team_name}. Endrizzai Voss conto entaifer {valid_days} "
            "dis.\n\n"
            "{link_url}"
        ),
    },
}


ZEV_ACCESS_INVITATION_EMAIL_DEFAULTS_BY_LANGUAGE = {
    "en": {
        "subject": "You have been given access to {zev_name} on openZEV",
        "body": (
            "Hello,\n\n"
            "{inviter_name} has given you access to {zev_name} on openZEV, "
            "as {role_name}.\n\n"
            "Open this link to set up your account and choose a password:\n\n"
            "{link_url}\n\n"
            "The link is valid for {valid_days} days and can be used once.\n\n"
            "If you were not expecting this, you can ignore this email.\n\n"
            "Kind regards\nopenZEV"
        ),
    },
    "de": {
        "subject": "Zugang zu {zev_name} auf openZEV",
        "body": (
            "Guten Tag\n\n"
            "{inviter_name} hat Ihnen Zugang zu {zev_name} auf openZEV "
            "gegeben, mit der Rolle {role_name}.\n\n"
            "Öffnen Sie diesen Link, um Ihr Konto einzurichten und ein "
            "Passwort zu wählen:\n\n"
            "{link_url}\n\n"
            "Der Link ist {valid_days} Tage gültig und kann einmal verwendet "
            "werden.\n\n"
            "Falls Sie diese E-Mail nicht erwartet haben, können Sie sie "
            "ignorieren.\n\n"
            "Freundliche Grüsse\nopenZEV"
        ),
    },
    "fr": {
        "subject": "Accès à {zev_name} sur openZEV",
        "body": (
            "Bonjour,\n\n"
            "{inviter_name} vous a donné accès à {zev_name} sur openZEV, "
            "avec le rôle {role_name}.\n\n"
            "Ouvrez ce lien pour créer votre compte et choisir un mot de "
            "passe :\n\n"
            "{link_url}\n\n"
            "Le lien est valable {valid_days} jours et ne peut être utilisé "
            "qu'une seule fois.\n\n"
            "Si vous ne vous attendiez pas à cet e-mail, vous pouvez "
            "l'ignorer.\n\n"
            "Cordialement,\nopenZEV"
        ),
    },
    "it": {
        "subject": "Accesso a {zev_name} su openZEV",
        "body": (
            "Buongiorno,\n\n"
            "{inviter_name} le ha dato accesso a {zev_name} su openZEV, con "
            "il ruolo {role_name}.\n\n"
            "Apra questo link per configurare il suo account e scegliere una "
            "password:\n\n"
            "{link_url}\n\n"
            "Il link è valido {valid_days} giorni e può essere usato una sola "
            "volta.\n\n"
            "Se non si aspettava questa e-mail, può ignorarla.\n\n"
            "Cordiali saluti\nopenZEV"
        ),
    },
    "rm": {
        "subject": "Access a {zev_name} sin openZEV",
        "body": (
            "Bun di\n\n"
            "{inviter_name} As ha dà access a {zev_name} sin openZEV cun la rolla «{role_name}».\n\n"
            "Avri quest link per endrizzar Voss conto e tscherner in pled-clav:\n\n"
            "{link_url}\n\n"
            "Il link vala {valid_days} dis e po vegnir utilisà ina suletta giada.\n\n"
            "Sche Vus n'avais betg spetgà quest e-mail, al pudais Vus ignorar.\n\n"
            "Cordials salids\n"
            "openZEV"
        ),
    },
}

ZEV_ACCESS_GRANTED_EMAIL_DEFAULTS_BY_LANGUAGE = {
    "en": {
        "subject": "You now have access to {zev_name} on openZEV",
        "body": (
            "Hello,\n\n"
            "{inviter_name} has given you access to {zev_name} on openZEV, "
            "as {role_name}. Sign in with your existing account:\n\n"
            "{link_url}\n\n"
            "Kind regards\nopenZEV"
        ),
    },
    "de": {
        "subject": "Sie haben jetzt Zugang zu {zev_name} auf openZEV",
        "body": (
            "Guten Tag\n\n"
            "{inviter_name} hat Ihnen Zugang zu {zev_name} auf openZEV "
            "gegeben, mit der Rolle {role_name}. Melden Sie sich mit Ihrem "
            "bestehenden Konto an:\n\n"
            "{link_url}\n\n"
            "Freundliche Grüsse\nopenZEV"
        ),
    },
    "fr": {
        "subject": "Vous avez désormais accès à {zev_name} sur openZEV",
        "body": (
            "Bonjour,\n\n"
            "{inviter_name} vous a donné accès à {zev_name} sur openZEV, "
            "avec le rôle {role_name}. Connectez-vous avec votre compte "
            "existant :\n\n"
            "{link_url}\n\n"
            "Cordialement,\nopenZEV"
        ),
    },
    "it": {
        "subject": "Ora ha accesso a {zev_name} su openZEV",
        "body": (
            "Buongiorno,\n\n"
            "{inviter_name} le ha dato accesso a {zev_name} su openZEV, con "
            "il ruolo {role_name}. Acceda con il suo account esistente:\n\n"
            "{link_url}\n\n"
            "Cordiali saluti\nopenZEV"
        ),
    },
    "rm": {
        "subject": "Ussa avais Vus access a {zev_name} sin openZEV",
        "body": (
            "Bun di\n\n"
            "{inviter_name} As ha dà access a {zev_name} sin openZEV cun la rolla «{role_name}». As annunziai "
            "cun Voss conto existent:\n\n"
            "{link_url}\n\n"
            "Cordials salids\n"
            "openZEV"
        ),
    },
}

EMAIL_TEMPLATE_DEFAULTS = {
    "invoice_email": {
        "subject": DEFAULT_INVOICE_EMAIL_SUBJECT,
        "body": DEFAULT_INVOICE_EMAIL_BODY,
    },
    "participant_onboarding": {
        "subject": DEFAULT_ONBOARDING_EMAIL_SUBJECT,
        "body": DEFAULT_ONBOARDING_EMAIL_BODY,
    },
    "email_verification": {
        "subject": DEFAULT_VERIFICATION_EMAIL_SUBJECT,
        "body": DEFAULT_VERIFICATION_EMAIL_BODY,
    },
    "participant_magic_link": {
        "subject": DEFAULT_MAGIC_LINK_EMAIL_SUBJECT,
        "body": DEFAULT_MAGIC_LINK_EMAIL_BODY,
    },
    "team_invitation": TEAM_INVITATION_DEFAULTS["en"],
    "zev_access_invitation": ZEV_ACCESS_INVITATION_EMAIL_DEFAULTS_BY_LANGUAGE["en"],
    "zev_access_granted": ZEV_ACCESS_GRANTED_EMAIL_DEFAULTS_BY_LANGUAGE["en"],
    "document_delivered": DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE["en"],
}


class EmailTemplate(models.Model):
    """
    Admin-customizable email template stored in the database.

    Each template_key maps to a specific email type (invoice_email,
    participant_onboarding, email_verification, participant_magic_link,
    team_invitation, zev_access_invitation, zev_access_granted, document_delivered).
    Hardcoded defaults
    are defined in EMAIL_TEMPLATE_DEFAULTS.  Deleting the DB row
    reverts to the hardcoded default.
    """

    template_key = models.CharField(max_length=100, unique=True)
    subject = models.CharField(max_length=500)
    body = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.template_key


class EmailLog(models.Model):
    """One attempt to email an invoice, recorded when it is queued (invoices.email_attempts)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        # Handed to the mail server, but its answer never came: the worker died or the connection broke.
        # Never resent automatically: the participant may already have it.
        UNKNOWN = "unknown", "Delivery unknown"

    class ErrorCode(models.TextChoices):
        """Failures the UI words itself. Neither attempt reached the mail server."""

        INTERRUPTED = "interrupted", "Interrupted before sending"
        REPLACED = "replaced", "Replaced by a newer attempt"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="email_logs")
    recipient = models.EmailField()
    subject = models.CharField(max_length=500)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    error_message = models.TextField(blank=True)
    payment_error = models.JSONField(null=True, blank=True, editable=False)
    # The database default serves workers of the previous version during an upgrade.
    error_code = models.CharField(
        max_length=20, choices=ErrorCode.choices, blank=True, default="", db_default="", editable=False,
    )
    # Set by the one worker allowed to send this attempt, just before SMTP.
    # Empty on a row that has a deadline means: certainly not sent.
    send_started_at = models.DateTimeField(null=True, blank=True, editable=False)
    # While pending: when the job counts as lost. Null only on rows from before it existed.
    pending_until = models.DateTimeField(null=True, blank=True, editable=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]

    @classmethod
    def newest_first(cls, invoice_id):
        return cls.objects.filter(invoice_id=invoice_id).order_by("-created_at", "-id")

    @classmethod
    def latest_invoice_annotations(cls):
        latest = cls.newest_first(OuterRef("pk"))
        return {
            "last_email_status": Subquery(latest.values("status")[:1]),
            "last_email_log_id": Subquery(latest.values("id")[:1]),
        }


class InvoiceGenerationRun(models.Model):
    """An unfinished ``generate-all``. The job deletes its row when it ends, so
    one left past ``alive_until`` belongs to a worker that died."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="+")
    period_start = models.DateField()
    period_end = models.DateField()
    alive_until = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class InvoiceAccessToken(models.Model):
    """A printed link grants read access to one invoice without signing in.

    The token has no expiry. Re-enabling participant access restores
    suspended links. Revoked tokens stay invalid.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="access_tokens")
    prefix = models.CharField(max_length=32, unique=True, db_index=True)
    # Store the secret in plaintext to reproduce the same QR on a reprint,
    # even after SECRET_KEY rotation. Together these fields grant access.
    secret = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def __str__(self):
        return f"{self.prefix} ({self.invoice.invoice_number})"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
