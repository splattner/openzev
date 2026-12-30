"""Opt-in reporting state (SPEC-2026-12-installation-reporting-pilot §5.1).

One row, or none for ``off``. It deliberately has no foreign key: backups and
transfers exclude it, and an instance restore replaces users. Actors are
recorded in the audit trail.
"""

from django.db import models


class State(models.TextChoices):
    OFF = "off"
    REGISTERING = "registering"
    ACTIVE = "active"
    STOPPED = "stopped"
    DELETING = "deleting"
    DELETE_FAILED = "delete_failed"


class StopReason(models.TextChoices):
    WITHDRAWN = "withdrawn"
    CREDENTIAL_REJECTED = "credential_rejected"
    REGISTRATION_FAILED = "registration_failed"


class Outcome(models.TextChoices):
    DELETED = "deleted"
    UNCONFIRMED = "unconfirmed"
    INVITATION_REJECTED = "invitation_rejected"


class ReportingState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    state = models.CharField(max_length=16, choices=State.choices, default=State.OFF)
    stop_reason = models.CharField(max_length=32, choices=StopReason.choices, blank=True, default="")
    generation = models.PositiveIntegerField(default=0)
    policy_version = models.PositiveIntegerField(null=True, blank=True)
    destination = models.CharField(max_length=255, blank=True, default="")
    consented_at = models.DateTimeField(null=True, blank=True)
    installation_id = models.UUIDField(null=True, blank=True)
    secret_ciphertext = models.TextField(blank=True, default="", editable=False)
    registered_at = models.DateTimeField(null=True, blank=True)
    last_submission_at = models.DateTimeField(null=True, blank=True)
    pending_report = models.JSONField(null=True, blank=True)
    pending_created_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    lease_token = models.UUIDField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_sent_report = models.JSONField(null=True, blank=True)
    last_error = models.CharField(max_length=32, blank=True, default="")
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    last_outcome = models.CharField(max_length=32, choices=Outcome.choices, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="installation_reporting_singleton"),
        ]
