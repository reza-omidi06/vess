"""
Recording schedules and the clip index.

RecordingSchedule mirrors Shinobi's record modes (continuous / motion /
scheduled / off) plus retention and segment length. Recording rows are the
index of mp4/fmp4 segments written by MediaMTX to the shared volume; the
`index_recordings` Celery task scans the volume and creates them.
"""
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.cameras.models import Camera


class StorageSettings(models.Model):
    organization = models.OneToOneField(
        "accounts.Organization", on_delete=models.CASCADE, related_name="storage_settings",
    )
    export_folder = models.CharField(max_length=180, default="exports")
    snapshot_folder = models.CharField(max_length=180, default="snapshots")
    rule_folder = models.CharField(max_length=180, blank=True, default="")
    recording_folder = models.CharField(max_length=180, blank=True, default="")
    previous_recording_folders = models.JSONField(default=list, blank=True)
    recording_volumes = models.JSONField(default=dict, blank=True)


class RecordingSchedule(models.Model):
    class Mode(models.TextChoices):
        OFF = "off", _("خاموش")
        CONTINUOUS = "continuous", _("پیوسته")
        MOTION = "motion", _("مبتنی بر حرکت")
        SCHEDULED = "scheduled", _("زمان‌بندی‌شده")

    camera = models.OneToOneField(
        Camera, on_delete=models.CASCADE, related_name="schedule"
    )
    mode = models.CharField(max_length=12, choices=Mode.choices, default=Mode.OFF)
    # weekly[<0-6>] = list of {"from": "HH:MM", "to": "HH:MM"} for scheduled mode
    weekly = models.JSONField(default=dict, blank=True)
    retention_days = models.PositiveIntegerField(_("نگهداری (روز)"), default=14)
    segment_seconds = models.PositiveIntegerField(default=60)
    pre_event_seconds = models.PositiveIntegerField(default=5)
    post_event_seconds = models.PositiveIntegerField(default=10)

    class Meta:
        verbose_name = _("زمان‌بندی ضبط")
        verbose_name_plural = _("زمان‌بندی‌های ضبط")

    def __str__(self):
        return f"{self.camera.name}: {self.get_mode_display()}"


class Recording(models.Model):
    class Status(models.IntegerChoices):
        BUILDING = 0, _("در حال ضبط")
        COMPLETE = 1, _("کامل")
        ARCHIVED = 3, _("بایگانی")

    camera = models.ForeignKey(
        Camera, on_delete=models.CASCADE, related_name="recordings"
    )
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField(null=True, blank=True)
    file_path = models.CharField(max_length=500, unique=True)
    size = models.BigIntegerField(default=0)  # bytes
    duration = models.FloatField(default=0)  # seconds
    status = models.IntegerField(choices=Status.choices, default=Status.COMPLETE)
    has_motion = models.BooleanField(default=False)

    class Meta:
        verbose_name = _("ضبط")
        verbose_name_plural = _("ضبط‌ها")
        ordering = ("-start",)
        indexes = [models.Index(fields=["camera", "start"])]

    def __str__(self):
        return f"{self.camera.name} @ {self.start:%Y-%m-%d %H:%M}"


class ExportJob(models.Model):
    """Evidence export request (clip cut from recordings)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("در صف")
        RUNNING = "running", _("در حال پردازش")
        DONE = "done", _("آماده")
        FAILED = "failed", _("ناموفق")

    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="exports")
    requested_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True
    )
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    output_file = models.CharField(max_length=500, blank=True, default="")
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"Export {self.camera.name} {self.start:%Y-%m-%d %H:%M}"
