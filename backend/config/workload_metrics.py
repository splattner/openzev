"""Record only code-defined dimensions in the local Prometheus data directory."""

from contextlib import suppress
from functools import cache, wraps
import logging
import os
from pathlib import Path

from django.conf import settings

from .log_context import code_name
from .logging import Event, HTTP_METHODS

logger = logging.getLogger(__name__)
_failed = None


def _instrument(record):
    @wraps(record)
    def guarded(*args):
        global _failed
        directory = os.environ.get("PROMETHEUS_MULTIPROC_DIR")
        if not directory or _failed == (directory, os.getpid()):
            return
        try:
            record(*args)
        except Exception:
            # Stop publishing incomplete totals and report once per writer.
            _failed = (directory, os.getpid())
            with suppress(OSError):
                (Path(directory) / ".active").unlink()
            logger.exception(Event.METRICS_RECORD_FAILED)

    return guarded


# Lazy construction matters: an unlabelled gauge opens its file immediately.
@cache
def _series(pid, factory, *labels):
    """Serialize only first writes. Updating an existing series needs no new pages."""
    import fcntl

    directory = os.environ["PROMETHEUS_MULTIPROC_DIR"]
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # A full tmpfs can SIGBUS on mmap writes. Leave 1 MiB of headroom
        # for the bounded keys of a new series (at most 12 histogram values).
        fcntl.flock(fd, fcntl.LOCK_EX)
        space = os.fstatvfs(fd)
        if space.f_bavail * space.f_frsize < 1024 * 1024 or not (Path(directory) / ".active").exists():
            raise OSError("Workload metrics storage unavailable")
        metric = factory()
        return metric.labels(*labels) if labels else metric
    finally:
        os.close(fd)


@cache
def _requests():
    from prometheus_client import Histogram

    return Histogram(
        "openzev_http_request_duration_seconds", "Time until Django returns a response.",
        ("method", "status", "view"), registry=None,
        buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
    )


@_instrument
def record_response(request, response, seconds):
    match = getattr(request, "resolver_match", None)
    view = code_name(getattr(match, "view_name", None)) or "unresolved"
    method = request.method if request.method in HTTP_METHODS else "OTHER"
    status = response.status_code
    _series(os.getpid(), _requests, method, str(status) if 100 <= status <= 599 else "other", view).observe(seconds)


@cache
def _rejections():
    from prometheus_client import Counter

    return Counter(
        "openzev_throttle_rejections_total", "Rejections by rate limit.", ("scope",), registry=None,
    )


@_instrument
def record_rejection(scope):
    if scope in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]:
        _series(os.getpid(), _rejections, scope).inc()


@cache
def _attempts():
    from prometheus_client import Counter

    return Counter(
        "openzev_celery_task_attempts_total", "Completed Celery attempts.", ("task", "outcome"), registry=None,
    )


@_instrument
def record_attempt(task, state):
    if state in ("SUCCESS", "FAILURE", "RETRY") and code_name(task.name) and task.name in task.app.tasks:
        _series(os.getpid(), _attempts, task.name, state.lower()).inc()


def _last_tick():
    from prometheus_client import Gauge

    return Gauge(
        "openzev_celery_beat_last_tick_timestamp_seconds", "Last completed Beat scheduler tick.",
        multiprocess_mode="mostrecent", registry=None,
    )


@_instrument
def record_tick():
    _series(os.getpid(), _last_tick).set_to_current_time()
