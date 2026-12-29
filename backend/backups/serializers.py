from copy import copy

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from zev.models import Zev

from .models import BackupDestination, BackupJob, BackupJobScope, BackupJobStatus, RestoreJob
from .storage import DestinationError, check_s3_archives, storage_location


class DestinationInUse(APIException):
    status_code = 409
    default_code = "backup_destination_in_use"

    def __init__(self, detail, code=default_code):
        super().__init__({"code": code, "detail": detail})


class DestinationChanged(APIException):
    status_code = 409
    default_code = "backup_destination_changed"
    default_detail = {
        "code": default_code,
        "detail": "The destination or its backups changed. Reload and try again.",
    }


def _stored_archives(destination):
    active = (BackupJobStatus.QUEUED, BackupJobStatus.RUNNING)
    if destination.jobs.filter(status__in=active).exists() or RestoreJob.objects.filter(
        safety_destination=destination, dry_run=False, status__in=active,
    ).exists():
        raise DestinationInUse("Wait for the backup or restore to finish.", "backup_destination_busy")
    return destination.jobs.filter(
        status=BackupJobStatus.COMPLETED, artifact_deleted_at__isnull=True,
    ).order_by().values_list("archive_location", "archive_bytes")


def check_destination_change(destination, verified=None):
    """Recheck under the destination lock, including any new archive written during S3 checks."""
    archives = _stored_archives(destination)
    if verified is not None:
        if not verified.issuperset(archives):
            raise DestinationChanged()
    elif archives.exists():
        raise DestinationInUse(
            "This destination holds backups. For a different location, add a new destination. "
            "To remove this one, delete its backup files first."
        )


