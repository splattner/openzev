import logging
from logging.config import dictConfig
import os

from billiard.exceptions import TimeLimitExceeded, WorkerLostError
from celery import Celery, signals
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .job_alerts import queue_job_alert
from .log_context import LogContext, account_id, code_name, correlation_key, current_context
from .logging import Event
from .workload_metrics import record_attempt

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("openzev")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

logger = logging.getLogger(__name__)


@signals.setup_logging.connect
def configure_logging(**kwargs):
    # Use Django's logging configuration for Celery.
    dictConfig(settings.LOGGING)


@signals.worker_ready.connect
def worker_ready(**kwargs):
    logger.info(Event.WORKER_READY)
    if settings.JOB_FAILURE_ALERT_EMAIL:
        try:
            validate_email(settings.JOB_FAILURE_ALERT_EMAIL)
        except ValidationError:
            logger.warning(Event.ALERT_RECIPIENT_INVALID)


@signals.beat_init.connect
def beat_ready(**kwargs):
    logger.info(Event.BEAT_READY)


@signals.before_task_publish.connect
def propagate_context(headers=None, **kwargs):
    if headers is None:
        return
    # Retries can carry old headers. Replace our own fields only, leaving
    # the broker's correlation_id, root_id and task arguments untouched.
    fields = current_context.get().fields()
    if "request_id" in fields:
        fields.setdefault("correlation_id", fields["request_id"])
    for key in ("request_id", "correlation_id", "user_id"):
        header = f"openzev_{key}"
        if key in fields:
            headers[header] = fields[key]
        else:
            headers.pop(header, None)


@signals.task_revoked.connect
def log_expired_account_link(sender, expired=False, **kwargs):
    if expired and sender.name == "accounts.tasks.deliver_account_link":
        logger.warning(Event.LINK_REQUEST_EXPIRED)


@signals.task_prerun.connect
def bind_task_context(task, task_id, kwargs, **options):
    request = task.request
    # Eager execution does not send before_task_publish. A real worker
    # must start from the message alone, even with a reused process.
    parent = current_context.get().fields() if request.is_eager else {}
    headers = request.headers if isinstance(request.headers, dict) else {}
    request_id = correlation_key(headers.get("openzev_request_id")) or parent.get("request_id")
    task_id = correlation_key(task_id)
    context = LogContext(
        request_id=request_id,
        user_id=account_id(headers.get("openzev_user_id")) or parent.get("user_id"),
        task_name=code_name(task.name),
        task_id=task_id,
        correlation_id=(
            correlation_key((kwargs or {}).get("correlation_id"))
            or correlation_key(headers.get("openzev_correlation_id"))
            or parent.get("correlation_id")
            or request_id
            or task_id
        ),
    )
    # The request belongs to this invocation, including nested eager tasks.
    request._log_context_token = current_context.set(context)


@signals.task_postrun.connect
def count_task_attempt(task, state=None, **kwargs):
    # Failure and retry signals describe the same attempt as task_postrun.
    record_attempt(task, state)


@signals.task_postrun.connect
def alert_failed_job(task, task_id, state=None, retval=None, **kwargs):
    # Postrun keeps the original exception type (task_failure may replace
    # non-pickleable exceptions like RestoreRefused with their parent class).
    # Some tasks retain a failed business outcome and return normally.
    job = vars(task.request).pop("_failed_job", None)
    if state == "FAILURE":
        queue_job_alert(task.name, task_id, retval, handled=job)
    elif state == "SUCCESS" and job:
        queue_job_alert(task.name, task_id, handled=job)


@signals.task_failure.connect
def alert_lost_worker(sender, task_id, exception, **kwargs):
    # A surviving prefork parent can report a child that never reached postrun.
    if isinstance(exception, (WorkerLostError, TimeLimitExceeded)):
        queue_job_alert(sender.name, task_id)


@signals.task_postrun.connect
def reset_task_context(task, **kwargs):
    token = vars(task.request).pop("_log_context_token", None)
    if token is not None:
        current_context.reset(token)
