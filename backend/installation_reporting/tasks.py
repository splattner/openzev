from celery import shared_task

from . import delivery


@shared_task(soft_time_limit=60)
def run_installation_reporting():
    delivery.tick()
