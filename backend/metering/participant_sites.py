"""Personal meter locations for participant choices in the dashboard."""

from zev.models import AllocationMode, MeteringPointAssignment


def add_personal_meters(by_id, start, end, **meter_filters):
    """The caller scopes both the participant rows and the eligible meters."""
    if not by_id:
        return
    meters = MeteringPointAssignment.objects.filter(
        participant_id__in=by_id, allocation_mode=AllocationMode.PERSONAL, **meter_filters,
    ).active_during(start, end).order_by("metering_point__meter_id").values_list(
        "participant_id", "metering_point__meter_id", "metering_point__location_description",
    ).distinct()
    for participant_id, meter_id, location in meters:
        by_id[participant_id].setdefault("meters", []).append({"meter_id": meter_id, "location": location.strip()})
