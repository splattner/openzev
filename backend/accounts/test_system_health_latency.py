"""The system-health ping returns once every worker bound to the control exchange answered."""

import threading
import time
import uuid
from contextlib import suppress

import pytest
from kombu import Connection
from kombu.pidbox import Mailbox

from config import broker_health
from config.celery import app


@pytest.mark.parametrize(
    ("answering", "silent", "timeout", "fast"),
    [
        (("w1@host", "w2@host"), (), 3.0, True),
        (("up@host",), ("down@host",), 0.5, False),  # a crashed worker leaves its queue bound
        ((), (), 0.3, False),  # nothing bound: no limit
    ],
)
def test_ping_stops_once_every_bound_worker_answered(monkeypatch, answering, silent, timeout, fast):
    namespace = f"health-{uuid.uuid4().hex}"  # the memory transport's broker state is process-global
    monkeypatch.setitem(app.conf, "control_exchange", namespace)
    monkeypatch.setattr(broker_health, "PING_TIMEOUT_SECONDS", timeout)
    stop = threading.Event()

    def drain():
        while not stop.is_set():
            with suppress(TimeoutError):
                workers.drain_events(timeout=0.05)

    with Connection("memory://") as workers:
        mailbox = Mailbox(namespace, type="fanout", accept=["json"], serializer="json")(workers)
        for hostname in silent:
            mailbox.get_queue(hostname)(workers.default_channel).declare()
        for hostname in answering:
            mailbox.Node(hostname, channel=workers.default_channel, handlers={"ping": lambda state: "pong"}).listen()
        thread = threading.Thread(target=drain)
        thread.start()
        # The in-memory transport polls; Redis blocks on the reply queue instead.
        with Connection("memory://", transport_options={"polling_interval": 0.01}) as conn:
            started = time.monotonic()
            try:
                replies = broker_health._ping_workers(app, conn)
            finally:
                elapsed = time.monotonic() - started
                stop.set()
                thread.join()

    assert sorted(next(iter(reply)) for reply in replies) == sorted(answering)
    if fast:
        assert elapsed < 1.5
    else:
        assert elapsed >= timeout
