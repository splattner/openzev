from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Notification


@extend_schema_field(str | float | None)
class NotificationPayloadValue(serializers.JSONField):
    pass


class NotificationSerializer(serializers.ModelSerializer):
    zev_name = serializers.CharField(source="zev.name", read_only=True)
    payload = serializers.DictField(
        child=NotificationPayloadValue(), read_only=True, help_text="Event-specific fields exclude amounts and personal names.",
    )

    class Meta:
        model = Notification
        fields = [
            "id", "type", "audience", "zev", "zev_name", "payload",
            "target_type", "target_id", "created_at", "read_at",
        ]
        read_only_fields = fields


class MeteringAlertEmailSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
