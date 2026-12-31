import uuid
from datetime import date
from decimal import Decimal
from django.db import models, router, transaction
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.utils import timezone
from accounts import stored_credentials

from allocation.validity import ValidityQuerySet
from .iban import INVALID_IBAN_MESSAGE, is_valid_iban, normalize_iban


class BillingInterval(models.TextChoices):
    MONTHLY = "monthly", "Monthly"
    QUARTERLY = "quarterly", "Quarterly"
    SEMI_ANNUAL = "semi_annual", "Semi-Annual"
    ANNUAL = "annual", "Annual"


class ZevType(models.TextChoices):
    ZEV = "zev", "ZEV (Zusammenschluss zum Eigenverbrauch)"
    VZEV = "vzev", "vZEV (Virtueller Zusammenschluss zum Eigenverbrauch)"


class GridConfigurationError(ValidationError):
    """Keep admin field errors and expose a translatable reason to API clients."""

    def __init__(self, code, fields, message):
        self.api_code = code
        super().__init__({field: message for field in fields})


class InvoiceLanguage(models.TextChoices):
    DE = "de", "Deutsch"
    FR = "fr", "Français"
    IT = "it", "Italiano"
    EN = "en", "English"


class VatMode(models.TextChoices):
    """How VAT is treated when billing participants.

    - ``NOT_REGISTERED``: the ZEV is not VAT-registered. Tariff prices are
      billed exactly as entered — whatever they are is the final amount, and
      no VAT line appears.
    - ``REGISTERED``: the ZEV is VAT-registered. The engine applies the active
      ``VatRate`` to the ZEV's net supplies to the participant (tariffs spec
      §4.8) and the invoice shows a VAT line.
    - ``INCLUSIVE``: the ZEV is not registered but the costs it buys in (grid
      energy, grid fees, levies, metering) reach it with VAT it cannot
      reclaim. Tariff prices stay net (as published / imported); the engine
      grosses the VAT-bearing lines by the active rate at invoice time. No
      VAT line appears — a non-registered issuer must not show one — but the
      amounts billed are gross. See ``Invoice.embedded_vat_chf``.
    """

    NOT_REGISTERED = "not_registered", "Not VAT-registered (prices are final as entered)"
    REGISTERED = "registered", "VAT-registered (VAT added on top of net prices)"
    INCLUSIVE = "inclusive", "Not registered — upstream VAT folded into prices"


class InvoiceRounding(models.TextChoices):
    """How the amount a participant pays is rounded.

    - ``NONE``: amounts are exact to the Rappen.
    - ``FIVE_RAPPEN``: the invoice total, the amount due after credit and each
      credit note are rounded to the nearest 0.05 CHF, the smallest coin in
      Switzerland. The difference is stored and printed as its own line, so the
      line items and the VAT stay as calculated. See ``invoices.rounding``.
    """

    NONE = "none", "No rounding (exact to the Rappen)"
    FIVE_RAPPEN = "five_rappen", "Round to 5 Rappen"


