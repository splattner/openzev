import logging

from celery import shared_task

from config.job_alerts import mark_job_failed
from config.logging import Event
from zev.models import Zev

from .emails import deliver_metering_alert
from .metering import scan_community

logger = logging.getLogger(__name__)


@shared_task(ignore_result=True)
def check_metering_coverage():
    for zev_id in list(Zev.objects.filter(disabled_at=None).order_by("pk").values_list("pk", flat=True)):
        try:
            scan_community(zev_id)
        except Exception as error:
            logger.error(Event.METERING_SCAN_FAILED, extra={"zev_id": zev_id, "exception_class": type(error)})
            mark_job_failed()


@shared_task(ignore_result=True)
def send_metering_alert(state_id, notification_id, created_at):
    """Separate from the scan, so a slow mail server cannot hold up other communities."""
    deliver_metering_alert(state_id, notification_id, created_at)
