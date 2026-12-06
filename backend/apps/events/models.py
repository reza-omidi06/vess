"""
Events / alarms and bookmarks.

An Event is any notable occurrence: motion, ALPR hit, object detection,
camera offline or tampering. Operators acknowledge and clear alarms; the
frontend receives new events in real time over the WebSocket consumer.
"""
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import Organization, User
from apps.cameras.models import Camera


class EventType(models.TextChoices):
    MOTION = "motion", _("حرکت")
    ALPR = "alpr", _("پلاک خودرو")
    OBJECT = "object", _("تشخیص شیء")
    FIRE = "fire", _("آتش")
    SMOKE = "smoke", _("دود")
    TRIPWIRE = "tripwire", _("عبور از خط")
    OFFLINE = "offline", _("قطع ارتباط")
    OBJECT_CHANGE = "object_change", _("جابه‌جایی یا برداشتن شیء")
    TAMPER = "tamper", _("دستکاری")
    MANUAL = "manual", _("دستی")


class Severity(models.TextChoices):
    INFO = "info", _("اطلاع")
    WARNING = "warning", _("هشدار")
    CRITICAL = "critical", _("بحرانی")


class EventQuerySet(models.QuerySet):
    def operational(self):
        from django.conf import settings
        from apps.cameras.models import Camera

        return self if settings.VMS_DEMO_MODE else self.exclude(camera__in=Camera.objects.demo())

    def active(self):
        return self.filter(archive_batch__isnull=True)


class Event(models.Model):
    class ClipStatus(models.TextChoices):
        PENDING = "pending", _("در حال ضبط")
        READY = "ready", _("آماده")
        FAILED = "failed", _("ناموفق")

    objects = EventQuerySet.as_manager()
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="events"
    )
    camera = models.ForeignKey(
        Camera, on_delete=models.CASCADE, related_name="events", null=True, blank=True
    )
    type = models.CharField(max_length=16, choices=EventType.choices)
    severity = models.CharField(
        max_length=10, choices=Severity.choices, default=Severity.INFO
    )
    details = models.JSONField(default=dict, blank=True)
    snapshot = models.ImageField(upload_to="events/", null=True, blank=True)
    clip_status = models.CharField(max_length=8, choices=ClipStatus.choices, blank=True, default="")
    clip_folder = models.CharField(max_length=215, blank=True, default="")
    sms_rule = models.ForeignKey(
        "analytics.AnalyticsRule", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="+",
    )
    ts = models.DateTimeField(auto_now_add=True, db_index=True)

    # Alarm lifecycle
    acknowledged = models.BooleanField(default=False)
    ack_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="acked_events"
    )
    ack_at = models.DateTimeField(null=True, blank=True)
    cleared = models.BooleanField(default=False)
    archive_batch = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = _("رویداد")
        verbose_name_plural = _("رویدادها")
        ordering = ("-ts",)
        indexes = [models.Index(fields=["organization", "-ts"])]

    def __str__(self):
        return f"{self.get_type_display()} @ {self.ts:%Y-%m-%d %H:%M}"


SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}


class AutomationRule(models.Model):
    """
    Genetec-style event-to-action rule: when an Event matching the trigger is
    created, run the configured action. Executed asynchronously by
    apps.events.tasks.run_automation (wired via post_save signal).
    """

    class Action(models.TextChoices):
        WEBHOOK = "webhook", _("فراخوانی وب‌هوک")
        UNLOCK_DOOR = "unlock_door", _("بازکردن در")
        LOCK_DOOR = "lock_door", _("قفل‌کردن در")
        SET_THREAT = "set_threat", _("تغییر سطح تهدید")
        SEND_SMS = "send_sms", _("ارسال پیامک")
        VOICE_CALL = "voice_call", _("تماس صوتی")

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="automation_rules"
    )
    name = models.CharField(_("نام قانون"), max_length=120)
    enabled = models.BooleanField(default=True)
    # Trigger filters — blank/null means "any".
    event_type = models.CharField(max_length=16, blank=True, default="")
    min_severity = models.CharField(
        max_length=10, choices=Severity.choices, default=Severity.INFO
    )
    camera = models.ForeignKey(
        Camera, on_delete=models.CASCADE, null=True, blank=True,
        related_name="automation_rules",
    )
    # Action + parameters ({url} | {door} | {level}).
    action = models.CharField(max_length=16, choices=Action.choices)
    params = models.JSONField(default=dict, blank=True)
    last_run = models.DateTimeField(null=True, blank=True)
    run_count = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = _("قانون خودکارسازی")
        verbose_name_plural = _("قوانین خودکارسازی")
        ordering = ("name",)

    def __str__(self):
        return self.name

    def matches(self, event):
        if not self.enabled:
            return False
        if self.event_type and event.type != self.event_type:
            return False
        if self.camera_id and event.camera_id != self.camera_id:
            return False
        return SEVERITY_ORDER.get(event.severity, 0) >= SEVERITY_ORDER.get(
            self.min_severity, 0
        )


class Bookmark(models.Model):
    """A named marker on a camera's timeline (for later review)."""

    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="bookmarks")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    start = models.DateTimeField()
    end = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-start",)

    def __str__(self):
        return f"{self.camera.name}: {self.note}"