class Zev(models.Model):
    """Represents a ZEV or vZEV community."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    start_date = models.DateField(default=timezone.localdate)
    zev_type = models.CharField(max_length=10, choices=ZevType.choices, default=ZevType.VZEV)
    # Postal code of the grid connection (not a participant's address — a ZEV
    # has one ``grid_connection_point``, so one site postal code). Used for
    # ElCom operator suggestions and tariff comparisons. Never require
    # a match, since sites outside the register must stay enterable.
    postal_code = models.CharField(max_length=10, blank=True)
    grid_operator = models.CharField(max_length=200, blank=True, help_text="Name of the VNB (Verteilnetzbetreiber)")
    # Set when the name was chosen from the official ElCom list, null when it
    # was typed. Deliberately not a foreign key: the list is a suggestion
    # source, and an operator missing from ElCom's tariff cube must still be
    # enterable (see zev.grid_operators).
    grid_operator_elcom_id = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="ElCom operator id, when the grid operator was picked from the official list",
    )
    # Every operator hosts its own address rather than publishing through a
    # central portal, so this is stored per ZEV and reused for next year's
    # refresh. ElCom's register catalogues where to find it (see
    # ``grid_operators_for_postal_code``), but that catalogue entry is a
    # suggestion only — see the long comment in ``zev.grid_operators`` on why
    # it is never trusted enough to write here without a validating fetch.
    tariff_source_url = models.URLField(
        max_length=500, blank=True,
        help_text="URL of the grid operator's machine-readable tariff publication (VSE/AES standard)",
    )
    grid_connection_point = models.CharField(max_length=200, blank=True, help_text="Verknüpfungspunkt / EAN")
    billing_interval = models.CharField(
        max_length=20, choices=BillingInterval.choices, default=BillingInterval.MONTHLY
    )
    invoice_prefix = models.CharField(max_length=10, default="INV", help_text="Prefix for invoice numbers")
    invoice_counter = models.PositiveIntegerField(default=1, help_text="Auto-incremented invoice number")
    # Credit notes (#388) count on their own sequence, so the invoice numbers
    # stay gap-free.
    credit_note_prefix = models.CharField(max_length=10, default="CN", help_text="Prefix for credit note numbers")
    credit_note_counter = models.PositiveIntegerField(default=1, help_text="Auto-incremented credit note number")
    contract_counter = models.PositiveIntegerField(
        default=1, help_text="Auto-incremented participation-contract document number"
    )
    invoice_language = models.CharField(
        max_length=2,
        choices=InvoiceLanguage.choices,
        default=InvoiceLanguage.DE,
        help_text="Language used when generating invoice PDFs",
    )
    payment_term_days = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text="Number of days after invoice generation (issue date) until payment is due",
    )
    bank_iban = models.CharField(max_length=34, blank=True, help_text="IBAN for QR-Rechnung")
    scor_enabled = models.BooleanField(default=True)
    qr_creditor_number = models.CharField(
        max_length=6, blank=True,
        validators=[RegexValidator(r"\A[0-9]{6}\Z", "Enter the six digits supplied by your bank.")],
    )
    bank_name = models.CharField(max_length=200, blank=True)
    vat_mode = models.CharField(
        max_length=20,
        choices=VatMode.choices,
        default=VatMode.NOT_REGISTERED,
        help_text="How VAT is applied when billing participants.",
    )
    vat_number = models.CharField(max_length=50, blank=True)
    # Off by default: it changes every amount participants are asked to pay, so
    # it is an operator's decision. Invoices already issued keep their figures
    # (the rounding is stored on each document).
    invoice_rounding = models.CharField(
        max_length=20,
        choices=InvoiceRounding.choices,
        default=InvoiceRounding.NONE,
        help_text="Round the invoice total, the amount due and credit notes to 5 Rappen",
    )
    # Prints a QR on the invoice that opens that invoice without a login. Off
    # by default and no migration opts anyone in: it changes a document
    # participants receive and exposes figures without authentication, which is
    # an operator's decision to take rather than one to inherit on upgrade.
    participant_invoice_access = models.BooleanField(
        default=False,
        help_text="Print a QR on invoices letting participants view them without an account.",
    )
    # Off by default: turning it on changes how every subsequent invoice reads,
    # and an operator who never set it should keep the output they know.
    itemize_tariff_bands = models.BooleanField(
        default=False,
        help_text=(
            "Show each price band of a multi-band tariff as its own invoice "
            "line, instead of one line at the blended average rate."
        ),
    )
    notes = models.TextField(blank=True)
    email_subject_template = models.CharField(
        max_length=500,
        default="",
        blank=True,
        help_text=(
            "Subject line template for invoice emails. "
            "Leave blank to use the system default. "
            "Available variables: {invoice_number}, {zev_name}, {participant_name}, "
            "{period_start}, {period_end}, {due_date}, {total_chf}, {amount_due_chf}."
        ),
    )
    email_body_template = models.TextField(
        default="",
        blank=True,
        help_text=(
            "Body template for invoice emails. "
            "Leave blank to use the system default. "
            "Available variables: {invoice_number}, {zev_name}, {participant_name}, "
            "{period_start}, {period_end}, {due_date}, {total_chf}, {amount_due_chf}."
        ),
    )
    local_tariff_notes = models.TextField(
        blank=True,
        help_text=(
            "Free-text conditions for the local ZEV tariff in following years. "
            "Shown on the participation contract PDF."
        ),
    )
    additional_contract_notes = models.TextField(
        blank=True,
        help_text="Additional agreements shown in the participation contract PDF.",
    )
    tariff_overview_note = models.TextField(
        blank=True,
        max_length=1000,
        help_text=(
            "Explanation printed on the tariff overview of the valid tariffs, "
            "for what the prices alone cannot say."
        ),
    )
    # Keep this read-only in ZevSerializer so PATCH cannot bypass the
    # admin check on re-enabling a ZEV. Disabling preserves its records.
    disabled_at = models.DateTimeField(
        null=True, blank=True, db_index=True,
        help_text="When this ZEV was disabled. Null means active.",
    )
    disabled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="+",
        help_text="Who disabled this ZEV (its owner or an admin).",
    )
    disabled_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return f"{self.name} ({self.get_zev_type_display()})"

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None

    def validate_grid_meter_type(self):
        if self.zev_type == ZevType.ZEV or self._state.adding:
            return
        if self.boundary_meters.filter(released=False).exists() or self.metering_points.filter(reconciliation_profile__isnull=False).exists():
            raise GridConfigurationError(
                "boundary_history", ["zev_type"], "Withdraw active grid readings and reset grid balance settings first.",
            )

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        if self._state.adding or (fields is not None and "zev_type" not in fields) or self.zev_type == ZevType.ZEV:
            return super().save(*args, **kwargs)
        # An operator delivery or a profile can arrive after form validation.
        with transaction.atomic():
            current = type(self).objects.select_for_update(no_key=True).filter(pk=self.pk)
            if current.values_list("zev_type", flat=True).first() == ZevType.ZEV:
                self.validate_grid_meter_type()
            return super().save(*args, **kwargs)

    def clean(self):
        self.validate_grid_meter_type()
        if self.bank_iban:
            self.bank_iban = normalize_iban(self.bank_iban)
            if not is_valid_iban(self.bank_iban):
                raise ValidationError({"bank_iban": INVALID_IBAN_MESSAGE})
        # A VAT-registered ZEV shows its UID on every invoice and contract, so
        # the number is not optional in that mode. The other two modes are for
        # entities that have no UID, so a number stored against them is almost
        # certainly a leftover — flag it rather than silently print it.
        if self.vat_mode == VatMode.REGISTERED and not self.vat_number:
            raise ValidationError(
                {"vat_number": "A VAT-registered ZEV must have a VAT number (UID)."}
            )
        if self.vat_mode != VatMode.REGISTERED and self.vat_number:
            raise ValidationError(
                {"vat_number": "Only a VAT-registered ZEV carries a VAT number. "
                 "Clear it, or set the VAT mode to registered."}
            )

    def next_invoice_number(self) -> str:
        """Allocate from the persisted prefix/counter under a row lock.

        Rolls back with any surrounding transaction.
        """
        with transaction.atomic():
            locked = Zev.objects.select_for_update(no_key=True).get(pk=self.pk)
            num = f"{locked.invoice_prefix}-{locked.invoice_counter:05d}"
            Zev.objects.filter(pk=locked.pk).update(invoice_counter=models.F("invoice_counter") + 1)
            self.refresh_from_db()
        return num

    def next_credit_note_number(self) -> str:
        """Allocate a credit note number from its own prefix/counter, under the
        same row lock as :meth:`next_invoice_number`."""
        with transaction.atomic():
            locked = Zev.objects.select_for_update(no_key=True).get(pk=self.pk)
            num = f"{locked.credit_note_prefix}-{locked.credit_note_counter:05d}"
            Zev.objects.filter(pk=locked.pk).update(credit_note_counter=models.F("credit_note_counter") + 1)
            self.refresh_from_db()
        return num

    def next_contract_number(self, year: int | None = None) -> str:
        """Next participation-contract document number (per-ZEV sequence).

        Format ``CTR-YYYY-NNNN``. The counter is read and incremented under a
        ``select_for_update(no_key=True)`` row lock, so concurrent issuances cannot
        derive the same number from a stale counter value. Pass ``year`` to
        pin the year (used by the contract service so its patched clock and
        the rendered document agree). Safe to call inside an outer
        ``transaction.atomic()`` (the contract service does): the inner
        atomic block becomes a savepoint, so the bump rolls back with the
        caller's transaction. Standalone callers get their own transaction.
        """
        year = year or timezone.localdate().year
        with transaction.atomic():
            locked = Zev.objects.select_for_update(no_key=True).get(pk=self.pk)
            num = f"CTR-{year}-{locked.contract_counter:04d}"
            Zev.objects.filter(pk=locked.pk).update(
                contract_counter=models.F("contract_counter") + 1
            )
        return num


def validity_date_errors(start, end):
    """Field errors for an otherwise well-formed pair of civil dates."""
    if isinstance(start, date) and isinstance(end, date) and end < start:
        return {"valid_to": "valid_to must be on or after valid_from."}
    return {}


class ParticipantManager(models.Manager.from_queryset(ValidityQuerySet)):
    """Participants always come with their party: almost every read of a
    participant reads its name or address (ADR 0028)."""

    def get_queryset(self):
        return super().get_queryset().select_related("party")

    def for_billing_period(self, start: date, end: date, *, include_archived=False):
        """Select invoice recipients, or all bearers for historical allocation."""
        members = self.active_during(start, end)
        return members if include_archived else members.filter(anonymized_at__isnull=True)


class Team(models.Model):
    """Cross-community group of independent logins, never a billing identity."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    retired_at = models.DateTimeField(null=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="team_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "user"], name="unique_team_member"),
            models.CheckConstraint(condition=models.Q(role__in=["admin", "member"]), name="valid_team_role"),
        ]

    @transaction.atomic
    def save(self, *args, **kwargs):
        from .services import protect_account_login

        # Joining even an empty team is a promotion. Future grants take
        # effect immediately, without another opportunity to retire links.
        Team.objects.select_for_update().get(pk=self.team_id)
        if self._state.adding:
            self.user = protect_account_login(self.user)
            if self.user.is_admin:
                raise ValidationError({"user": "Platform admins cannot join teams."})
        elif not TeamMembership.objects.filter(pk=self.pk, team_id=self.team_id, user_id=self.user_id).exists():
            raise ValidationError("A membership cannot be moved or restored.")
        super().save(*args, **kwargs)


