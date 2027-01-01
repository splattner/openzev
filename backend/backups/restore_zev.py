"""Restore one community alongside live data (backup and restore spec §6.6).

Update an existing ZEV in place. Deleting it would clear audit references
and users' preferred ZEVs (ADR 0023). Preserve current grants and audit
history. Match archived account references by email or username. Unresolved
references become null, which fails on required links such as the creator
of an analytics token. Restored issuer and representative roles can confer
management access, so protect linked accounts before commit.

Recheck the preview under lock before replacing any data. Only loss or
rollback of issued records (sent or paid invoices, contract issues and
delivered documents) can be forced. Conflicting meter IDs, missing external
references, required login setup and concurrent exports or restores block
the operation even with ``force``.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import BinaryIO

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models, DatabaseError, IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from invoices.bank_balances import BankSnapshot
from zev.models import MANAGING_ROLES
from zev.services import has_independent_login_credentials, is_pending_invitation, protect_account_login


from config.logging import Event
from . import archive
from .registry import ZEV_SECTIONS
from .restore import (
    MediaUndo,
    RestoreError,
    RestoreReport,
    _load_member,
    _reconcile_sequences,
    _records,
    _restore_media,
    _validate_boundary,
    check_migrations,
)

logger = logging.getLogger(__name__)

# The trail and the access grants are never restored (see the module
# docstring); their sections are skipped.
_KEPT_SECTIONS = frozenset({"audit_events", "access_grants"})
_LOCKED_STATUSES = ("sent", "paid")
_MAX_LISTED = 20


class RestoreRefused(RestoreError):
    """The restore was refused by its own rules; ``plan`` says why."""

    def __init__(self, message: str, plan: dict):
        super().__init__(message)
        self.plan = plan


@dataclass
class ArchiveFacts:
    """What the plan needs from the archive, read without loading a single row."""

    zev_id: str
    zev_name: str
    users: list[dict]
    invoices: dict[str, str]  # invoice id → status
    contract_issue_ids: set[str]
    delivered_document_ids: set[str]
    meter_ids: set[str]
    external: dict[str, set[str]] = field(default_factory=dict)  # model label → referenced ids
    managing_user_ids: set[int] = field(default_factory=set)  # backed-up users linked to an issuer/representative party
    counts: dict[str, int] = field(default_factory=dict)  # section → rows in the backup
    bank: BankSnapshot = field(default_factory=BankSnapshot)
    media_files: int = 0
    media_missing: int = 0


@dataclass
class ZevRestoreResult:
    plan: dict
    report: RestoreReport | None = None
    safety_backup_id: str | None = None


# ── what the archive says ────────────────────────────────────────────────────

def _raw_records(zf, member: str):
    """JSON lines of a member as dicts. Cheaper than deserializing when only a few fields matter."""
    with zf.open(member) as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _foreign_keys_outside_scope() -> dict[str, list]:
    """Model label → its foreign keys to rows that are neither this community's nor an account.

    Those rows (price sources) belong to the instance; a restore must find them
    already there, since it does not create them.
    """
    in_scope = {part.label for _, parts in ZEV_SECTIONS for part in parts}
    user_model = get_user_model()
    found: dict[str, list] = {}
    for _, parts in ZEV_SECTIONS:
        for part in parts:
            model = apps.get_model(part.label)
            fields = [
                f for f in model._meta.concrete_fields
                if f.is_relation and f.related_model._meta.label not in in_scope and f.related_model is not user_model
            ]
            if fields:
                found[part.label] = fields
    return found


def read_facts(zf, manifest: dict, entry: dict) -> ArchiveFacts:
    zev_id = entry["id"]
    base = f"zevs/{zev_id}"

    zev_record = next(_raw_records(zf, f"{base}/zev.jsonl"))
    refs = json.loads(zf.read(f"{base}/account_refs.json"))

    facts = ArchiveFacts(
        zev_id=zev_id,
        zev_name=zev_record["fields"].get("name", ""),
        users=refs.get("users", []),
        invoices={},
        contract_issue_ids=set(),
        delivered_document_ids=set(),
        meter_ids=set(),
        counts=dict(entry["counts"]),
        media_files=entry.get("media", {}).get("files", 0),
        media_missing=len(entry.get("media", {}).get("missing", [])),
    )

    external = _foreign_keys_outside_scope()
    wanted = {"participants", "metering_points", "tariffs", "invoices", "contract_issues", "delivered_documents"}
    links: list[tuple[str, int]] = []  # (party pk, user id)
    managing_parties: set[str] = set()
    for name, parts in ZEV_SECTIONS:
        if name not in wanted:
            continue
        for record in _raw_records(zf, f"{base}/{name}.jsonl"):
            label = record["model"]
            # ``json`` gives the model label lower-cased (``invoices.invoice``).
            canonical = next((p.label for p in parts if p.label.lower() == label), None)
            if canonical is None:
                continue
            fields = record["fields"]
            if canonical == "invoices.Invoice":
                facts.invoices[record["pk"]] = fields.get("status", "")
            elif canonical == "invoices.BankTransaction":
                facts.bank.rows[record["pk"]] = fields
            elif canonical == "invoices.ItemisedBankEntry":
                facts.bank.details.add((fields["entry_key"], fields["detail_key"], fields["transferred_cover"]))
            elif canonical == "invoices.Payment" and fields.get("bank_transaction"):
                facts.bank.payments[fields["bank_transaction"]] += Decimal(fields["amount_chf"])
            elif canonical == "invoices.ContractIssue":
                facts.contract_issue_ids.add(record["pk"])
            elif canonical == "inbox.DeliveredDocument":
                facts.delivered_document_ids.add(record["pk"])
            elif canonical == "zev.MeteringPoint" or (canonical == "metering.BoundaryMeter" and not fields.get("released")):
                facts.meter_ids.update(value for value in (fields.get("meter_id"), fields.get("secondary_meter_id")) if value)
            elif canonical in ("zev.Party", "zev.Participant") and fields.get("user") is not None:
                links.append((str(record["pk"] if canonical == "zev.Party" else fields["party"]), fields["user"]))
            elif canonical == "zev.ZevPartyRole" and fields.get("role") in MANAGING_ROLES:
                managing_parties.add(str(fields["party"]))
            for fk in external.get(canonical, []):
                if canonical == "zev.Party" and fk.name == "team":
                    continue
                value = fields.get(fk.name)
                if value is not None:
                    facts.external.setdefault(fk.related_model._meta.label, set()).add(str(value))
    facts.managing_user_ids = {user_id for party, user_id in links if party in managing_parties}
    return facts


# ── what the instance says ───────────────────────────────────────────────────

def resolve_accounts(users: list[dict]) -> tuple[dict[int, int | None], list[str]]:
    """Map each backed-up user id to whoever has that email (else username) now.

    Never creates or changes an account. A reference nobody matches — or that
    matches more than one account, which cannot be resolved safely — maps to
    ``None`` and is reported by name.
    """
    user_model = get_user_model()
    mapping: dict[int, int | None] = {}
    missing: list[str] = []
    for ref in users:
        found = []
        if ref.get("email"):
            found = list(user_model.objects.filter(email__iexact=ref["email"]).values_list("pk", flat=True)[:2])
        if not found and ref.get("username"):
            found = list(user_model.objects.filter(username=ref["username"]).values_list("pk", flat=True)[:2])
        if len(found) == 1:
            mapping[ref["id"]] = found[0]
        else:
            mapping[ref["id"]] = None
            label = ref.get("email") or ref.get("username") or f"user {ref['id']}"
            missing.append(f"{label} (ambiguous)" if len(found) > 1 else label)
    return mapping, missing


def _listed(items: list[str]) -> list[str]:
    return items[:_MAX_LISTED] + ([f"and {len(items) - _MAX_LISTED} more"] if len(items) > _MAX_LISTED else [])


def _conflict(kind: str, detail: str, *, overridable: bool) -> dict:
    return {"kind": kind, "detail": detail, "overridable": overridable}


def evaluate(facts: ArchiveFacts, *, force: bool, exclude_job=None, lock=False) -> dict:
    """The plan: what a restore would replace, who it would relink, and what stands in its way."""
    zev_model = apps.get_model("zev.Zev")
    zev = zev_model.objects.filter(pk=facts.zev_id).first()
    mapping, missing = resolve_accounts(facts.users)

    sections: dict[str, dict] = {}
    for name, parts in ZEV_SECTIONS:
        current = sum(
            apps.get_model(part.label)._base_manager.filter(**{part.lookup: facts.zev_id}).count() for part in parts
        )
        sections[name] = {"backup": facts.counts.get(name, 0), "current": current, "kept": name in _KEPT_SECTIONS}

    conflicts: list[dict] = []

    # A restore must neither re-enable a past delegation nor silently remove a live one.
    # Explicit unlinking applies the usual last-manager and audit checks.
    linked = apps.get_model("zev.Party").objects.filter(zev_id=facts.zev_id, team__isnull=False)
    conflicts += [_conflict("team_link", name, overridable=False)
                  for name in _listed(list(linked.order_by("pk").values_list("organisation_name", flat=True)))]

    # Overridable: things a restore would destroy or roll back that were issued to someone.
    # The displayed lists are capped. Bind consent to every affected record,
    # including changes of status and replacements with the same label.
    losses = []
    invoice_model = apps.get_model("invoices.Invoice")
    deleted, reverted = [], []
    for row in invoice_model._base_manager.filter(zev_id=facts.zev_id, status__in=_LOCKED_STATUSES).values(
        "pk", "status", "invoice_number"
    ):
        key = str(row["pk"])
        if facts.invoices.get(key) != row["status"]:
            losses.append(("invoice", key, row["status"], facts.invoices.get(key)))
        if key not in facts.invoices:
            deleted.append(f"{row['invoice_number']} ({row['status']})")
        elif facts.invoices[key] != row["status"]:
            reverted.append(f"{row['invoice_number']} ({row['status']} → {facts.invoices[key]})")
    conflicts += [_conflict("sent_invoice_deleted", d, overridable=True) for d in _listed(deleted)]
    conflicts += [_conflict("sent_invoice_reverted", d, overridable=True) for d in _listed(reverted)]

    contract_model = apps.get_model("invoices.ContractIssue")
    lost_contracts = []
    for row in contract_model._base_manager.filter(zev_id=facts.zev_id).values("pk", "document_number", "version"):
        if str(row["pk"]) not in facts.contract_issue_ids:
            losses.append(("contract", str(row["pk"]), row["version"]))
            lost_contracts.append(f"{row['document_number']} (v{row['version']})")
    conflicts += [_conflict("contract_issue_deleted", d, overridable=True) for d in _listed(lost_contracts)]

    # Delivered to a participant, so the restore would take back something they already hold.
    document_model = apps.get_model("inbox.DeliveredDocument")
    lost_documents = []
    for row in document_model._base_manager.filter(zev_id=facts.zev_id).values("pk", "title", "kind"):
        if str(row["pk"]) not in facts.delivered_document_ids:
            losses.append(("document", str(row["pk"])))
            lost_documents.append(f"{row['title']} ({row['kind']})")
    conflicts += [_conflict("delivered_document_deleted", d, overridable=True) for d in _listed(lost_documents)]

    # Hard: forcing these would corrupt something else.
    if facts.bank.conflicts(facts.zev_id, lock=lock):
        conflicts.append(_conflict("bank_payment_conflict", "Conflict on a shared bank account", overridable=False))

    point_model = apps.get_model("zev.MeteringPoint")
    stolen = [
        f"{row['meter_id']} → {row['zev__name']}"
        for row in point_model._base_manager.filter(
            models.Q(meter_id__in=facts.meter_ids) | models.Q(secondary_meter_id__in=facts.meter_ids)
        )
        .exclude(zev_id=facts.zev_id).values("meter_id", "zev__name")
    ]
    stolen.extend(
        f"{row['meter_id']} → {row['zev__name']}"
        for row in apps.get_model("metering.BoundaryMeter").objects.filter(released=False, meter_id__in=facts.meter_ids)
        .exclude(zev_id=facts.zev_id).values("meter_id", "zev__name")
    )
    conflicts += [_conflict("meter_id_owned_by_other_zev", d, overridable=False) for d in _listed(stolen)]

    for label, ids in sorted(facts.external.items()):
        model = apps.get_model(label)
        present = {str(pk) for pk in model._base_manager.filter(pk__in=ids).values_list("pk", flat=True)}
        gone = sorted(ids - present)
        conflicts += [
            _conflict("referenced_row_missing", f"{model._meta.verbose_name}: {pk}", overridable=False)
            for pk in gone[:_MAX_LISTED]
        ]

    # Check independent sign-in before restoring a role that grants management access.
    relinked = {mapping.get(user_id) for user_id in facts.managing_user_ids} - {None}
    without_login = [
        user.email or user.username
        for user in get_user_model().objects.filter(pk__in=relinked, independent_login_required=False).order_by("pk")
        if not has_independent_login_credentials(user) and not is_pending_invitation(user)
    ]
    conflicts += [_conflict("login_setup_required", d, overridable=False) for d in _listed(without_login)]

    export_model = apps.get_model("exports.ExportJob")
    if export_model._base_manager.filter(zev_id=facts.zev_id, status__in=("queued", "running")).exists():
        conflicts.append(_conflict("export_in_progress", "an export is queued or running", overridable=False))

    restore_model = apps.get_model("backups.RestoreJob")
    busy = restore_model._base_manager.filter(target_zev_id=facts.zev_id, status__in=("queued", "running"))
    if exclude_job is not None:
        if lock and not busy.select_for_update().filter(pk=exclude_job, status="running").exists():
            raise RestoreError("The restore is no longer running.")
        busy = busy.exclude(pk=exclude_job)
    if busy.exists():
        conflicts.append(_conflict("restore_in_progress", "another restore of this community is running", overridable=False))

    blocked = any(not c["overridable"] for c in conflicts) or (bool(conflicts) and not force)
    return {
        "zev": {
            "id": facts.zev_id,
            "name": facts.zev_name,
            "exists_now": zev is not None,
            "current_name": zev.name if zev is not None else "",
        },
        "sections": sections,
        "accounts": {"relink": sum(1 for v in mapping.values() if v is not None), "missing": missing},
        "media": {"files": facts.media_files, "missing": facts.media_missing},
        "conflicts": conflicts,
        "loss_digest": hashlib.sha256(json.dumps(sorted(losses)).encode()).hexdigest(),
        "blocked": blocked,
        "safety_backup_id": None,
        "restored": None,
    }


def _check_plan(plan: dict, preview: dict | None, *, force: bool) -> None:
    if preview is not None and (
        plan["zev"] != preview["zev"] or (force and plan["loss_digest"] != preview["loss_digest"])
    ):
        plan["blocked"] = True
        raise RestoreRefused("The community or affected records changed since the preview. Preview the restore again.", plan)
    if plan["blocked"]:
        raise _refusal(plan)


def _refusal(plan: dict) -> RestoreRefused:
    hard = sum(1 for c in plan["conflicts"] if not c["overridable"])
    soft = sum(1 for c in plan["conflicts"] if c["overridable"])
    if hard:
        message = f"The restore was refused: {hard} problem(s) cannot be overridden. See the plan."
    else:
        message = f"The restore was refused: it would delete or roll back {soft} issued record(s). Review the plan, then restore with force."
    return RestoreRefused(message, plan)


# ── applying ─────────────────────────────────────────────────────────────────

def _scoped_parts() -> list[tuple[str, tuple]]:
    """``(section, parts)`` for every section that is restored, in load order — the trail is not."""
    return [(name, parts) for name, parts in ZEV_SECTIONS if name not in _KEPT_SECTIONS]


def _clear_zev(zev_id: str, contract_issue_ids: set[str]) -> None:
    """Delete the community's rows, dependants first — but neither its own row nor its audit trail.

    Issued contracts outlive a deleted community with no community (``SET NULL``),
    so recreating it would collide with them on primary key. The ones the backup
    also holds are replaced by that copy, which is a relink, not a loss.
    """
    apps.get_model("invoices.ContractIssue")._base_manager.filter(
        zev__isnull=True, pk__in=contract_issue_ids
    ).delete()
    for name, parts in reversed(_scoped_parts()):
        for part in reversed(parts):
            if part.label == "zev.Zev":
                continue
            apps.get_model(part.label)._base_manager.filter(**{part.lookup: zev_id}).delete()


def _account_transform(model, mapping: dict[int, int | None]):
    """A per-record hook that points user foreign keys at today's accounts."""
    user_model = get_user_model()
    fields = [f for f in model._meta.concrete_fields if f.is_relation and f.related_model is user_model]
    if not fields:
        return None

    def transform(instance) -> None:
        # A scoped restore must never re-enable an old cross-ZEV delegation.
        if instance._meta.label == "zev.Party":
            instance.team_id = None
        for fk in fields:
            old = getattr(instance, fk.attname)
            if old is None:
                continue
            setattr(instance, fk.attname, mapping.get(old))

    return transform