class BackupDestinationSerializer(serializers.ModelSerializer):
    """Admin CRUD for a destination.

    ``secret_access_key`` is write-only and never returned; ``has_secret_access_key``
    reports whether one is stored, mirroring ``OAuthProviderSerializer``. On update
    an *absent* secret leaves the stored one intact and an empty string clears it,
    so an edit form that leaves the field blank cannot wipe a credential by accident.
    """

    secret_access_key = serializers.CharField(
        write_only=True, required=False, allow_blank=True, trim_whitespace=False,
    )
    has_secret_access_key = serializers.SerializerMethodField()
    credential_mode = serializers.CharField(read_only=True)

    class Meta:
        model = BackupDestination
        fields = [
            "id", "name", "kind", "enabled", "path", "bucket", "prefix", "region", "endpoint_url",
            "access_key_id", "secret_access_key", "has_secret_access_key", "server_side_encryption",
            "retention_count", "credential_mode", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "credential_mode", "created_at", "updated_at"]

    def get_has_secret_access_key(self, obj) -> bool:
        return obj.has_stored_secret

    def validate_retention_count(self, value):
        if value > 10_000:
            raise serializers.ValidationError("Keep at most 10000 backups, or 0 to keep them all.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        secret = attrs.pop("secret_access_key", None)  # ``None``: not supplied

        if self.instance is not None:
            candidate = copy(self.instance)
            for key, value in attrs.items():
                setattr(candidate, key, value)
        else:
            candidate = BackupDestination(**attrs)

        try:
            if secret is not None:
                candidate.set_secret_access_key(secret)
                attrs["secret_access_key_encrypted"] = candidate.secret_access_key_encrypted
            candidate.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        self.address_changed = self.instance is not None and storage_location(candidate) != storage_location(self.instance)
        self.verified_archives = None
        if (
            self.address_changed and candidate.kind == self.instance.kind == "s3"
            and candidate.bucket == self.instance.bucket and candidate.prefix.strip("/") == self.instance.prefix.strip("/")
        ):
            # Do the potentially slow remote checks before taking any row locks.
            self.verified_archives = set(_stored_archives(self.instance))
            try:
                check_s3_archives(candidate, self.verified_archives)
            except DestinationError as exc:
                raise DestinationInUse(
                    "The new connection could not verify all backups. Check the endpoint, region and credentials.",
                    "backup_destination_unverified",
                ) from exc
        return attrs


class BackupJobSerializer(serializers.ModelSerializer):
    """Read-only view of a backup job and its artifact."""

    destination_name = serializers.SerializerMethodField()
    zev_name = serializers.SerializerMethodField()
    manifest_json = serializers.SerializerMethodField()

    class Meta:
        model = BackupJob
        fields = [
            "id", "scope", "zev_id", "zev_name", "trigger", "destination_id", "destination_name", "status",
            "created_at", "started_at", "completed_at", "archive_name", "archive_location",
            "archive_bytes", "archive_sha256", "encrypted", "encryption_key_fingerprint",
            "manifest_json", "error_message", "file_expires_at", "artifact_deleted_at",
            "artifact_deleted_reason", "artifact_available", "verifying", "verified_at",
            "verification_ok", "verification_message",
        ]
        read_only_fields = fields

    artifact_available = serializers.BooleanField(read_only=True)
    verifying = serializers.SerializerMethodField()

    def get_verifying(self, obj) -> bool:
        return obj.verify_started_at is not None

    def get_destination_name(self, obj) -> str:
        return obj.destination.name if obj.destination_id else ""

    def get_zev_name(self, obj) -> str:
        return obj.zev.name if obj.zev_id else ""

    def get_manifest_json(self, obj) -> dict:
        # ``members`` lists every archived file: megabytes in a list the page polls.
        manifest = obj.manifest_json if isinstance(obj.manifest_json, dict) else {}
        return {key: value for key, value in manifest.items() if key != "members"}


class BackupJobDetailSerializer(BackupJobSerializer):
    """One job, with its whole manifest."""

    manifest_json = serializers.JSONField(read_only=True)


class BackupJobCreateSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=BackupJobScope.choices)
    zev_id = serializers.UUIDField(required=False, allow_null=True)
    destination_id = serializers.UUIDField()

    def validate(self, attrs):
        try:
            destination = BackupDestination.objects.get(pk=attrs["destination_id"])
        except BackupDestination.DoesNotExist as exc:
            raise serializers.ValidationError({"destination_id": "Destination not found."}) from exc
        if not destination.enabled:
            raise serializers.ValidationError({"destination_id": "This destination is disabled."})

        zev = None
        if attrs["scope"] == BackupJobScope.ZEV:
            if not attrs.get("zev_id"):
                raise serializers.ValidationError({"zev_id": "A ZEV backup needs a ZEV."})
            try:
                zev = Zev.objects.get(pk=attrs["zev_id"])
            except Zev.DoesNotExist as exc:
                raise serializers.ValidationError({"zev_id": "ZEV not found."}) from exc
        elif attrs.get("zev_id"):
            raise serializers.ValidationError({"zev_id": "A whole-instance backup does not take a ZEV."})

        attrs["destination"] = destination
        attrs["zev"] = zev
        return attrs


class RestoreJobSerializer(serializers.ModelSerializer):
    """Read-only view of a restore and the plan it worked from."""

    source_archive_name = serializers.SerializerMethodField()
    source_created_at = serializers.SerializerMethodField()
    plan_json = serializers.SerializerMethodField()

    def get_plan_json(self, obj) -> dict:
        # Keep the pending confirmation and the uncapped loss comparison private.
        return {k: v for k, v in obj.plan_json.items() if k not in ("preview", "loss_digest")}

    class Meta:
        model = RestoreJob
        fields = [
            "id", "target_zev_id", "target_zev_name", "source_backup_id", "source_archive_name",
            "source_created_at", "source_description", "dry_run", "force", "status", "plan_json",
            "safety_backup_id", "created_at", "started_at", "completed_at", "error_message",
        ]
        read_only_fields = fields

    def get_source_archive_name(self, obj) -> str:
        return obj.source_backup.archive_name if obj.source_backup_id else ""

    def get_source_created_at(self, obj) -> str | None:
        return (obj.source_backup.manifest_json or {}).get("created_at") if obj.source_backup_id else None


class StaleRestorePreview(APIException):
    status_code = 409
    default_code = "backup_restore_preview_stale"
    default_detail = {
        "code": default_code,
        "detail": "The preview is out of date. Preview the restore again.",
    }