class PartyKind(models.TextChoices):
    PERSON = "person", "Person"
    ORGANISATION = "organisation", "Organisation"


class PartyTitle(models.TextChoices):
    MR = "mr", "Mr."
    MRS = "mrs", "Mrs."
    MS = "ms", "Ms."
    DR = "dr", "Dr."
    PROF = "prof", "Prof."


# A party's names, contact data and address: the fields Participant reads
# through to (its facade, ADR 0028).
PARTY_FACADE_FIELDS = (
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
)

# The party fields a name is built from (display_name, name_lines).
PARTY_NAME_FIELDS = ("kind", "title", "first_name", "last_name", "organisation_name", "name_addition")

QR_NAME_MAX_LENGTH = 70


class Party(models.Model):
    """A person or organisation of a ZEV (#761, ADR 0028).

    Whoever the ZEV deals with is a party: its participants (each participation
    is a ``Participant`` row of a party), the issuer of its invoices, its
    representative toward the grid operator, its landowners — and contacts that
    are none of these yet. A party belongs to one ZEV; the same company in two
    ZEVs is two parties.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey("Zev", on_delete=models.CASCADE, related_name="parties")
    kind = models.CharField(max_length=20, choices=PartyKind.choices, default=PartyKind.PERSON)
    title = models.CharField(max_length=10, choices=PartyTitle.choices, blank=True)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    organisation_name = models.CharField(max_length=200, blank=True)
    # A second name line: another member of the household, "c/o …".
    name_addition = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address_line1 = models.CharField(max_length=200, blank=True)
    address_line2 = models.CharField(max_length=200, blank=True)
    postal_code = models.CharField(max_length=10, blank=True)
    city = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    # The party's own login, for a party that is not a participant (a property
    # manager, an outside representative). A participant's account stays on its
    # participation (``Participant.user``); ``zev.access.party_accounts`` reads
    # both. An account linked here gets no rights by itself: the issuer and
    # representative roles make it a manager (ADR 0028, amended), a grant gives
    # anything else.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="parties",
        help_text="The party's own account, when it is not a participant",
    )
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="parties")
    # What lists sort by: the organisation's name or the person's last name.
    sort_name = models.CharField(max_length=200, blank=True, editable=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_name", "first_name", "id"]
        verbose_name_plural = "parties"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(team__isnull=True) | models.Q(kind="organisation"), name="team_only_on_organisation",
            ),
        ]

    @classmethod
    def available(cls):
        """Contact and role selection must never reuse an archived placeholder."""
        return cls.objects.exclude(participations__anonymized_at__isnull=False)

    def clean(self):
        super().clean()
        if self.kind == PartyKind.ORGANISATION and not self.organisation_name.strip():
            raise ValidationError({"organisation_name": "An organisation needs a name."})
        if self.kind == PartyKind.PERSON and not self.last_name.strip():
            raise ValidationError({"last_name": "A person needs a last name."})
        if self.user_id and self.roles.filter(role__in=MANAGING_ROLES).exists():
            previous = Party.objects.filter(pk=self.pk).values_list("user_id", flat=True).first()
            if previous != self.user_id:
                from .services import validate_account_login

                validate_account_login(self.user)

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.sort_name = self.compute_sort_name()
        update_fields = kwargs.get("update_fields")
        if self.user_id and (update_fields is None or {"user", "user_id"}.intersection(update_fields)):
            previous = Party.objects.select_for_update().filter(pk=self.pk).values("user_id").first()
            if previous is not None and previous["user_id"] != self.user_id:
                from .services import protect_account_login

                if self.roles.filter(role__in=MANAGING_ROLES).exists():
                    self.user = protect_account_login(self.user)
        if update_fields is not None and "sort_name" not in update_fields:
            kwargs["update_fields"] = [*update_fields, "sort_name"]
        super().save(*args, **kwargs)

    def compute_sort_name(self) -> str:
        if self.kind == PartyKind.ORGANISATION:
            return self.organisation_name.strip()
        return self.last_name.strip()

    @property
    def person_name(self) -> str:
        title_display = self.get_title_display() if self.title else ""
        return f"{title_display} {self.first_name} {self.last_name}".strip()

    @property
    def display_name(self) -> str:
        if self.kind == PartyKind.ORGANISATION:
            return self.organisation_name.strip()
        return self.person_name

    @property
    def name_lines(self) -> list[str]:
        lines = [self.display_name]
        if self.name_addition.strip():
            lines.append(self.name_addition.strip())
        return lines

    @property
    def qr_name(self) -> str:
        """The name on a QR bill: one line of at most 70 characters."""
        return " ".join(self.name_lines)[:QR_NAME_MAX_LENGTH].strip()

    def __str__(self):
        return self.display_name


def _facade_property(name):
    """A Participant attribute that reads and writes its party's field ``name``.

    A write is staged on the participant and lands on the party when the
    participant is saved, so ``Participant(first_name=…)`` and
    ``participant.city = …; participant.save()`` keep working.
    """

    def getter(self):
        pending = self.__dict__.get("_party_pending", {})
        if name in pending:
            return pending[name]
        party = self._party_or_none()
        if party is not None:
            return getattr(party, name)
        return Party._meta.get_field(name).get_default()

    def setter(self, value):
        self.__dict__.setdefault("_party_pending", {})[name] = value

    return property(getter, setter, doc=f"The party's ``{name}`` (read through, ADR 0028).")


class Participant(models.Model):
    """A party's billing relationship with a ZEV (#761, ADR 0028).

    What is about being billed lives here: the dates, the allocation weight,
    the meter assignments and invoices, the account link. Names, contact data
    and the address belong to the ``party``; the attributes of the same names
    on a participant read and write through to it (``PARTY_FACADE_FIELDS``).
    ORM lookups go through ``party__…``. Several participations may share one
    party — someone moving within a ZEV, a flat plus a business unit.
    """

    Title = PartyTitle

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="participants")
    party = models.ForeignKey(Party, on_delete=models.RESTRICT, related_name="participations")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="participations",
        help_text="Linked user account (optional)",
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    anonymized_at = models.DateTimeField(null=True, blank=True, editable=False)
    notes = models.TextField(blank=True)
    allocation_weight = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.0001"))],
        help_text=(
            "Unitless relative weight for splitting community-meter costs. "
            "Not a percentage, per-mille, or Wertquote."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ParticipantManager()

    class Meta:
        ordering = ["party__sort_name", "party__first_name", "id"]
        base_manager_name = "objects"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(anonymized_at__isnull=True) | models.Q(user__isnull=True),
                name="anonymized_participant_unlinked",
            ),
        ]

    for _name in PARTY_FACADE_FIELDS:
        locals()[_name] = _facade_property(_name)
    del _name

    def _party_or_none(self):
        if self.party_id is None:
            return None
        return self.party

    def get_title_display(self):
        title = self.title
        return PartyTitle(title).label if title in PartyTitle.values else title

    @property
    def full_name(self) -> str:
        """The name the participant is billed under (the party's display name)."""
        party = self._party_or_none()
        if party is None or self.__dict__.get("_party_pending"):
            return self._staged_party().display_name
        return party.display_name

    @property
    def display_name(self) -> str:
        return self.full_name

    @property
    def name_lines(self) -> list[str]:
        party = self._party_or_none()
        if party is None or self.__dict__.get("_party_pending"):
            return self._staged_party().name_lines
        return party.name_lines

    def _staged_party(self) -> Party:
        """An unsaved party with the current values, staged ones applied."""
        values = {name: getattr(self, name) for name in PARTY_FACADE_FIELDS}
        return Party(zev_id=self.zev_id, **values)

    def clean(self):
        super().clean()
        if errors := validity_date_errors(self.valid_from, self.valid_to):
            raise ValidationError(errors)
        if self.party_id is not None and self.zev_id is not None and self.party.zev_id != self.zev_id:
            raise ValidationError({"party": "The party belongs to another ZEV."})
        previous = Participant.objects.filter(pk=self.pk).values("user_id", "party_id").first()
        if (
            self.user_id and self.party_id
            and previous != {"user_id": self.user_id, "party_id": self.party_id}
            and self.party.roles.filter(role__in=MANAGING_ROLES).exists()
        ):
            from .services import validate_account_login

            validate_account_login(self.user)

    def save(self, *args, **kwargs):
        from .services import lock_participant_account, protect_account_login

        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = frozenset(update_fields)
            if not update_fields:
                return
        pending = self.__dict__.get("_party_pending", {}).copy()
        if update_fields is not None:
            # Facade names are party fields: written to the party below.
            facade = [name for name in update_fields if name in PARTY_FACADE_FIELDS]
            kwargs["update_fields"] = [name for name in update_fields if name not in PARTY_FACADE_FIELDS]
            for name in facade:
                pending.setdefault(name, getattr(self._party_or_none(), name, ""))
        with transaction.atomic():
            writes_links = update_fields is None or {"user", "user_id", "party", "party_id"}.intersection(update_fields)
            if not pending and update_fields and update_fields <= {"notes", "valid_from", "valid_to", "allocation_weight"}:
                # Guard the write itself against a concurrent departure. No need
                # to load or lock either link for membership-only changes.
                from . import access

                live = Participant.objects.using(kwargs.get("using") or self._state.db).filter(
                    pk=self.pk, anonymized_at__isnull=True,
                )
                if not live.update(**{name: getattr(self, name) for name in update_fields}):
                    raise ValidationError({"participant": "A removed or anonymised participant is read-only."})
                access.bump_generation()  # QuerySet.update bypasses the post_save receiver.
                return
            previous = lock_participant_account(self, for_save=True, update_fields=update_fields)
            if self.party_id is None:
                party = Party(zev_id=self.zev_id, **pending)
                party.save()
                self.party = party
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = [*kwargs["update_fields"], "party"]
            elif pending:
                party = self.party
                for name, value in pending.items():
                    setattr(party, name, value)
                party.save(update_fields=[*pending, "updated_at"])
            if kwargs.get("update_fields") == []:
                self.__dict__.pop("_party_pending", None)
                return
            if (
                self.user_id and writes_links
                and previous != {"user_id": self.user_id, "party_id": self.party_id}
                and self.party.roles.filter(role__in=MANAGING_ROLES).exists()
            ):
                self.user = protect_account_login(self.user)
            super().save(*args, **kwargs)
        self.__dict__.pop("_party_pending", None)

    def refresh_from_db(self, using=None, fields=None, from_queryset=None):
        if fields is None:
            self.__dict__.pop("_party_pending", None)
        else:
            facade = [name for name in fields if name in PARTY_FACADE_FIELDS]
            fields = [name for name in fields if name not in PARTY_FACADE_FIELDS]
            if facade and self.party_id is not None:
                self.party.refresh_from_db(using=using, fields=facade)
            if not fields:
                return
        super().refresh_from_db(using=using, fields=fields, from_queryset=from_queryset)
        if fields is None and self.party_id is not None and "party" in self._state.fields_cache:
            self.party.refresh_from_db(using=using)

    def __str__(self):
        return f"{self.full_name} ({self.zev.name})"


class ParticipantOnboardingToken(models.Model):
    """A reusable per-participant bearer link, valid for 30 days.

    Lets the mailed link double as the participant's way back in until they
    set a password of their own, which revokes it. The encrypted secret
    allows an operator to copy or resend the same link (ADR 0066).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participant = models.ForeignKey(
        Participant, on_delete=models.CASCADE, related_name="onboarding_tokens",
    )
    prefix = models.CharField(max_length=32, unique=True, db_index=True)
    secret_encrypted = models.TextField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            # One usable link per participant: concurrent copy/send requests
            # must serialize on this rather than minting two live links.
            models.UniqueConstraint(
                fields=["participant"],
                condition=models.Q(revoked_at__isnull=True),
                name="one_unrevoked_onboarding_token_per_participant",
            ),
        ]

    @property
    def secret(self):
        return stored_credentials.decrypt(self, self.secret_encrypted)

    @secret.setter
    def secret(self, value):
        self.secret_encrypted = stored_credentials.encrypt(self, value)

    def __str__(self):
        return f"{self.prefix} ({self.participant.full_name})"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and not self.is_expired


class Building(models.Model):
    """A site of a ZEV: where its metering points are (#890, ADR 0029).

    A participant's address is where its invoice goes; a building is where the
    meters are. Every metering point belongs to one building and a landowner
    role can name the building it owns. Not dated: a metering point's
    assignments already carry time. ``Zev.postal_code`` stays the grid
    connection's own postal code.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="buildings")
    name = models.CharField(max_length=200)
    address_line1 = models.CharField(max_length=200, blank=True)
    address_line2 = models.CharField(max_length=200, blank=True)
    postal_code = models.CharField(max_length=10, blank=True)
    city = models.CharField(max_length=100, blank=True)
    egid = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(999_999_999)],
        help_text="Federal building ID (EGID)",
    )
    notes = models.TextField(blank=True)
    latitude = models.DecimalField(
        max_digits=8, decimal_places=5, null=True, blank=True,
        validators=[MinValueValidator(Decimal("-90")), MaxValueValidator(Decimal("90"))],
        help_text="Where the plant is, for the production forecast. Sent rounded to two decimals.",
    )
    longitude = models.DecimalField(
        max_digits=8, decimal_places=5, null=True, blank=True,
        validators=[MinValueValidator(Decimal("-180")), MaxValueValidator(Decimal("180"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["zev", "egid"],
                condition=models.Q(egid__isnull=False),
                name="unique_building_egid_per_zev",
            ),
        ]

    @property
    def address_lines(self) -> list[str]:
        lines = [self.address_line1, self.address_line2, f"{self.postal_code} {self.city}".strip()]
        return [line for line in lines if line.strip()]

    def __str__(self):
        return self.name


class MeteringPointType(models.TextChoices):
    CONSUMPTION = "consumption", "Consumption"
    PRODUCTION = "production", "Production"
    BIDIRECTIONAL = "bidirectional", "Bidirectional (Consumption + Production)"


def normalize_secondary_meter_id(value) -> str | None:
    """Store absent/blank aliases as NULL; trim nonblank aliases."""
    if value is None:
        return None
    return str(value).strip() or None


class AmbiguousMeterIdentity(Exception):
    """A source ID matches several points; retain their IDs for reconciliation."""

    def __init__(self, identity: str, point_ids) -> None:
        super().__init__(f"Meter ID '{identity}' matches several metering points; refusing to guess.")
        self.identity = identity
        self.point_ids = list(point_ids)


def validate_meter_identities(*, meter_id: str, secondary_meter_id=None, exclude_pk=None, exclude_boundary_pk=None,
                              grid_meter=False) -> None:
    """Reject global identity collisions, excluding the edited point, without tenant details.

    A grid meter may be recorded as not imported: SDAT must skip it, because it is no internal point.
    """
    from metering.models import BoundaryMeter

    secondary = normalize_secondary_meter_id(secondary_meter_id)
    if secondary is not None and secondary == meter_id:
        raise ValidationError({"secondary_meter_id": "The secondary ID must differ from this point's own primary ID."})
    identities = {"meter_id": meter_id, "secondary_meter_id": secondary}
    values = [value for value in identities.values() if value is not None]
    matches = MeteringPoint.objects.exclude(pk=exclude_pk).filter(
        models.Q(meter_id__in=values) | models.Q(secondary_meter_id__in=values)
    ).values_list("meter_id", "secondary_meter_id")
    taken = {value for pair in matches for value in pair if value is not None}
    taken.update(BoundaryMeter.objects.exclude(pk=exclude_boundary_pk).filter(released=False, meter_id__in=values)
                 .values_list("meter_id", flat=True))
    errors = {
        field: "This meter ID is already in use."
        for field, value in identities.items() if value is not None and value in taken
    }
    if not grid_meter:
        skipped = set(NonImportedMeterId.objects.filter(meter_id__in=values).values_list("meter_id", flat=True))
        errors.update({
            field: "This ID is recorded as not imported from SDAT deliveries."
            for field, value in identities.items() if value in skipped
        })
    if errors:
        raise ValidationError(errors)


def resolve_metering_point(zev, source_id, *, for_update=False):
    """Resolve either identity within a ZEV, returning None if unknown and refusing ambiguity."""
    if not source_id:
        return None
    queryset = MeteringPoint.objects.filter(zev=zev).filter(
        models.Q(meter_id=source_id) | models.Q(secondary_meter_id=source_id)
    ).order_by("pk")
    if for_update:
        queryset = queryset.select_for_update()
    matches = list(queryset)
    if len(matches) > 1:
        raise AmbiguousMeterIdentity(source_id, [point.pk for point in matches])
    return matches[0] if matches else None


def find_ambiguous_meter_identities() -> list[dict]:
    """Report shared or self-redundant identities instance-wide without changing data."""
    by_identity = {}
    for pk, primary, secondary in MeteringPoint.objects.values_list(
        "pk", "meter_id", "secondary_meter_id"
    ).iterator():
        by_identity.setdefault(primary, []).append(pk)
        secondary = normalize_secondary_meter_id(secondary)
        if secondary is not None:
            by_identity.setdefault(secondary, []).append(pk)
    return [
        {"identity": identity, "kind": "shared" if len(set(point_ids)) > 1 else "redundant",
         "point_ids": sorted(set(point_ids))}
        for identity, point_ids in sorted(by_identity.items()) if len(point_ids) > 1
    ]


class MeteringPoint(models.Model):
    """A smart meter / metering point that belongs to a ZEV and can be assigned to participants over time."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="metering_points")
    meter_id = models.CharField(max_length=100, unique=True, help_text="Messpunktnummer / Meter ID (e.g. CH9876543210987000000000044440859)")
    secondary_meter_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        default=None,
        help_text=(
            "Alternative identity of the same physical meter, for example its second "
            "33-character SDAT-CH VSENationalID. Either ID matches on SDAT-CH import."
        ),
    )
    meter_type = models.CharField(
        max_length=20, choices=MeteringPointType.choices, default=MeteringPointType.CONSUMPTION
    )
    is_active = models.BooleanField(default=True)
    building = models.ForeignKey(Building, on_delete=models.RESTRICT, related_name="metering_points")
    location_description = models.CharField(
        max_length=200,
        blank=True,
        help_text="Unit within the building (flat, floor, common areas)",
    )
    has_behind_meter_generation = models.BooleanField(
        default=False,
        help_text=(
            "Generation (e.g. PV) sits behind this meter, so it records only the "
            "surplus fed in and the residual grid draw (net / surplus metering)."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["meter_id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(secondary_meter_id__isnull=True)
                | ~models.Q(secondary_meter_id=models.F("meter_id")),
                name="metering_point_secondary_differs_from_primary",
            ),
        ]

    def __str__(self):
        return self.meter_id

    @transaction.atomic
    def save(self, *args, **kwargs):
        from .locks import lock_meter_identities

        lock_meter_identities()
        previous = type(self).objects.select_for_update().filter(pk=self.pk).first()
        # Store blank aliases as NULL so they never collide under the unique constraint.
        update_fields = kwargs.get("update_fields")
        if update_fields is None or "secondary_meter_id" in update_fields:
            self.secondary_meter_id = normalize_secondary_meter_id(self.secondary_meter_id)
        if self.building_id is None and self.zev_id is not None:
            from .buildings import default_building

            self.building = default_building(self.zev)
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "building" not in update_fields:
                kwargs["update_fields"] = [*update_fields, "building"]
        def persisted(field):
            if previous is not None and update_fields is not None and field not in update_fields:
                return getattr(previous, field)
            return getattr(self, field)

        validate_meter_identities(
            meter_id=persisted("meter_id"),
            secondary_meter_id=persisted("secondary_meter_id"),
            exclude_pk=self.pk,
        )
        self.validate_history_changes(previous, update_fields)
        building_is_written = update_fields is None or bool({"building", "building_id", "zev", "zev_id"} & set(update_fields))
        if building_is_written and self.building_id and self.building.zev_id != self.zev_id:
            raise ValidationError({"building": "The building belongs to another ZEV."})
        super().save(*args, **kwargs)

    def has_reading_history(self):
        return (self.readings.exists() or self.quarantined_readings.exists()
                or self.supplementary_readings.exists() or self.supplementary_sources.exists())

    def validate_history_changes(self, previous, update_fields=None):
        if previous is None:
            return
        changed = {
            field: "Reading history must be removed before changing this field."
            for field in ("zev", "meter_type")
            if (update_fields is None or field in update_fields or f"{field}_id" in update_fields)
            and getattr(previous, f"{field}_id" if field == "zev" else field)
            != getattr(self, f"{field}_id" if field == "zev" else field)
        }
        if changed and previous.has_reading_history():
            raise ValidationError(changed)
        if changed and hasattr(previous, "reconciliation_profile"):
            raise GridConfigurationError(
                "boundary_reset_profile", changed, "Reset grid balance settings before changing this field.",
            )
        if "zev" in changed and previous.assignments.exists():
            raise ValidationError({"zev": "Remove assignment history before moving this metering point."})

    @transaction.atomic
    def delete(self, *args, **kwargs):
        from .locks import lock_meter_identities

        lock_meter_identities()
        point = type(self).objects.select_for_update().get(pk=self.pk)
        if point.has_reading_history():
            raise ValidationError("Remove the metering point's reading history before deleting it.")
        return super().delete(*args, **kwargs)

    def clean(self):
        # Normalize first so blank input validates as absent.
        self.secondary_meter_id = normalize_secondary_meter_id(self.secondary_meter_id)
        if not self._state.adding:
            self.validate_history_changes(type(self).objects.filter(pk=self.pk).first())
        if self.building_id and self.zev_id and self.building.zev_id != self.zev_id:
            raise ValidationError({"building": "The building belongs to another ZEV."})
        if self.meter_id:
            validate_meter_identities(
                meter_id=self.meter_id,
                secondary_meter_id=self.secondary_meter_id,
                exclude_pk=self.pk,
            )
        if self.has_behind_meter_generation and self.meter_type not in (
            MeteringPointType.BIDIRECTIONAL,
            MeteringPointType.PRODUCTION,
        ):
            raise ValidationError(
                {
                    "has_behind_meter_generation": (
                        "Only bidirectional or production metering points can have "
                        "generation behind the meter."
                    )
                }
            )
        if not self.has_behind_meter_generation and self.pk and self._has_history_source():
            raise ValidationError(
                {"has_behind_meter_generation": "Disconnect the energy data source first."}
            )

    def history_source(self):
        """The source that provides 15-minute history for this meter, or ``None``.

        Uses the prefetched ``supplementary_sources`` when present, so list serializers stay at
        one query.
        """
        return next((s for s in self.supplementary_sources.all() if s.provides_history), None)

    def live_source(self):
        """The source that provides live data for this meter, or ``None`` (same prefetch rule)."""
        return next((s for s in self.supplementary_sources.all() if s.provides_live), None)

    def _has_history_source(self) -> bool:
        return self.supplementary_sources.filter(provides_history=True).exists()


@receiver(pre_delete, sender=MeteringPoint)
def protect_archived_assignments(sender, instance, origin, using, **kwargs):
    """Guard instance and bulk meter deletes, leaving the whole-ZEV cascade intact."""
    if not isinstance(origin, MeteringPoint) and getattr(origin, "model", None) is not MeteringPoint:
        return
    assignments = instance.assignments.using(using)
    holder_ids = set(assignments.order_by().values_list("participant_id", flat=True))
    if not holder_ids:
        # A community restore clears assignments before deleting its meters.
        return
    # Match assignment edits: a joined FOR UPDATE can lock an assignment first
    # and deadlock with an editor already holding the participant.
    holders = Participant.objects.using(using).select_for_update().filter(pk__in=holder_ids).order_by("pk")
    markers = dict(holders.values_list("pk", "anonymized_at"))
    current = assignments.select_for_update().order_by("pk").values_list("participant_id", flat=True)
    if set(current) != markers.keys():
        raise ValidationError("Meter assignments changed. Refresh and try again.")
    if any(markers.values()):
        raise ValidationError("This meter has an assignment to an anonymised participant and must be retained.")


class NonImportedMeterId(models.Model):
    """An ID the grid operator delivers but nobody bills, such as a vZEV's virtual metering point.

    SDAT imports skip its blocks. It is deliberately no ``MeteringPoint``: totals include every
    point, so its energy would count twice. Communities record IDs independently of each other,
    but none may match a metering point anywhere (ADR 0042).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="non_imported_meter_ids")
    meter_id = models.CharField(
        max_length=33,
        validators=[RegexValidator(r"\A\S{33}\Z", "Enter all 33 characters of the ID, without spaces.")],
        help_text="The 33-character SDAT-CH VSENationalID to skip.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["meter_id", "id"]
        constraints = [
            models.UniqueConstraint(fields=["zev", "meter_id"], name="unique_non_imported_meter_id"),
        ]

    def __str__(self):
        return self.meter_id

    def clean(self):
        if MeteringPoint.objects.filter(
            models.Q(meter_id=self.meter_id) | models.Q(secondary_meter_id=self.meter_id)
        ).exists():
            raise ValidationError({"meter_id": "This ID belongs to a metering point, so its readings must be imported."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        from .locks import lock_meter_identities

        lock_meter_identities()
        self.clean()
        self.validate_constraints()
        super().save(*args, **kwargs)


class AllocationMode(models.TextChoices):
    """Whether an assignment's costs go to its holder alone or are split.

    ``COMMUNITY`` does not change who holds the metering point — the
    assignment's ``participant`` stays the holder of record for provenance,
    UI, and data-quality purposes (see ``AssignmentWindows.participant_on``).
    It changes only who pays: billing distributes the meter's costs across
    every eligible participant by ``Participant.allocation_weight`` instead
    of attributing them to the holder.
    """

    PERSONAL = "personal", "Personal"
    COMMUNITY = "community", "Community"


class MeteringPointAssignment(models.Model):
    """Temporal assignment of a metering point to a participant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metering_point = models.ForeignKey(
        MeteringPoint,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    participant = models.ForeignKey(
        Participant,
        on_delete=models.CASCADE,
        related_name="metering_point_assignments",
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    allocation_mode = models.CharField(
        max_length=10,
        choices=AllocationMode.choices,
        default=AllocationMode.PERSONAL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ValidityQuerySet.as_manager()

    class Meta:
        ordering = ["-valid_from", "-created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["metering_point", "participant", "valid_from"],
                name="uniq_metering_point_assignment_start",
            )
        ]

    def clean(self):
        self._validate_assignment_window(check_participant=True)

    def _validate_assignment_window(self, *, check_participant=False, using=None):
        """Reject reversed dates and overlapping assignments on the same meter."""
        if not self.metering_point_id or not self.valid_from:
            return
        start = self._meta.get_field("valid_from").to_python(self.valid_from)
        end = self._meta.get_field("valid_to").to_python(self.valid_to)
        errors = validity_date_errors(start, end)
        if check_participant and self.participant_id:
            if self.participant.zev_id != self.metering_point.zev_id:
                errors["participant"] = "Participant must belong to the same ZEV as the metering point."
            if start < self.participant.valid_from:
                errors["valid_from"] = (
                    f"Assignment valid_from cannot be before the participant's "
                    f"valid_from ({self.participant.valid_from})."
                )
            if end and self.participant.valid_to and end > self.participant.valid_to:
                errors["valid_to"] = (
                    f"Assignment valid_to cannot be after the participant's "
                    f"valid_to ({self.participant.valid_to})."
                )
        if errors:
            raise ValidationError(errors)

        existing = MeteringPointAssignment.objects.using(using).filter(metering_point_id=self.metering_point_id)
        if existing.exclude(pk=self.pk).active_during(start, end).exists():
            raise ValidationError("A metering point can only have one active assignment at a time.")

    def save(self, *args, **kwargs):
        """Check the window being written. Full validation also checks the holder."""
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        kwargs["using"] = using
        if kwargs.get("update_fields") is None:
            self._validate_assignment_window(using=using)
            return super().save(*args, **kwargs)

        fields = kwargs["update_fields"] = frozenset(kwargs["update_fields"])
        changed = fields & {"valid_from", "valid_to", "metering_point_id"}
        if "metering_point" in fields:
            changed = changed | {"metering_point_id"}
        if not changed:
            return super().save(*args, **kwargs)

        # Unwritten fields may be dirty or stale. Keep the stored bounds stable until the update.
        with transaction.atomic(using=using):
            current = type(self).objects.using(using).select_for_update().get(pk=self.pk)
            for field in changed:
                setattr(current, field, getattr(self, field))
            current._validate_assignment_window(using=using)
            return super().save(*args, **kwargs)

    def __str__(self):
        valid_to = self.valid_to.isoformat() if self.valid_to else "open"
        return f"{self.metering_point.meter_id} → {self.participant.full_name} ({self.valid_from} - {valid_to})"


class ZevAccessRole(models.TextChoices):
    MANAGER = "manager", "Manager"
    VIEWER = "viewer", "Viewer"


class TeamAccessOffer(models.Model):
    """One-use terms. Only acceptance creates a grant or links an organisation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="offers")
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="team_offers")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    role = models.CharField(max_length=10, choices=ZevAccessRole.choices)
    valid_from = models.DateField(null=True)
    valid_to = models.DateField(null=True)
    expires_on = models.DateField()
    # Snapshots, never live links. Recheck the target under lock on acceptance.
    replaces_id = models.UUIDField(null=True)
    organisation_id = models.UUIDField(null=True)
    organisation_name = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "zev"], name="one_team_offer_per_zev")]


