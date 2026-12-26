"""Private exchange records. Only SdatDelivery is a tenant-facing handoff."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

ROUTE_FIELDS = ("sender", "receiver", "sender_role", "receiver_role", "document_type", "process", "profile")


class SdatRoute(models.Model):
    """One operator-provisioned exchange profile. Replace it to change authority."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    endpoint = models.CharField(max_length=80, db_index=True)
    web_enabled = models.BooleanField(default=False)
    sender = models.CharField(max_length=16)
    receiver = models.CharField(max_length=16)
    sender_role = models.CharField(max_length=8)
    receiver_role = models.CharField(max_length=8)
    document_type = models.CharField(max_length=3)
    process = models.CharField(max_length=3)
    profile = models.CharField(max_length=3)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    next_poll = models.DateTimeField(default=timezone.now)
    poll_error = models.CharField(max_length=32, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("endpoint", *ROUTE_FIELDS), condition=models.Q(revoked_at=None),
                name="unique_sdat_live_route",
            ),
        ]


class SdatMandate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(SdatRoute, on_delete=models.CASCADE, related_name="mandates")
    zev = models.ForeignKey("zev.Zev", on_delete=models.CASCADE)
    reference = models.CharField(max_length=100)
    source = models.CharField(max_length=100)
    direction = models.CharField(max_length=12)
    community_id = models.CharField(max_length=13, blank=True)
    community_type = models.CharField(max_length=4, blank=True)
    supply_from = models.DateField()
    supply_to = models.DateField()
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    allow_partition = models.BooleanField(default=False)


class SdatReceiptProof(models.Model):
    """Out-of-band evidence checked by operations before a delayed web submission."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(SdatRoute, on_delete=models.CASCADE)
    zev = models.ForeignKey("zev.Zev", on_delete=models.CASCADE)
    sha256 = models.CharField(max_length=64)
    transmitted_at = models.DateTimeField()
    received_at = models.DateTimeField()
    reference = models.CharField(max_length=128)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["route", "reference"], name="unique_sdat_proof_reference")]


class SdatIntake(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(SdatRoute, on_delete=models.PROTECT)
    zev = models.ForeignKey("zev.Zev", null=True, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    channel = models.CharField(max_length=24)
    transport_id = models.CharField(max_length=128)
    proof = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    transmitted_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(null=True)
    sealed_at = models.DateTimeField(null=True)
    period_start = models.DateField(null=True)
    period_end = models.DateField(null=True)
    length = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    offset = models.PositiveIntegerField(default=0)
    state = models.CharField(max_length=24, default="receiving", db_index=True)
    error = models.CharField(max_length=32, blank=True)
    revision = models.PositiveIntegerField(default=1)
    attempt = models.PositiveSmallIntegerField(default=0)
    token = models.UUIDField(null=True)
    due_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    purged_at = models.DateTimeField(null=True)
    document_key = models.CharField(max_length=64, null=True, unique=True)
    duplicate_of = models.ForeignKey("self", on_delete=models.SET_NULL, null=True)
    source_creation = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["route", "transport_id"], name="unique_sdat_transport"),
            models.CheckConstraint(
                condition=(models.Q(channel="web", zev__isnull=False)
                           | (~models.Q(channel="web") & models.Q(zev__isnull=True))),
                name="sdat_web_single_tenant",
            ),
        ]


class SdatChunk(models.Model):
    intake = models.ForeignKey(SdatIntake, on_delete=models.CASCADE, related_name="chunks")
    offset = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    data = models.BinaryField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["intake", "offset"], name="unique_sdat_chunk")]


class SdatDelivery(models.Model):
    """Private ordered block manifest. Expose only the local ID and scoped digest."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    intake = models.ForeignKey(SdatIntake, on_delete=models.CASCADE, related_name="deliveries")
    zev = models.ForeignKey("zev.Zev", on_delete=models.CASCADE)
    consumer = models.CharField(max_length=16)
    sha256 = models.CharField(max_length=64)
    manifest = models.JSONField()
    proposals = models.JSONField(default=list)
    consumed_at = models.DateTimeField(null=True)
    consumer_error = models.CharField(max_length=32, blank=True)
    consumer_attempt = models.PositiveSmallIntegerField(default=0)
    consumer_due_at = models.DateTimeField(default=timezone.now)
    result_id = models.UUIDField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["intake", "zev"], name="unique_sdat_delivery")]

    @property
    def can_retry_readings(self):
        return (self.consumer == "readings" and self.consumed_at is None
                and self.consumer_error in {
                    "consumer_failed", "not_authorised", "uploader_access", "mapping_changed",
                })
