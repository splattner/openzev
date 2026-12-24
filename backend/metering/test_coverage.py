"""Reading counts use the stored interval and the length of the Swiss civil day."""
from datetime import date, timedelta

from django.test import TestCase

from allocation.validity import period_start_dt
from metering.coverage import reading_days
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from testing.factories import MeteringPointFactory
from zev.models import MeteringPointType


def _series(mp, day, slots, resolution=ReadingResolution.FIFTEEN_MIN, direction=ReadingDirection.IN):
    start = period_start_dt(day)
    step = timedelta(hours=1) if resolution == ReadingResolution.HOURLY else timedelta(minutes=15)
    MeterReading.objects.bulk_create(
        MeterReading(metering_point=mp, timestamp=start + slot * step,
                     energy_kwh=0, direction=direction, resolution=resolution)
        for slot in slots
    )


class ReadingCoverageTests(TestCase):
    def test_hourly_and_quarter_hour_counts_on_both_clock_changes(self):
        for day, hours in ((date(2026, 3, 29), 23), (date(2026, 10, 25), 25)):
            for resolution, count in ((ReadingResolution.FIFTEEN_MIN, hours * 4), (ReadingResolution.HOURLY, hours)):
                mp = MeteringPointFactory()
                _series(mp, day, range(count - 1), resolution)
                self.assertEqual(reading_days([mp.id], day, day)[mp.id].partial, {day})
                _series(mp, day, [count - 1], resolution)
                self.assertEqual(reading_days([mp.id], day, day)[mp.id].partial, set())

    def test_stored_interval_and_mixed_resolutions(self):
        mp = MeteringPointFactory()
        legacy, mixed, daily = (date(2026, 1, i) for i in (1, 2, 3))
        _series(mp, legacy, range(0, 96, 4))  # Hourly CSV labelled 15min.
        _series(mp, mixed, range(24), ReadingResolution.HOURLY)
        _series(mp, mixed, [1])
        _series(mp, daily, [0], ReadingResolution.DAILY)
        days = reading_days([mp.id], legacy, daily)[mp.id]
        self.assertEqual(days.partial, {legacy, mixed})
        self.assertEqual(days.counts[daily], 1)

    def test_extra_reading_does_not_make_a_full_day_partial(self):
        mp = MeteringPointFactory()
        day = date(2026, 1, 1)
        _series(mp, day, range(96))
        MeterReading.objects.create(metering_point=mp, timestamp=period_start_dt(day) + timedelta(minutes=1),
                                    energy_kwh=0, resolution=ReadingResolution.FIFTEEN_MIN)
        self.assertEqual(reading_days([mp.id], day, day)[mp.id].partial, set())

    def test_bidirectional_signed_series_and_separate_streams(self):
        mp = MeteringPointFactory(meter_type=MeteringPointType.BIDIRECTIONAL)
        signed, short, full = (date(2026, 1, i) for i in (1, 2, 3))
        _series(mp, signed, range(48))
        _series(mp, signed, range(48, 96), direction=ReadingDirection.OUT)
        # Two streams that stop at noon have 96 rows but only 48 instants.
        for direction in ReadingDirection:
            _series(mp, short, range(48), direction=direction)
            _series(mp, full, range(96), direction=direction)
        days = reading_days([mp.id], signed, full)[mp.id]
        self.assertEqual(days.counts, {signed: 96, short: 96, full: 192})
        self.assertEqual(days.partial, {short})

    def test_one_overlapping_reading_requires_both_directions_to_be_complete(self):
        mp = MeteringPointFactory(meter_type=MeteringPointType.BIDIRECTIONAL)
        day = date(2026, 1, 1)
        _series(mp, day, range(96))
        self.assertEqual(reading_days([mp.id], day, day)[mp.id].partial, set())
        _series(mp, day, [0], direction=ReadingDirection.OUT)
        self.assertEqual(reading_days([mp.id], day, day)[mp.id].partial, {day})