class ZevAccessGrant(models.Model):
    """An account's right to manage or view one ZEV, for a dated window (#761).

    Replaces the platform-wide ``zev_owner`` role and the former ``Zev.owner`` as the
    answer to "may this account act on this ZEV" (ADR 0027). A ``manager`` has
    today's owner rights. A ``viewer`` reads community data and reports.
    Participant data exports require management access (ADR 0050).
    The window is inclusive at both ends, like
    ``MeteringPointAssignment`` (ADR 0001); ``valid_to`` null is open-ended.
    Revoking ends the window yesterday (or deletes a grant that never took
    effect), and a role change ends one grant and opens another, so the rows
    are the history of who could act on the ZEV and when. Read through
    ``zev.access``, never directly by views.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="access_grants")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="zev_grants",
    )
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.CASCADE, related_name="zev_grants")
    role = models.CharField(max_length=10, choices=ZevAccessRole.choices)
    valid_from = models.DateField(default=timezone.localdate)
    valid_to = models.DateField(null=True, blank=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="+",
        help_text="Who granted it; empty for grants created by migration or by owning the ZEV.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["zev_id", "role", "user_id", "valid_from", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["zev", "user"],
                condition=models.Q(valid_to__isnull=True),
                name="one_open_zev_grant_per_user",
            ),
            models.UniqueConstraint(
                fields=["zev", "team"], condition=models.Q(valid_to__isnull=True), name="one_open_zev_grant_per_team",
            ),
            models.CheckConstraint(
                condition=(models.Q(user__isnull=False, team__isnull=True)
                           | models.Q(user__isnull=True, team__isnull=False)),
                name="zev_grant_exactly_one_recipient",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=models.F("valid_from")),
                name="zev_grant_valid_window",
            ),
        ]
        indexes = [models.Index(fields=["user", "valid_to"], name="zev_grant_user_valid_to")]

    def __str__(self):
        return f"{self.user or self.team} {self.role} {self.zev.name}"

    def clean(self):
        super().clean()
        if self._state.adding and self.user_id:
            from .services import validate_account_login

            validate_account_login(self.user)

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.team_id:
            Team.objects.select_for_update().get(pk=self.team_id)
        elif self.user_id:
            if self._state.adding:
                from .services import protect_account_login

                self.user = protect_account_login(self.user)
            else:
                type(self.user).objects.locked().get(pk=self.user_id)
        if not self._state.adding:
            previous = ZevAccessGrant.objects.filter(pk=self.pk).values("zev_id", "user_id", "team_id").first()
            if previous is None:
                raise ValidationError("This grant was removed in the meantime.")
            if previous != {"zev_id": self.zev_id, "user_id": self.user_id, "team_id": self.team_id}:
                raise ValidationError("A grant cannot change its ZEV or account. Revoke it and create a new grant.")
        super().save(*args, **kwargs)


class PartyRole(models.TextChoices):
    ISSUER = "issuer", "Issuer"
    REPRESENTATIVE = "representative", "Representative"
    LANDOWNER = "landowner", "Landowner"


# Roles held by at most one party on any day.
SINGLE_HOLDER_ROLES = (PartyRole.ISSUER, PartyRole.REPRESENTATIVE)

# Roles whose holder manages the ZEV in openZEV while it holds them (ADR 0028,
# amended): the party's accounts get manager rights, derived in ``zev.access``
# rather than stored as grants. A landowner gets nothing by its role.
MANAGING_ROLES = (PartyRole.ISSUER, PartyRole.REPRESENTATIVE)


class ZevPartyRole(models.Model):
    """A party's role in a ZEV for a dated window (#761, ADR 0028).

    ``issuer``: whom the ZEV's documents are from (name and address on
    invoices, the QR creditor, the contract's counterparty); ``representative``:
    who acts for the ZEV toward the grid operator; ``landowner``: an owner of
    the land or building. Issuer and representative have at most one holder on
    any day, landowners any number. The window is inclusive at both ends, as in
    ADR 0001; ``valid_to`` null is open-ended. Issuer and representative accounts
    derive manager access for the role's window. Written through
    ``zev.parties``, which keeps the windows of a single-holder role apart.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="party_roles")
    party = models.ForeignKey(Party, on_delete=models.CASCADE, related_name="roles")
    role = models.CharField(max_length=20, choices=PartyRole.choices)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    # The building or plot a landowner owns (#890); null is "not specified".
    building = models.ForeignKey(
        Building, on_delete=models.SET_NULL, null=True, blank=True, related_name="landowner_roles"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["role", "-valid_from", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=models.F("valid_from")),
                name="party_role_window_order",
            ),
            models.UniqueConstraint(
                fields=["zev", "role"],
                condition=models.Q(valid_to__isnull=True, role__in=["issuer", "representative"]),
                name="one_open_single_holder_role",
            ),
            # A party holds a role once while it is open, and a landowner once
            # per building (#890). Two constraints rather than one with
            # ``nulls_distinct=False``, which SQLite and PostgreSQL before 15
            # silently skip.
            models.UniqueConstraint(
                fields=["zev", "party", "role", "building"],
                condition=models.Q(valid_to__isnull=True, building__isnull=False),
                name="one_open_role_per_party_building",
            ),
            models.UniqueConstraint(
                fields=["zev", "party", "role"],
                condition=models.Q(valid_to__isnull=True, building__isnull=True),
                name="one_open_role_per_party_without_building",
            ),
        ]

    def clean(self):
        super().clean()
        if self.party_id and self.zev_id and self.party.zev_id != self.zev_id:
            raise ValidationError({"party": "The party belongs to another ZEV."})
        if self.building_id:
            if self.role != PartyRole.LANDOWNER:
                raise ValidationError({"building": "Only a landowner role names a building."})
            if self.zev_id and self.building.zev_id != self.zev_id:
                raise ValidationError({"building": "The building belongs to another ZEV."})

    def __str__(self):
        return f"{self.party} {self.role} {self.valid_from}–{self.valid_to or ''}"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self._state.adding:
            previous = ZevPartyRole.objects.filter(pk=self.pk).values("zev_id", "party_id", "role").first()
            if previous is None:
                raise ValidationError("This role was removed in the meantime.")
            if previous != {"zev_id": self.zev_id, "party_id": self.party_id, "role": self.role}:
                raise ValidationError("A role cannot change its ZEV, party or kind. End it and assign a new role.")
        elif self.role in MANAGING_ROLES:
            from .access import party_accounts
            from .services import protect_account_login

            party = Party.objects.select_for_update().get(pk=self.party_id)
            for user in sorted(party_accounts(party), key=lambda user: user.pk):
                protect_account_login(user)
        super().save(*args, **kwargs)