class RestoreJobCreateSerializer(serializers.Serializer):
    """``{source_backup_id, target_zev_id, dry_run, force, safety_destination_id, preview_id}``.

    ``dry_run`` defaults to true: creating a job never destroys anything unless
    the caller says so in as many words. Whole-instance restore is not offered
    here (ADR 0023); naming it is an error, not a silent downgrade.
    """

    mode = serializers.CharField(required=False)
    source_backup_id = serializers.UUIDField()
    target_zev_id = serializers.UUIDField()
    dry_run = serializers.BooleanField(required=False, default=True)
    force = serializers.BooleanField(required=False, default=False)
    safety_destination_id = serializers.UUIDField(required=False, allow_null=True)
    preview_id = serializers.UUIDField(required=False)

    def validate_mode(self, value):
        if value != "zev":
            raise serializers.ValidationError("Whole-instance restore is only available as a management command.")
        return value

    def validate(self, attrs):
        try:
            backup = BackupJob.objects.select_related("destination").get(pk=attrs["source_backup_id"])
        except BackupJob.DoesNotExist as exc:
            raise serializers.ValidationError({"source_backup_id": "Backup not found."}) from exc
        if backup.status != BackupJobStatus.COMPLETED:
            raise serializers.ValidationError({"source_backup_id": "This backup did not complete, so it cannot be restored."})
        if backup.artifact_deleted_at is not None:
            raise serializers.ValidationError({"source_backup_id": "This backup's file has been deleted, so it cannot be restored."})

        target = str(attrs["target_zev_id"])
        entries = backup.manifest_json.get("zevs") if isinstance(backup.manifest_json, dict) else None
        held = {
            z["id"]: z["name"] for z in (entries if isinstance(entries, list) else [])
            if isinstance(z, dict) and isinstance(z.get("id"), str) and isinstance(z.get("name"), str)
        }
        if target not in held:
            raise serializers.ValidationError({"target_zev_id": "This backup does not contain that community."})

        safety = None
        current = Zev.objects.filter(pk=attrs["target_zev_id"]).values_list("name", flat=True).first()
        exists = current is not None
        if "preview_id" in attrs:
            preview = RestoreJob.objects.filter(
                pk=attrs["preview_id"], source_backup=backup, target_zev_id=target,
                requester=self.context["request"].user, dry_run=True, status=BackupJobStatus.COMPLETED,
            ).first()
            plan = preview.plan_json if preview and isinstance(preview.plan_json, dict) else {}
            zev = plan.get("zev")
            if (
                attrs["dry_run"] or not isinstance(zev, dict) or zev.get("id") != target
                or not isinstance(zev.get("name"), str) or zev.get("exists_now") is not exists
                or zev.get("current_name") != (current or "") or not plan.get("loss_digest")
            ):
                raise StaleRestorePreview()
            # An older manifest may predate a rename. The preview read the archived row.
            attrs["preview"] = {"zev": zev, "loss_digest": plan["loss_digest"]}
            held[target] = zev["name"]
        if attrs.get("safety_destination_id"):
            try:
                safety = BackupDestination.objects.get(pk=attrs["safety_destination_id"])
            except BackupDestination.DoesNotExist as exc:
                raise serializers.ValidationError({"safety_destination_id": "Destination not found."}) from exc
        elif not attrs["dry_run"] and exists and backup.destination_id:
            safety = backup.destination
        if safety is not None and not safety.enabled:
            raise serializers.ValidationError({"safety_destination_id": "This destination is disabled."})
        if not attrs["dry_run"] and exists and safety is None:
            raise serializers.ValidationError(
                {"safety_destination_id": "Choose where to write the safety backup taken before the restore."}
            )

        attrs["backup"] = backup
        attrs["safety_destination"] = safety
        attrs["target_name"] = held[target]
        return attrs


class BackupScheduleSerializer(serializers.Serializer):
    """The built-in schedule: daily or weekly, at a time of day (in the server's time zone)."""

    enabled = serializers.BooleanField()
    frequency = serializers.ChoiceField(choices=["daily", "weekly"])
    hour = serializers.IntegerField(min_value=0, max_value=23)
    minute = serializers.IntegerField(min_value=0, max_value=59)
    # Cron numbering: 0 is Sunday.
    day_of_week = serializers.IntegerField(min_value=0, max_value=6, required=False, default=0)
    timezone = serializers.CharField(read_only=True)
    interval_hours = serializers.IntegerField(read_only=True)
    last_run_at = serializers.DateTimeField(read_only=True, allow_null=True)
