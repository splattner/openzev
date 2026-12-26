"""Record each completed Beat tick, including idle ticks."""

from django_celery_beat.schedulers import DatabaseScheduler

from .workload_metrics import record_tick


class MonitoredDatabaseScheduler(DatabaseScheduler):
    def tick(self, *args, **kwargs):
        delay = super().tick(*args, **kwargs)
        record_tick()
        return delay
