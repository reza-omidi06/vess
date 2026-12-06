"""
Video analytics: rules + detection results (ALPR plate reads, object detections).

A rule attaches an analytics kind (motion / object / alpr) to a camera with a
JSON config (sensitivity, detection zones as polygons, object classes, plate
country/whitelist). Workers in tasks.py run the detector and persist results
here plus raise an Event so alarms surface in the normal alarm feed.
"""
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import Organization
from apps.cameras.models import Camera


class AnalyticsRule(models.Model):
    class Kind(models.TextChoices):
        MOTION = "motion", _("حرکت")
        OBJECT = "object", _("تشخیص شیء")
        ALPR = "alpr", _("پلاک خودرو")
        FIRE = "fire", _("آتش")
        SMOKE = "smoke", _("دود")
        TRIPWIRE = "tripwire", _("عبور از خط")
        OFFLINE = "offline", _("قطع تصویر")
        OBJECT_CHANGE = "object_change", _("جابه‌جایی یا برداشتن شیء")
        EXTERNAL = "external", _("الگوی وابسته به دستگاه یا موتور تحلیل")

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="analytics_rules"
    )
    camera = models.ForeignKey(
        Camera, on_delete=models.CASCADE, related_name="analytics_rules"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    enabled = models.BooleanField(default=True)
    # Free-form detector config: {sensitivity, zones:[[[x,y],...]], classes:[...],
    #   country, min_confidence, interval_seconds}
    config = models.JSONField(default=dict, blank=True)
    object_reference = models.BinaryField(default=bytes, editable=False)
    interval_seconds = models.PositiveIntegerField(default=15)

    class Meta:
        verbose_name = _("قانون تحلیل")
        verbose_name_plural = _("قوانین تحلیل")
        constraints = [
            models.UniqueConstraint(
                fields=["camera", "kind"], condition=models.Q(kind__in=["object", "alpr", "fire", "smoke"]),
                name="one_analytics_rule_per_legacy_detector",
            ),
        ]

    def __str__(self):
        return f"{self.camera.name} — {self.get_kind_display()}"


class CameraResultQuerySet(models.QuerySet):
    def operational(self):
        return self.filter(camera__in=Camera.objects.operational(), confidence__gte=0, confidence__lte=100)


class PlateRead(models.Model):
    """A single license-plate recognition result."""

    objects = CameraResultQuerySet.as_manager()
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="plate_reads"
    )
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="plate_reads")
    plate = models.CharField(max_length=32, db_index=True)
    confidence = models.FloatField(default=0)
    country = models.CharField(max_length=8, blank=True, default="ir")
    snapshot = models.ImageField(upload_to="plates/", null=True, blank=True)
    watchlist_hit = models.BooleanField(default=False)
    event = models.ForeignKey(
        "events.Event", on_delete=models.SET_NULL, null=True, blank=True
    )
    ts = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("خواندن پلاک")
        verbose_name_plural = _("خواندن‌های پلاک")
        ordering = ("-ts",)

    def __str__(self):
        return f"{self.plate} ({self.confidence:.0f}%)"


class ObjectDetection(models.Model):
    """A single object-detection result (person, car, ...)."""

    objects = CameraResultQuerySet.as_manager()
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="object_detections"
    )
    camera = models.ForeignKey(
        Camera, on_delete=models.CASCADE, related_name="object_detections"
    )
    label = models.CharField(max_length=40, db_index=True)
    confidence = models.FloatField(default=0)
    bbox = models.JSONField(default=list, blank=True)  # [x, y, w, h] normalized
    snapshot = models.ImageField(upload_to="objects/", null=True, blank=True)
    event = models.ForeignKey(
        "events.Event", on_delete=models.SET_NULL, null=True, blank=True
    )
    ts = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("تشخیص شیء")
        verbose_name_plural = _("تشخیص‌های شیء")
        ordering = ("-ts",)

    def __str__(self):
        return f"{self.label} ({self.confidence:.0f}%)"


class MotionHeatmap(models.Model):
    """
    Per-camera, per-day accumulation of WHERE motion happens, on a coarse
    GRID_W×GRID_H grid (KiwiVision-style heatmap). Workers add each frame
    diff's per-cell activity; the API sums a date range for display.
    """

    GRID_W = 32
    GRID_H = 18

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="heatmaps"
    )
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="heatmaps")
    date = models.DateField(db_index=True)
    # grid[row][col] = accumulated activity (ints)
    grid = models.JSONField(default=list, blank=True)
    samples = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("camera", "date")
        verbose_name = _("نقشه حرارتی حرکت")
        verbose_name_plural = _("نقشه‌های حرارتی حرکت")

    def __str__(self):
        return f"{self.camera.name} — {self.date}"


class PlateWatchlistQuerySet(models.QuerySet):
    def operational(self):
        from django.conf import settings

        valid = self.exclude(plate__contains="?")
        return valid if settings.VMS_DEMO_MODE else valid.filter(demo=False)


class PlateWatchlist(models.Model):
    """Plates of interest — a match raises a critical alarm."""

    objects = PlateWatchlistQuerySet.as_manager()
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="plate_watchlist"
    )
    plate = models.CharField(max_length=32, db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    active = models.BooleanField(default=True)
    demo = models.BooleanField(default=False)

    class Meta:
        unique_together = ("organization", "plate")

    def __str__(self):
        return self.plate
