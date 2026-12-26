"""Create-only participant CSV import.

Preview checks the file and signs a token for it. Confirmation takes the same
file and token, repeats the checks under the community lock and creates every row.
"""
import csv
import hashlib
import io
import re
from datetime import datetime
from uuid import uuid4

from django.core import signing
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import APIException

from audit.models import AuditActionCategory, AuditEvent
from audit.services import record_audit_event

from . import access
from .models import Participant, PartyKind, Zev
from .serializers import ParticipantSerializer

MAX_BYTES = 256 * 1024
MAX_ROWS = 100
PREVIEW_SECONDS = 900
SALT = "zev.participant-import.v1"
TARGET = "zev.ParticipantImport"
# Deliberate allow-list. Never accept a party, user, role, or community from CSV.
COLUMNS = {
    "kind", "title", "first_name", "last_name", "organisation_name", "name_addition",
    "email", "phone", "address_line1", "address_line2", "postal_code", "city",
    "valid_from", "valid_to", "notes",
}


class ParticipantCsvUpload(serializers.Serializer):
    file = serializers.FileField()


class ParticipantCsvConfirmation(ParticipantCsvUpload):
    token = serializers.CharField()


class ParticipantCsvIssue(serializers.Serializer):
    field = serializers.CharField(allow_blank=True)
    code = serializers.CharField()
    limit = serializers.IntegerField(required=False)
    other_line = serializers.IntegerField(required=False)


class ParticipantCsvRow(serializers.Serializer):
    line = serializers.IntegerField()
    values = serializers.DictField(child=serializers.CharField(allow_blank=True))
    issues = ParticipantCsvIssue(many=True)


class ParticipantCsvPreview(serializers.Serializer):
    rows = ParticipantCsvRow(many=True)
    token = serializers.CharField(allow_null=True)


class ParticipantCsvResult(serializers.Serializer):
    created = serializers.IntegerField()


class InvalidFile(APIException):
    status_code = 400
    message = "Check the CSV file and preview it again."

    def __init__(self, reason, **params):
        super().__init__({
            "code": "participant_csv_invalid", "detail": self.message, "params": {"reason": reason, **params},
        })


class CommunityRefused(InvalidFile):
    status_code = 403
    message = "Select an active community you can manage."

    def __init__(self):
        super().__init__("community")


class StalePreview(APIException):
    status_code = 409

    def __init__(self):
        super().__init__({
            "code": "participant_csv_stale",
            "detail": "The preview is no longer valid. Check the participant list and preview the file again.",
        })


def read_upload(request):
    ids = request.query_params.getlist("zev_id")
    if len(ids) != 1:
        raise InvalidFile("community")
    try:
        zev_id = serializers.UUIDField().run_validation(ids[0])
    except serializers.ValidationError:
        raise InvalidFile("community") from None
    if not access.can_manage(request.user, zev_id):
        raise CommunityRefused
    zev = Zev.objects.filter(pk=zev_id, disabled_at=None).first()
    if zev is None:
        raise CommunityRefused

    files = request.FILES.getlist("file")
    if len(files) != 1 or set(request.FILES) != {"file"}:
        raise InvalidFile("file")
    raw = files[0].read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise InvalidFile("size")
    binding = [str(request.user.pk), str(zev.pk), hashlib.sha256(raw).hexdigest()]
    return zev, raw, binding