def _load_zev_row(zf, member: str, transform, report: RestoreReport, *, write: bool) -> None:
    """Replace the community's own row in place (update if it exists, insert if not)."""
    count = 0
    for record in _records(zf, member, frozenset({"zev.Zev"})):
        instance = record.object
        if transform is not None:
            transform(instance)
        if write:
            # ``raw`` keeps the stored timestamps and updates the row when it is
            # there — the reason a per-ZEV restore never deletes it.
            instance.save_base(raw=True)
        count += 1
    if count != 1:
        raise RestoreError(f"{member} must hold exactly one community, but holds {count}.")
    report.counts["zev.Zev"] = 1


def _apply(zf, manifest, facts, report: RestoreReport, referenced: set[str], *, write: bool):
    zev_id = facts.zev_id
    base = f"zevs/{zev_id}"
    mapping, _ = resolve_accounts(facts.users)
    zev_model = apps.get_model("zev.Zev")
    for name, parts in _scoped_parts():
        member = f"{base}/{name}.jsonl"
        expected = manifest["members"][member]["models"]
        if name == "zev":
            transform = _account_transform(zev_model, mapping)
            _load_zev_row(zf, member, transform, report, write=write)
            continue
        allowed = frozenset(part.label for part in parts)
        # One hook per section: every model in it that has an account link gets remapped.
        transforms = {p.label: _account_transform(apps.get_model(p.label), mapping) for p in parts}

        def transform(instance, transforms=transforms):
            hook = transforms.get(instance._meta.label)
            if hook is not None:
                hook(instance)

        _load_member(zf, member, allowed, expected, report, referenced, write=write, transform=transform)


