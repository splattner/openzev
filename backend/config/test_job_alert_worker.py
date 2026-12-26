"""Exercise real prefork delivery on CI's isolated Valkey, with file-only mail."""

import os
from pathlib import Path
import subprocess
import sys
from time import sleep, time
from uuid import uuid4

from celery import Celery, signals
import pytest
from redis import Redis


def _worker(prefix, outbox):
    import django
    from django.conf import settings

    url = os.environ["TEST_VALKEY_URL"]
    settings.CELERY_BROKER_TRANSPORT_OPTIONS = {"global_keyprefix": prefix}
    settings.CELERY_RESULT_BACKEND_TRANSPORT_OPTIONS = {"global_keyprefix": prefix}
    settings.CELERY_TASK_DEFAULT_QUEUE = prefix
    settings.CELERY_WORKER_ENABLE_REMOTE_CONTROL = False
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.CELERY_TASK_IGNORE_RESULT = True
    settings.CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": url, "KEY_PREFIX": prefix,
    }}
    settings.JOB_FAILURE_ALERT_EMAIL = "ops@example.org"
    settings.EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    settings.EMAIL_FILE_PATH = outbox
    django.setup()

    from backups import tasks as backups
    from backups.restore_zev import RestoreRefused
    from config.celery import app
    from privacy import sweep
    from tariffs import tasks as tariffs
    from tariffs.importers.remote import TariffFetchError

    def fetch(source_id, **kwargs):
        if source_id == "recover" and tariffs.fetch_dynamic_prices.request.retries:
            return {}
        raise TariffFetchError("test outage")

    def refuse(job_id):
        raise RestoreRefused("test conflict", {})

    tariffs.fetch_dynamic_prices_impl = fetch
    tariffs.fetch_dynamic_prices.default_retry_delay = 0
    backups.execute_restore_job = refuse
    sweep.sweep = lambda: sleep(30)
    events = Redis.from_url(url)

    @signals.task_postrun.connect(weak=False)
    def observe(task, state, **kwargs):
        # A terminating child can unwind through postrun without a state.
        # Only the parent can report the hard timeout in that case.
        if state is not None:
            events.rpush(prefix + "events", f"{task.name} {state}")

    app.worker_main([
        "worker", "--pool=prefork", "--concurrency=1", "--without-gossip", "--without-mingle",
        "--without-heartbeat", "--hostname=" + prefix + "@%h", "--loglevel=WARNING",
    ])


@pytest.mark.integration
def test_prefork_alerts_with_shared_cache(tmp_path, monkeypatch):
    url = os.environ.get("TEST_VALKEY_URL")
    if not url:
        pytest.skip("Set TEST_VALKEY_URL to exercise the prefork worker")
    for key in ("CELERY_BROKER_URL", "CELERY_BROKER_READ_URL", "CELERY_BROKER_WRITE_URL"):
        monkeypatch.setenv(key, url)
    prefix = f"job-alert-{uuid4().hex}-"
    # The socket must outlive BLPOP while Celery replaces a timed-out child.
    events = Redis.from_url(url, decode_responses=True, socket_timeout=40)
    sender = Celery("alert-test", broker=url, set_as_current=False, fixups=[])
    sender.conf.broker_transport_options = {"global_keyprefix": prefix}
    sender.conf.task_default_queue = prefix

    def expect(task, *states):
        for state in states:
            assert events.blpop(prefix + "events", timeout=30) == (prefix + "events", f"{task} {state}")

    def messages():
        return [path.read_text() for path in tmp_path.glob("*.log")]

    worker = subprocess.Popen(
        [sys.executable, "-m", "config.test_job_alert_worker", prefix, str(tmp_path)],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, DJANGO_SETTINGS_MODULE="config.settings_test", DEBUG="True",
                 CELERY_BROKER_URL=url, CELERY_RESULT_BACKEND=url, DATABASE_URL="sqlite:///:memory:"),
    )
    try:
        fetch = "tariffs.tasks.fetch_dynamic_prices"
        restore = "backups.tasks.run_restore_job"
        deliver = "config.job_alerts.send_job_alert"
        sender.send_task(fetch, args=["recover"], ignore_result=True)
        expect(fetch, "RETRY", "SUCCESS")
        sender.send_task(restore, args=["refused"], ignore_result=True)
        expect(restore, "FAILURE")
        failed = sender.send_task(fetch, args=["exhaust"], ignore_result=True)
        expect(fetch, "RETRY", "RETRY", "FAILURE")
        expect(deliver, "SUCCESS")
        assert len(messages()) == 1 and failed.id in messages()[0]
        assert events.exists(f"{prefix}:1:job-alert:delivery:{fetch}:{failed.id}")

        # A hard timeout is reported by the parent. The replacement child
        # must also see the first child's delivery reservation.
        lost = sender.send_task("privacy.tasks.sweep_personal_data", time_limit=1, ignore_result=True)
        expect(deliver, "SUCCESS")
        sender.send_task(deliver, args=[fetch, failed.id, int(time())], ignore_result=True)
        expect(deliver, "SUCCESS")
        assert len(messages()) == 2 and any(lost.id in message for message in messages())
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=15)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()
        sender.close()
        for key in events.scan_iter(match=prefix + "*"):
            events.delete(key)
        events.close()


if __name__ == "__main__":
    _worker(*sys.argv[1:])