def _records(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidFile("encoding") from None
    if "\x00" in text:
        raise InvalidFile("encoding")
    stream = io.StringIO(text, newline="")
    first = next((line for line in stream if line.strip()), "")
    if not first:
        raise InvalidFile("empty")
    delimiter = max((";", ",", "\t"), key=first.count)
    stream.seek(0)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    header = None
    count = 0
    try:
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not any(value.strip() for value in cells):
                continue
            if header is None:
                header = []
                header_line = line
                for value in cells:
                    field = value.strip()
                    if field and (field not in COLUMNS or field in header):
                        raise InvalidFile("column", field=field[:60], line=line)
                    header.append(field)
                for field in ("email", "valid_from"):
                    if field not in header:
                        raise InvalidFile("missing", field=field)
                continue
            count += 1
            if count > MAX_ROWS:
                raise InvalidFile("rows")
            # Keep cleared spreadsheet columns in place until each row is checked.
            values = {}
            for field, value in zip(header, cells):
                if field:
                    values[field] = value.strip()
                elif value.strip():
                    raise InvalidFile("column", field="", line=header_line)
            # Spreadsheets can omit trailing empty cells, so only extra cells are an error.
            yield line, values, len(cells) <= len(header)
    except csv.Error:
        raise InvalidFile("syntax", line=line) from None
    if not count:
        raise InvalidFile("empty")


def _normalize(values):
    values["kind"] = (values.get("kind") or PartyKind.PERSON).lower()
    if "title" in values:
        values["title"] = values["title"].lower()
    for field in ("valid_from", "valid_to"):
        value = values.get(field)
        if not value or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            continue
        if re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{4}", value):
            try:
                values[field] = datetime.strptime(value, "%d.%m.%Y").date().isoformat()
                continue
            except ValueError:
                pass
        yield {"field": field, "code": "date"}
    for field, limit in (("email", 254), ("notes", 2000)):
        if len(values.get(field, "")) > limit:
            yield {"field": field, "code": "length", "limit": limit}


def _issues(serializer, values):
    for field, errors in serializer.errors.items():
        error = errors[0]
        if field == "user":
            yield {"field": "email", "code": "protected"}
        elif error.code == "max_length":
            yield {"field": field, "code": "length", "limit": serializer.fields[field].max_length}
        elif not values.get(field):
            yield {"field": field, "code": "required"}
        elif field in ("valid_from", "valid_to"):
            code = "range" if error.code == "date_range" else "date"
            yield {"field": field, "code": code}
        else:
            yield {"field": field, "code": field if field in ("email", "kind", "title") else "invalid"}


def _validate(request, zev, raw):
    records = list(_records(raw))
    # A mailbox can serve several memberships. Only the same start in this
    # community is ambiguous.
    existing = {
        (email.strip().casefold(), start.isoformat())
        for email, start in Participant.objects.filter(zev=zev).order_by().values_list("party__email", "valid_from")
    }
    seen = {}
    rows, creates = [], []
    for line, values, fits in records:
        issues = []
        rows.append({"line": line, "values": values, "issues": issues})
        if not fits:
            issues.append({"field": "", "code": "width"})
            continue
        issues.extend(_normalize(values))
        data = {"zev": str(zev.pk), **{key: value for key, value in values.items() if value}}
        serializer = ParticipantSerializer(data=data, context={"request": request})
        # CSV always creates a new party. Check its required fields together,
        # even when another field error prevents object-level validation.
        serializer.fields["email"].required = True
        if values["kind"] == PartyKind.PERSON:
            serializer.fields["last_name"].required = True
        elif values["kind"] == PartyKind.ORGANISATION:
            serializer.fields["organisation_name"].required = True
        if not serializer.is_valid():
            flagged = {issue["field"] for issue in issues}
            issues.extend(issue for issue in _issues(serializer, values) if issue["field"] not in flagged)
        if issues:
            continue
        key = (values["email"].casefold(), values["valid_from"])
        if key in existing:
            issues.append({"field": "email", "code": "exists"})
        elif key in seen:
            issues.append({"field": "email", "code": "repeat", "other_line": seen[key]})
        else:
            seen[key] = line
            creates.append(serializer)
    return rows, creates


def preview(request):
    zev, raw, binding = read_upload(request)
    rows, creates = _validate(request, zev, raw)
    token = None
    if len(creates) == len(rows):
        token = signing.dumps([binding, str(uuid4())], salt=SALT)
    return {"rows": rows, "token": token}


def confirm(request, create):
    """Import a previewed file. ``create`` saves and audits one row like a single creation."""
    zev, raw, binding = read_upload(request)
    token = request.data.get("token")
    if not isinstance(token, str):
        raise StalePreview
    try:
        expected, batch_id = signing.loads(token, salt=SALT, max_age=PREVIEW_SECONDS)
    except signing.BadSignature:
        raise StalePreview from None
    if expected != binding:
        raise StalePreview

    with transaction.atomic():
        # Serialize confirmations before reading duplicates, including two
        # different valid previews of the same rows.
        access.lock_zevs(zev)
        access.refresh_write_access(request.user, zev)
        if zev.disabled_at or not access.can_manage(request.user, zev):
            raise CommunityRefused
        if AuditEvent.objects.filter(zev=zev, target_type=TARGET, target_id=batch_id).exists():
            raise StalePreview
        rows, creates = _validate(request, zev, raw)
        if len(creates) != len(rows):
            raise StalePreview
        try:
            # Take shared account locks in consistent order across communities.
            for serializer in sorted(creates, key=lambda item: item.validated_data["email"].lower()):
                create(serializer)
        except serializers.ValidationError as exc:
            raise StalePreview from exc
        record_audit_event(
            request=request, zev=zev, action_category=AuditActionCategory.PARTICIPANT,
            action_type="participant.import", target_type=TARGET, target_id=batch_id,
            summary=f"Imported {len(creates)} participants from CSV.", metadata={"created": len(creates)},
        )
    return {"created": len(creates)}
