from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.db import connections, transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from allocation.validity import period_start_dt
from config import job_alerts
from metering.models import MeterReading
from notifications.metering import DAY, LOOKBACK_DAYS, email_key, has_new_gap, missing_dates, reportable_gaps, scan_community
from notifications.models import MeteringAlertState, Notification
from notifications.services import record_manager_event
from notifications.tasks import check_metering_coverage
from notifications.test_helpers import Community
from notifications.visibility import visible_to
from testing.factories import MeteringPointAssignmentFactory, MeteringPointFactory
from testing.helpers import authenticate, make_user
from testing.openapi import validate_json_response
from zev import access
from zev.models import (
    MeteringPointAssignment, Participant, PartyRole, Zev, ZevAccessGrant, ZevAccessRole, ZevPartyRole,
)

START = date(2026, 1, 1)
TODAY = date(2026, 1, 30)
PATH = "/api/v1/notifications/metering-email/{zev_id}/"


def community(tag):
    c = Community(tag)
    c.zev.start_date = START
    c.zev.invoice_language = "en"
    c.zev.save(update_fields=["start_date", "invoice_language"])
    ZevAccessGrant.objects.filter(zev=c.zev).update(valid_from=START)
    return c


class DeliveryTests(SimpleTestCase):
    """Replay daily scans of two meters against different import schedules."""

    def alerts(self, received, *, absent=None):
        """``received(day)`` is when that day's readings arrive. Meter A never gets ``absent`` days."""
        previous, found = {}, []
        for offset in range(150):
            today = START + offset * DAY
            last = today - 3 * DAY
            first = max(START, last - (LOOKBACK_DAYS - 1) * DAY)
            missing, covered = {}, []
            for day in (first + n * DAY for n in range((last - first).days + 1)):
                for meter in "AB":
                    if received(day) <= today and not (meter == "A" and absent and absent(day)):
                        covered.append(day)
                    else:
                        missing.setdefault(meter, []).append(day)
            snapshot, gaps = reportable_gaps(missing, max(covered, default=None), today)
            if has_new_gap(previous, snapshot):
                found.append((today, {meter: (days[0], days[-1]) for meter, days in gaps.items()}))
            previous = snapshot
        return found

    @staticmethod
    def monthly(day_of_month):
        return lambda day: (day.replace(day=28) + timedelta(days=4)).replace(day=day_of_month)

    def test_complete_deliveries_never_alert(self):
        schedules = {
            "daily": lambda day: day + DAY,
            "weekly": lambda day: day + timedelta(days=7 - day.weekday()),
            **{f"monthly on day {n}": self.monthly(n) for n in (2, 5, 10, 14)},
        }
        for name, received in schedules.items():
            with self.subTest(name):
                self.assertEqual(self.alerts(received), [])

    def test_a_meter_absent_from_a_monthly_delivery_alerts_once_when_it_arrives(self):
        for n in (2, 5, 10, 14):
            with self.subTest(n):
                self.assertEqual(
                    self.alerts(self.monthly(n), absent=lambda day: day.month == 3),
                    [(date(2026, 4, n), {"A": (date(2026, 3, 1), min(date(2026, 3, 31), date(2026, 4, n) - 3 * DAY))})],
                )

    def test_a_meter_that_stops_alerts_once_after_the_grace_period(self):
        found = self.alerts(lambda day: day + DAY, absent=lambda day: day >= date(2026, 3, 1))
        self.assertEqual(found, [(date(2026, 3, 4), {"A": (date(2026, 3, 1), date(2026, 3, 1))})])

    def test_an_overdue_delivery_alerts_once_and_does_not_hide_a_meter_still_missing_afterwards(self):
        arrival = date(2026, 4, 1)

        def received(day):
            return day + DAY if day.month == 1 else max(arrival, day + DAY)

        overdue, absent = self.alerts(received, absent=lambda day: day.month == 2)
        self.assertEqual(overdue[0], date(2026, 3, 18))
        self.assertEqual(set(overdue[1]), {"A", "B"})
        self.assertEqual(absent, (arrival, {"A": (date(2026, 2, 1), date(2026, 2, 28))}))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MeteringAlertTests(TestCase):
    def setUp(self):
        self.c = community("gap")
        self.zev = self.c.zev
        self.manager = self.c.manager
        self.point = self.c.metering_point
        self.notes = Notification.objects.filter(type="metering.gap")
        self.client = APIClient()
        self.url = PATH.format(zev_id=self.zev.pk)
        authenticate(self.client, self.manager)
        # A second, complete meter shows that these days were delivered.
        self.complete = MeteringPointAssignmentFactory(
            metering_point=MeteringPointFactory(zev=self.zev), participant=self.c.participant, valid_from=START,
        )
        MeterReading.objects.bulk_create([
            MeterReading(
                metering_point=self.complete.metering_point, timestamp=period_start_dt(START + n * DAY), energy_kwh=0,
            ) for n in range(40)
        ])

    def opt_in(self):
        response = self.client.put(self.url, {"enabled": True}, format="json")
        self.assertEqual(response.status_code, 200)
        validate_json_response(response, path=PATH)

    def scan(self, day=TODAY):
        with patch.object(timezone, "now", return_value=period_start_dt(day)):
            with self.captureOnCommitCallbacks(execute=True):
                scan_community(self.zev.pk)

    def read(self, instant):
        return MeterReading.objects.create(metering_point=self.point, timestamp=instant, energy_kwh=0)

    def test_runs_daily_at_eight_swiss_time(self):
        job = settings.CELERY_BEAT_SCHEDULE["check-metering-coverage"]
        self.assertEqual(job["task"], check_metering_coverage.name)
        self.assertEqual((job["schedule"].hour, job["schedule"].minute), ({8}, {0}))
        self.assertEqual(settings.CELERY_TIMEZONE, "Europe/Zurich")

    def test_one_summary_for_all_points_in_two_queries_without_changing_readings(self):
        for _ in range(12):
            MeteringPointAssignmentFactory(metering_point=MeteringPointFactory(zev=self.zev), participant=self.c.participant, valid_from=START)
        readings = MeterReading.objects.count()
        with self.assertNumQueries(2):
            gaps, _delivered = missing_dates(self.zev, START, TODAY)
        self.assertEqual(len(gaps), 13)
        self.scan()
        note = self.notes.get()
        self.assertEqual((note.recipient, note.audience, note.target_type), (self.manager, "manager", "data_quality"))
        self.assertEqual(note.payload, {
            "period_start": "2026-01-01", "period_end": "2026-01-27", "affected_points": 13, "missing_days": 13 * 27,
        })
        self.assertFalse(mail.outbox)
        self.assertEqual(MeterReading.objects.count(), readings)

    def test_looks_back_over_a_bounded_window(self):
        long_ago = date(2025, 1, 1)
        Zev.objects.filter(pk=self.zev.pk).update(start_date=long_ago)
        Participant.objects.filter(pk=self.c.participant.pk).update(valid_from=long_ago)
        MeteringPointAssignment.objects.filter(pk=self.c.assignment.pk).update(valid_from=long_ago)
        self.scan()
        self.assertEqual(len(MeteringAlertState.objects.get().gaps[str(self.point.pk)]), LOOKBACK_DAYS)

    def test_waits_for_a_community_wide_delivery_then_reports_it_as_overdue(self):
        MeterReading.objects.all().delete()
        self.scan(START + timedelta(days=44))
        self.assertFalse(self.notes.exists())
        self.scan(START + timedelta(days=45))
        payload = self.notes.get().payload
        self.assertEqual((payload["affected_points"], payload["missing_days"]), (2, 2 * 43))

    def test_grace_and_community_start_are_swiss_days_even_under_a_different_active_timezone(self):
        Zev.objects.filter(pk=self.zev.pk).update(start_date=date(2026, 1, 27))
        with timezone.override("UTC"):
            self.scan(TODAY - timedelta(days=1))
            self.assertFalse(self.notes.exists())
            self.scan()
        self.assertEqual(self.notes.get().payload["missing_days"], 1)
        self.assertEqual(self.notes.get().payload["period_start"], "2026-01-27")

    def test_one_interval_covers_a_whole_day_at_both_dst_transitions(self):
        self.complete.delete()
        for month, day, hour in [(3, 29, 23), (10, 25, 22)]:
            transition = date(2026, month, day)
            previous = transition - timedelta(days=1)
            following = transition + timedelta(days=1)
            self.read(datetime(2026, month, day - 1, hour, tzinfo=UTC))
            self.read(period_start_dt(following))
            self.assertEqual(missing_dates(self.zev, previous, following), ({str(self.point.pk): [previous]}, following))

    def test_intersects_participant_and_disjoint_assignment_windows_and_skips_archived_holders(self):
        Participant.objects.filter(pk=self.c.participant.pk).update(valid_from=date(2026, 1, 16), valid_to=date(2026, 1, 24))
        MeteringPointAssignment.objects.filter(pk=self.c.assignment.pk).update(valid_to=date(2026, 1, 17))
        MeteringPointAssignment.objects.bulk_create([
            MeteringPointAssignment(metering_point=self.point, participant=self.c.participant, valid_from=date(2026, 1, 24)),
        ])
        self.scan()
        self.assertEqual(MeteringAlertState.objects.get().gaps, {str(self.point.pk): [
            "2026-01-16", "2026-01-17", "2026-01-24",
        ]})
        Participant.objects.filter(pk=self.c.participant.pk).update(anonymized_at=timezone.now(), user=None)
        self.scan()
        self.assertEqual(MeteringAlertState.objects.get().gaps, {})

    def test_no_repeat_on_read_retention_continuation_or_shrink_then_new_gap_and_recurrence(self):
        self.opt_in()
        self.scan()
        self.notes.update(read_at=timezone.now())
        self.scan()
        self.assertEqual(self.notes.count(), 1)
        self.notes.delete()
        self.scan(TODAY + timedelta(days=1))
        self.assertFalse(self.notes.exists())
        reading = self.read(period_start_dt(date(2026, 1, 28)))
        self.scan(TODAY + timedelta(days=1))
        self.assertEqual(len(mail.outbox), 1)
        self.scan(TODAY + timedelta(days=2))
        self.assertEqual(self.notes.get().payload["period_end"], "2026-01-29")
        self.assertEqual(len(mail.outbox), 2)
        MeteringPointAssignment.objects.filter(pk=self.c.assignment.pk).update(valid_from=date(2026, 1, 28), valid_to=date(2026, 1, 28))
        self.scan(TODAY + timedelta(days=2))
        self.assertFalse(MeteringAlertState.objects.get().gaps)
        reading.delete()
        self.scan(TODAY + timedelta(days=2))
        self.assertEqual(self.notes.get().payload["missing_days"], 1)  # unread event coalesced
        self.assertEqual(len(mail.outbox), 3)

    def test_changed_assignments_with_equal_totals_identify_new_gaps(self):
        self.scan()
        self.notes.update(read_at=timezone.now())
        MeteringPointAssignment.objects.filter(pk=self.c.assignment.pk).update(
            metering_point=MeteringPointFactory(zev=self.zev),
        )
        self.scan()
        self.assertEqual(self.notes.count(), 2)
        self.c.assignment.delete()
        self.scan()
        self.assertFalse(MeteringAlertState.objects.get().gaps)

    def test_current_grant_and_party_managers_only_and_no_duplicate_for_both(self):
        viewer = make_user("viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER, valid_from=START)
        inactive = make_user("inactive")
        ZevAccessGrant.objects.create(zev=self.zev, user=inactive, role=ZevAccessRole.MANAGER, valid_from=START)
        type(inactive).objects.filter(pk=inactive.pk).update(is_active=False)
        ZevPartyRole.objects.create(zev=self.zev, party=self.c.participant.party, role=PartyRole.ISSUER, valid_from=START)
        self.scan()
        self.assertEqual(set(self.notes.values_list("recipient_id", flat=True)), {self.manager.pk, self.c.login.pk})
        ZevAccessGrant.objects.create(zev=self.zev, user=self.c.login, role=ZevAccessRole.MANAGER, valid_from=START)
        self.notes.update(read_at=timezone.now())
        ZevAccessGrant.objects.filter(zev=self.zev, user=self.manager).delete()
        ZevAccessGrant.objects.filter(user=viewer).update(role=ZevAccessRole.MANAGER)
        self.scan()
        self.assertEqual(self.notes.filter(read_at=None).get().recipient_id, viewer.pk)
        access.invalidate(self.manager)
        self.assertFalse(visible_to(self.manager).exists())
        self.assertFalse(MeteringAlertState.objects.filter(recipient=self.manager).exists())

    def test_a_manager_who_leaves_and_returns_must_opt_in_again(self):
        self.opt_in()
        ZevAccessGrant.objects.filter(zev=self.zev, user=self.manager).delete()
        self.scan()
        ZevAccessGrant.objects.create(zev=self.zev, user=self.manager, role=ZevAccessRole.MANAGER, valid_from=START)
        access.invalidate(self.manager)
        self.scan()
        self.assertTrue(self.notes.filter(recipient=self.manager).exists())
        self.assertFalse(mail.outbox)

    def test_opt_in_is_personal_session_only_and_only_for_an_enabled_managed_community(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        self.assertEqual(self.client.get(self.url).json(), {"enabled": False})
        self.opt_in()
        self.assertEqual(self.client.get(self.url).json(), {"enabled": True})
        self.assertEqual(self.client.put(self.url, {"enabled": False}, format="json").json(), {"enabled": False})
        self.assertFalse(MeteringAlertState.objects.get().email_key)
        viewer = make_user("viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
        for user in [self.c.login, viewer, make_user("admin", UserRole.ADMIN), community("else").manager]:
            authenticate(self.client, user)
            self.assertEqual(self.client.get(self.url).status_code, 404)
            self.assertEqual(self.client.put(self.url, {"enabled": True}, format="json").status_code, 404)
        self.client.force_authenticate(self.manager, token={"impersonated_by": 999})
        self.assertEqual(self.client.put(self.url, {"enabled": True}, format="json").status_code, 404)
        self.client.force_authenticate(self.manager)
        Zev.objects.filter(pk=self.zev.pk).update(disabled_at=timezone.now())
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.scan()
        self.assertFalse(self.notes.exists())

    def test_invalid_email_and_invalid_request_are_coded(self):
        type(self.manager).objects.filter(pk=self.manager.pk).update(email="invalid")
        for body in [{}, {"enabled": True}]:
            response = self.client.put(self.url, body, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["code"], "invalid_metering_alert_email")
            validate_json_response(response, path=PATH)

    @override_settings(FRONTEND_URL="https://demo.example/")
    def test_mail_uses_account_only_localized_snapshot_and_scoped_link(self):
        self.opt_in()
        self.scan()
        self.scan()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.manager.email])
        self.assertIn("Missing metering days", message.subject)
        self.assertIn("between 01.01.2026 and 27.01.2026. Points affected: 1. Missing days in total: 27.", message.body)
        self.assertIn(f"https://demo.example/metering/quality?zev={self.zev.pk}&period_start=2026-01-01&period_end=2026-01-27", message.body)
        for sensitive in [self.point.meter_id, self.zev.name, self.manager.email, self.c.participant.full_name]:
            self.assertNotIn(sensitive, message.body)

    def test_italian_alert_uses_invoice_language_and_explains_opt_out(self):
        self.zev.invoice_language = "it"
        self.zev.save(update_fields=["invoice_language"])
        self.opt_in()
        self.scan()
        message = mail.outbox[0]
        self.assertIn("Giorni senza letture", message.subject)
        self.assertIn("Punti di misura interessati: 1", message.body)
        self.assertIn("sommati per punto di misura: 27", message.body)
        self.assertIn("Apra Qualità dei dati", message.body)
        self.assertIn("disattivare", message.body)

    def test_mail_uses_romansh_invoice_language(self):
        self.zev.invoice_language = "rm"
        self.zev.save(update_fields=["invoice_language"])
        self.opt_in()
        self.scan()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "[openZEV] Dis senza valurs mesiradas")
        self.assertIn("Da 01.01.2026 fin 27.01.2026", message.body)
        self.assertIn("Puncts da mesiraziun pertutgads: 1. Dis senza valurs mesiradas en tut: 27.", message.body)
        self.assertIn("«Qualitad da las datas»", message.body)

    def test_revocation_between_commit_and_delivery_skips_mail(self):
        self.opt_in()
        with self.captureOnCommitCallbacks(execute=True):
            scan_community(self.zev.pk)
            ZevAccessGrant.objects.filter(zev=self.zev).delete()
        self.assertFalse(mail.outbox)

    def test_address_change_needs_fresh_consent(self):
        self.opt_in()
        type(self.manager).objects.filter(pk=self.manager.pk).update(email="changed@example.org")
        self.scan()
        self.assertFalse(mail.outbox)
        self.assertFalse(MeteringAlertState.objects.get().email_key)

    def test_consent_survives_a_secret_key_rotation(self):
        self.opt_in()
        with override_settings(SECRET_KEY="rotated"):
            self.scan()
        self.assertEqual(len(mail.outbox), 1)

    def test_uncertain_smtp_outcome_never_raises_retries_or_logs_an_address(self):
        self.opt_in()
        with patch("notifications.emails.EmailMessage.send", side_effect=OSError(self.manager.email)) as send:
            with self.assertLogs("notifications.emails", level="ERROR") as logs:
                self.scan()
                self.scan()
        self.assertNotIn(self.manager.email, str(logs.output))
        self.assertEqual((logs.records[0].zev_id, logs.records[0].exception_class), (self.zev.pk, OSError))
        send.assert_called_once()
        self.assertEqual(self.notes.count(), 1)

    def test_a_broker_failure_keeps_the_bell_and_does_not_fail_the_scan(self):
        self.opt_in()
        with patch("notifications.tasks.send_metering_alert.delay", side_effect=ConnectionError):
            with self.assertLogs("notifications.metering", level="ERROR"):
                self.scan()
        self.assertEqual(self.notes.count(), 1)
        self.assertFalse(mail.outbox)

    @override_settings(JOB_FAILURE_ALERT_EMAIL="operations@example.org")
    def test_a_failed_community_alerts_the_operator_without_details(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with patch("notifications.tasks.scan_community", side_effect=RuntimeError("private")):
            with self.assertLogs("notifications.tasks", level="ERROR") as logs:
                check_metering_coverage.apply()
        self.assertEqual((logs.records[0].zev_id, logs.records[0].exception_class), (self.zev.pk, RuntimeError))
        self.assertEqual(mail.outbox[0].to, ["operations@example.org"])
        self.assertIn(job_alerts._ACTIONS[check_metering_coverage.name], mail.outbox[0].body)
        self.assertNotIn("private", mail.outbox[0].body)

    def test_rollback_or_write_failure_never_advances_checkpoint_or_blocks_the_next_community(self):
        self.opt_in()
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                scan_community(self.zev.pk)
                transaction.set_rollback(True)
        self.assertFalse(mail.outbox)
        other = community("ok")
        with patch("notifications.metering.record_manager_event", wraps=record_manager_event) as write:
            def failing(key, **kwargs):
                if kwargs["zev"] == self.zev:
                    raise RuntimeError
                return record_manager_event(key, **kwargs)

            write.side_effect = failing
            with self.assertLogs("notifications.tasks", level="ERROR"):
                check_metering_coverage()
        self.assertEqual(self.notes.get().zev, other.zev)
        self.assertFalse(MeteringAlertState.objects.get(zev=self.zev).gaps)
        self.scan()
        self.assertEqual(len(mail.outbox), 1)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentScanTests(TransactionTestCase):
    def test_simultaneous_first_scans_share_one_notification_and_mail_attempt(self):
        c = community("race")
        MeteringAlertState.objects.create(zev=c.zev, recipient=c.manager, email_key=email_key(c.manager))
        barrier = Barrier(2)

        def scan():
            try:
                barrier.wait(timeout=10)
                scan_community(c.zev.pk)
            finally:
                connections.close_all()

        with patch("notifications.emails.EmailMessage.send", return_value=1) as send, ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(scan) for _ in range(2)]
            for future in futures:
                future.result(timeout=20)
        self.assertEqual(Notification.objects.filter(type="metering.gap").count(), 1)
        send.assert_called_once()
