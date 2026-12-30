"""Read-only preview. The two example IDs are deliberately invalid as UUIDs."""

from django.db.models import Count, Q
from django.utils.timezone import now
from rest_framework import serializers

from allocation.validity import civil_date
from config.release import release_version
from zev.models import Participant, Zev

SCHEMA_VERSION = 1
INSTALLATION_ID = "preview-installation"
REPORT_ID = "preview-report"


class InstallationStatisticsPreviewSerializer(serializers.Serializer):
    schema_version = serializers.ChoiceField(choices=[SCHEMA_VERSION], read_only=True)
    installation_id = serializers.ChoiceField(choices=[INSTALLATION_ID], read_only=True)
    report_id = serializers.ChoiceField(choices=[REPORT_ID], read_only=True)
    release_version = serializers.CharField(read_only=True)
    zevs_total = serializers.IntegerField(min_value=0, read_only=True)
    zevs_enabled = serializers.IntegerField(min_value=0, read_only=True)
    participations_total = serializers.IntegerField(min_value=0, read_only=True)
    participations_current = serializers.IntegerField(min_value=0, read_only=True)


def installation_counts() -> dict:
    """The four counts, shared by the preview and the opt-in reporter."""
    today = civil_date(now())
    enabled = Q(disabled_at__isnull=True)
    # One statement keeps a concurrent change to a ZEV's status consistent across
    # all counts. The outer join repeats a ZEV once per participation.
    return Zev.objects.aggregate(
        zevs_total=Count("pk", distinct=True),
        zevs_enabled=Count("pk", distinct=True, filter=enabled),
        participations_total=Count("participants"),
        participations_current=Count(
            "participants", filter=enabled & Q(participants__pk__in=Participant.objects.active_on(today)),
        ),
    )


def installation_statistics_preview():
    return InstallationStatisticsPreviewSerializer({
        "schema_version": SCHEMA_VERSION,
        "installation_id": INSTALLATION_ID,
        "report_id": REPORT_ID,
        "release_version": release_version(),
        **installation_counts(),
    }).data