def _verify_counts(zev_id: str, report: RestoreReport) -> None:
    for _, parts in _scoped_parts():
        for part in parts:
            expected = report.counts.get(part.label, 0)
            actual = apps.get_model(part.label)._base_manager.filter(**{part.lookup: zev_id}).count()
            if actual != expected:
                raise RestoreError(f"{part.label}: loaded {expected} rows but the community holds {actual}.")


def restore_zev(
    source: BinaryIO,
    zev_id: str,
    *,
    dry_run: bool = False,
    force: bool = False,
    preview: dict | None = None,
    safety_backup: Callable[[], str | None] | None = None,
    exclude_job=None,
    publish: Callable[[dict], None] | None = None,
    progress: Callable[[str], None] = lambda message: None,
) -> ZevRestoreResult:
    """Restore one community from the backup in ``source``.

    ``dry_run`` returns the plan — including refusals, unraised — and reads every
    record for schema fit, but writes nothing. Otherwise a refusal raises
    ``RestoreRefused``. ``safety_backup`` runs after the plan passes and before
    the first write; it returns the id of a backup of the community as it is now
    (or ``None`` when it does not exist yet), and if it raises nothing is written.
    For a real restore, ``publish`` records the outcome in the replacement transaction.
    """
    zev_id = str(zev_id)
    with archive.open_archive(source) as zf:
        progress("Verifying the archive…")
        manifest = archive.verify_open_archive(zf)["manifest"]
        entry = next((z for z in manifest["zevs"] if z["id"] == zev_id), None)
        if entry is None:
            raise RestoreError("This backup does not contain that community.")
        check_migrations(manifest, single_community=True)

        progress("Planning…")
        facts = read_facts(zf, manifest, entry)
        plan = evaluate(facts, force=force, exclude_job=exclude_job)
        plan["backup"] = {
            "created_at": manifest.get("created_at"),
            "scope": manifest["scope"],
            "instance_name": manifest.get("instance_name", ""),
            "openzev_version": manifest.get("openzev_version", ""),
        }

        report = RestoreReport(dry_run=dry_run, manifest=manifest)
        if dry_run:
            # Read every record so a section the schema cannot hold is found now.
            _apply(zf, manifest, facts, report, set(), write=False)
            plan["restored"] = None
            return ZevRestoreResult(plan=plan, report=report)

        _check_plan(plan, preview, force=force)

        safety_id = None
        if safety_backup is not None and plan["zev"]["exists_now"]:
            progress("Taking a safety backup of the community as it is now…")
            safety_id = safety_backup()
        plan["safety_backup_id"] = safety_id

        referenced: set[str] = set()
        undo = MediaUndo()
        zev_model = apps.get_model("zev.Zev")
        try:
            with transaction.atomic():
                from zev.locks import lock_meter_identities
                from zev.models import MeteringPoint, validate_meter_identities

                lock_meter_identities()
                # The row lock serializes this with anything else that locks the
                # community (contract issuance does) for the whole restore.
                zev_model.objects.select_for_update().filter(pk=zev_id).first()
                fresh = evaluate(facts, force=force, exclude_job=exclude_job, lock=True)
                # Direct API and CLI restores still recheck the losses seen before copying.
                expected = preview or plan.copy()
                plan.update(fresh, safety_backup_id=safety_id)
                _check_plan(plan, expected, force=force)
                if safety_backup is not None and plan["zev"]["exists_now"] and not safety_id:
                    raise RestoreError("The community exists without a safety backup. Preview the restore again.")

                progress("Replacing the community's data…")
                # Invalidate pending work and mappings against the pre-restore identities.
                from metering.reception.routing import invalidate_for_restore

                invalidate_for_restore(zev_id)
                _clear_zev(zev_id, facts.contract_issue_ids)
                _apply(zf, manifest, facts, report, referenced, write=True)
                for pk, (total, local) in facts.bank.restored_shares.items():
                    apps.get_model("invoices.BankTransaction").objects.filter(zev_id=zev_id, pk=pk).update(
                        transferred_total_chf=total, transferred_local_chf=local,
                    )
                # This archive predates any later factor reset. A community
                # restore cannot attest to a credential's current MFA status.
                apps.get_model("analytics.AnalyticsToken").objects.filter(
                    zev_id=zev_id, issued_with_mfa=True, revoked_at=None,
                ).update(revoked_at=timezone.now())
                # Raw deserialization bypasses save(); enforce the global identity rule here.
                for point in MeteringPoint.objects.filter(zev_id=zev_id):
                    try:
                        validate_meter_identities(
                            meter_id=point.meter_id, secondary_meter_id=point.secondary_meter_id,
                            exclude_pk=point.pk,
                        )
                    except ValidationError as exc:
                        raise RestoreError("Restored meter identities conflict with another point.") from exc
                # Raw restore writes bypass model guards; protect newly managing accounts before commit.
                accounts = get_user_model().objects.filter(independent_login_required=False).filter(
                    Q(parties__roles__zev_id=zev_id, parties__roles__role__in=MANAGING_ROLES)
                    | Q(participations__party__roles__zev_id=zev_id,
                        participations__party__roles__role__in=MANAGING_ROLES)
                ).distinct().order_by("pk")
                for account in accounts:
                    try:
                        protect_account_login(account)
                    except ValidationError as exc:
                        raise RestoreError(
                            "Restore requires login setup for a managing account; nothing was restored."
                        ) from exc
                _verify_counts(zev_id, report)
                connection.check_constraints()
                _validate_boundary(report, zev_id=zev_id)
                progress("Restoring invoice PDFs…")
                _restore_media(zf, manifest, referenced, report, undo, only_zev=zev_id)
                _reconcile_sequences(report, [p.label for _, parts in _scoped_parts() for p in parts])
                # Commit the replacement and the job outcome together. A concurrent
                # sweep must never report failure for a restore that took effect.
                plan["restored"] = dict(sorted(report.counts.items()))
                if publish is not None:
                    publish(plan)
        except (IntegrityError, DatabaseError) as exc:
            logger.exception(Event.RESTORE_FAILED, extra={"error_code": "database_rejected"})
            undo.rollback()
            raise RestoreError(
                "The database rejected the backup's data; nothing was restored."
            ) from exc
        except BaseException:
            undo.rollback()
            raise
        finally:
            undo.close()

        return ZevRestoreResult(plan=plan, report=report, safety_backup_id=safety_id)
