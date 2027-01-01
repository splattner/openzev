"""Exercise the API, Valkey and a separate Celery worker with file-only mail."""
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, patch
from uuid import uuid4

from celery import Celery, signals
import pytest
from redis import Redis


def _caches(prefix):
    return {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.environ["TEST_VALKEY_URL"],
        "KEY_PREFIX": prefix,
    }}


def _worker(prefix, database, outbox):
    import django
    from django.conf import settings
    from django.core.cache.backends.redis import RedisCacheClient

    settings.DATABASES["default"]["NAME"] = database
    settings.CACHES = _caches(prefix)
    settings.CELERY_BROKER_TRANSPORT_OPTIONS = {"global_keyprefix": prefix}
    settings.CELERY_TASK_DEFAULT_QUEUE = prefix
    settings.CELERY_WORKER_ENABLE_REMOTE_CONTROL = False
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    settings.EMAIL_FILE_PATH = outbox
    django.setup()

    from config.celery import app

    # Simulate a replica that has not received the new job or reservation.
    primary = RedisCacheClient.get_client
    replica = Mock()
    replica.get.return_value = None

    def get_client(self, key=None, *, write=False):
        return primary(self, key, write=True) if write else replica

    RedisCacheClient.get_client = get_client
    events = Redis.from_url(os.environ["TEST_VALKEY_URL"])

    @signals.task_postrun.connect(weak=False)
    def observe(state, **kwargs):
        events.rpush(prefix + "events", state)

    app.worker_main([
        "worker", "--pool=solo", "--without-gossip", "--without-mingle",
        "--without-heartbeat", "--hostname=" + prefix + "@%h", "--loglevel=WARNING",
    ])


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
def test_reset_handoff_uses_primary_and_redelivery_is_a_noop(tmp_path, settings, monkeypatch):
    from django.db import connection
    from rest_framework.test import APIClient

    from accounts import link_mail
    from audit.models import AuditEvent
    from config.cache import get_primary
    from testing.helpers import make_user

    url = os.environ.get("TEST_VALKEY_URL")
    if not url or connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL and TEST_VALKEY_URL")
    prefix = f"link-test-{uuid4().hex}-"
    for key in ("CELERY_BROKER_URL", "CELERY_BROKER_READ_URL", "CELERY_BROKER_WRITE_URL"):
        monkeypatch.setenv(key, url)
    settings.CACHES = _caches(prefix)
    settings.SECRET_KEY = uuid4().hex
    user = make_user("recovery")
    events = Redis.from_url(url, decode_responses=True, socket_timeout=40)
    sender = Celery("link-test", broker=url, set_as_current=False, fixups=[])
    sender.conf.broker_transport_options = {"global_keyprefix": prefix}
    sender.conf.task_default_queue = prefix
    task = sender.tasks[link_mail.deliver_account_link.name]
    worker = subprocess.Popen(
        [sys.executable, "-m", "accounts.test_link_worker", prefix, connection.settings_dict["NAME"], str(tmp_path)],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, DJANGO_SETTINGS_MODULE="config.settings_test", DEBUG="True",
                 SECRET_KEY=settings.SECRET_KEY, CELERY_RESULT_BACKEND=url),
    )
    try:
        with patch.object(link_mail, "deliver_account_link", task):
            response = APIClient().post("/api/v1/auth/password-reset/", {"email": user.email}, format="json")
        assert response.status_code == 202
        job_id = get_primary(link_mail._slot(link_mail.RESET, user.email))
        assert job_id
        assert events.blpop(prefix + "events", timeout=30) == (prefix + "events", "SUCCESS")
        task.delay(job_id)
        assert events.blpop(prefix + "events", timeout=30) == (prefix + "events", "SUCCESS")
        message, = tmp_path.glob("*.log")
        assert "To: " + user.email in message.read_text()
        assert AuditEvent.objects.filter(action_type="password.reset_requested").count() == 1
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
