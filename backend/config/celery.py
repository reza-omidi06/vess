import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("persiansecure")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Periodic jobs — health checks and recording indexing.
app.conf.beat_schedule = {
    "camera-health-check": {
        "task": "apps.cameras.tasks.health_check_all",
        "schedule": 30.0,  # seconds
    },
    "camera-device-info": {
        "task": "apps.cameras.tasks.refresh_device_info",
        "schedule": 300.0,
    },
    "index-recordings": {
        "task": "apps.recordings.tasks.index_recordings",
        "schedule": 60.0,
    },
    "apply-retention": {
        "task": "apps.recordings.tasks.apply_retention",
        "schedule": crontab(minute=0),  # hourly
    },
    "run-analytics-rules": {
        "task": "apps.analytics.tasks.run_enabled_rules",
        "schedule": 5.0,
    },
    "sync-federation": {
        "task": "apps.federation.tasks.sync_all_servers",
        "schedule": 60.0,
    },
}


@app.task(bind=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
