from rest_framework import serializers

from .models import Outcome, State, StopReason


class DisclosureConfirmationSerializer(serializers.Serializer):
    policy_version = serializers.IntegerField(min_value=1)
    destination = serializers.CharField(max_length=255, allow_blank=True)


class EnableSerializer(DisclosureConfirmationSerializer):
    invitation = serializers.RegexField(r"\A[A-Za-z0-9_-]{32}\Z")


class DisclosureSerializer(serializers.Serializer):
    policy_version = serializers.IntegerField()
    destination = serializers.CharField(allow_blank=True)
    operator_name = serializers.CharField(allow_blank=True)
    hosting_region = serializers.CharField(allow_blank=True)
    privacy_contact = serializers.CharField(allow_blank=True)


class ReportSerializer(serializers.Serializer):
    schema_version = serializers.IntegerField()
    installation_id = serializers.UUIDField()
    report_id = serializers.UUIDField()
    release_version = serializers.CharField()
    zevs_total = serializers.IntegerField()
    zevs_enabled = serializers.IntegerField()
    participations_total = serializers.IntegerField()
    participations_current = serializers.IntegerField()


class StatusSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=State.choices)
    stop_reason = serializers.ChoiceField(choices=StopReason.choices, allow_blank=True)
    blockers = serializers.ListField(child=serializers.ChoiceField(choices=[
        "hard_off", "not_configured", "keys_unavailable", "policy_changed", "destination_changed",
    ]))
    disclosure = DisclosureSerializer()
    installation_id = serializers.UUIDField(allow_null=True)
    consented_policy_version = serializers.IntegerField(allow_null=True)
    consented_destination = serializers.CharField(allow_blank=True)
    consented_at = serializers.DateTimeField(allow_null=True)
    next_attempt_at = serializers.DateTimeField(allow_null=True)
    last_success_at = serializers.DateTimeField(allow_null=True)
    last_sent_report = ReportSerializer(allow_null=True)
    last_error = serializers.CharField(allow_blank=True)
    deletion_requested_at = serializers.DateTimeField(allow_null=True)
    authority_expires_at = serializers.DateTimeField(allow_null=True)
    last_outcome = serializers.ChoiceField(choices=Outcome.choices, allow_blank=True)
