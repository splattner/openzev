"""Bounded Celery diagnostics shared by system health and the metrics exporter."""

from contextlib import contextmanager
from functools import partial

from django.conf import settings
from kombu import Producer
from kombu.exceptions import ChannelError
from kombu.pidbox import Mailbox

PING_TIMEOUT_SECONDS = 1.0
QUEUE_TIMEOUT_SECONDS = 1.0


class _ProbeMailbox(Mailbox):
    """Publish only on the probe connection, without publication retries.

    Celery's shared control mailbox can acquire a producer from the normal
    application pool even when ping receives an explicit connection. Kombu
    also retries publication independently of connection establishment.
    """

    @contextmanager
    def producer_or_acquire(self, producer=None, channel=None):
        with Producer(channel, auto_declare=False) as probe_producer:
            probe_producer.publish = partial(
                probe_producer.publish, retry_policy={"max_retries": 0}
            )
            yield probe_producer


def _ping_workers(app, conn):
    mailbox = _ProbeMailbox(
        app.conf.control_exchange,
        type="fanout",
        connection=conn,
        serializer=app.conf.task_serializer,
        accept=app.conf.accept_content,
    )
    try:
        # Stop once every worker queue bound to the control exchange replied, instead of
        # always waiting out the timeout; a crashed or slow worker still gets the full timeout.
        limit = len({queue for *_, queue in conn.default_channel.get_table(mailbox.exchange.name)}) or None
    except Exception:  # noqa: BLE001 — a transport without a binding table: wait as before
        limit = None
    return mailbox.multi_call("ping", timeout=PING_TIMEOUT_SECONDS, limit=limit)


def _redis_depth(channel, queue):
    # Kombu checks every priority bucket. Redis deletes empty lists, so
    # a successful existence check can report that no bucket exists.
    try:
        return int(channel.queue_declare(queue=queue, passive=True).message_count)
    except ChannelError as exc:
        if exc.method_name == "Channel.queue_declare" and str(exc.reply_code) == "404":
            return 0
        raise


def probe_celery() -> dict:
    """Report ping and depth independently. Missing readings stay unknown."""
    workers_responding: int | None = None
    queue_depth: int | None = None
    error: str | None = None

    try:
        from config.celery import app as celery_app

        # The ping timeout only bounds waiting for replies. Bound connection
        # establishment and broker socket operations too, and disable Kombu's
        # default connection retries for this diagnostic.
        with celery_app.connection_for_write(
            connect_timeout=QUEUE_TIMEOUT_SECONDS,
            transport_options={
                **celery_app.conf.broker_transport_options,
                "socket_connect_timeout": QUEUE_TIMEOUT_SECONDS,
                "socket_timeout": QUEUE_TIMEOUT_SECONDS,
                "max_retries": 0,
            },
        ) as conn:
            conn.ensure_connection(max_retries=0)
            try:
                replies = _ping_workers(celery_app, conn)
                workers_responding = len(replies or [])
            except Exception as exc:  # noqa: BLE001
                error = type(exc).__name__
            try:
                if conn.transport.driver_type == "redis":
                    queue = celery_app.conf.task_default_queue
                    queue_depth = _redis_depth(conn.default_channel, queue)
            except Exception:  # noqa: BLE001 — queue depth is optional diagnostics
                pass
    except Exception as exc:  # noqa: BLE001 — broker may simply not be running
        # Exception messages can contain broker URLs/credentials. The class is
        # sufficient diagnostic detail for this admin payload.
        error = type(exc).__name__

    if workers_responding is None:
        status = "unknown"
    elif workers_responding == 0:
        status = "degraded"
    else:
        status = "ok"

    payload: dict = {
        "status": status,
        "workers_responding": workers_responding,
        "queue_depth": queue_depth,
        "broker_configured": bool(settings.CELERY_BROKER_URL),
    }
    if error:
        payload["detail"] = error[:200]
    return payload