class PvPlane(models.Model):
    """One roof plane of the plant behind a producing metering point (SPEC-2026-live-energy-data §4.3).

    A plant on an east and a west roof has two. The production forecast sums one estimate per plane.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metering_point = models.ForeignKey(MeteringPoint, on_delete=models.CASCADE, related_name="pv_planes")
    label = models.CharField(max_length=100, blank=True, default="")
    peak_power_kwp = models.DecimalField(
        max_digits=7, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("10000"))],
    )
    tilt_deg = models.PositiveSmallIntegerField(
        validators=[MaxValueValidator(90)], help_text="0 is flat, 90 is vertical."
    )
    azimuth_deg = models.SmallIntegerField(
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
        help_text="0 is south, -90 east, 90 west, +-180 north.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.label or 'Plane'} ({self.peak_power_kwp} kWp)"

    def clean(self):
        errors = {}
        if self.metering_point_id:
            if self.metering_point.meter_type not in (MeteringPointType.PRODUCTION, MeteringPointType.BIDIRECTIONAL):
                errors["metering_point"] = "Only a producing metering point has PV planes."
            others = PvPlane.objects.filter(metering_point_id=self.metering_point_id).exclude(pk=self.pk)
            if others.count() >= settings.PV_PLANES_MAX_PER_METERING_POINT:
                errors["metering_point"] = (
                    f"A metering point has at most {settings.PV_PLANES_MAX_PER_METERING_POINT} PV planes."
                )
        if errors:
            raise ValidationError(errors)
