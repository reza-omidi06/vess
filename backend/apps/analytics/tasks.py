"""
Analytics workers.

All detection kinds run from `run_enabled_rules` (celery beat, every 20s):
  motion   — real frame differencing (two frames 1.2s apart, Pillow mean |Δ|)
  tripwire — same diff, but scored only inside a corridor around a user-drawn
             line; a crossing raises a critical alarm with a snapshot
  fire     — colorimetric flame detection on a snapshot (detectors.detect_fire)
  smoke    — desaturated-haze detection on a snapshot (detectors.detect_smoke)
  alpr     — license plates via pluggable detector (+watchlist matching)
  object   — object detection via pluggable detector

Every motion/tripwire diff also feeds the per-camera MotionHeatmap grid.
"""
import glob
import io
import logging
import os
import subprocess
import tempfile

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db.models import Q

from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg

from . import detectors, heatmap

logger = logging.getLogger(__name__)


@shared_task
def run_enabled_rules():
    """Dispatch each enabled analytics rule to its worker."""
    dispatched = 0
    for rule in _active_rules():
        if cache.add(f"analytics:interval:{rule.pk}", True, max(5, rule.interval_seconds)):
            dispatched += dispatch_rule(rule)
    return dispatched


def _active_rules():
    from apps.cameras.models import Camera
    from .models import AnalyticsRule

    rules = AnalyticsRule.objects.filter(
        enabled=True, camera__in=Camera.objects.operational().filter(enabled=True),
    ).select_related("camera")
    if not settings.VMS_DEMO_MODE:
        rules = rules.filter(Q(config__demo__isnull=True) | Q(config__demo=False))
    return rules


def dispatch_rule(rule):
    worker = {
        "tripwire": tripwire_worker, "fire": fire_worker, "smoke": smoke_worker,
        "alpr": alpr_worker, "object": object_worker,
    }.get(rule.kind)
    if rule.kind == "motion":
        motion_worker.delay(rule.camera_id, rule_id=rule.pk)
    elif worker:
        worker.delay(rule.pk)
    else:
        return False
    return True


def _frame_diff(camera, gap_seconds=1.2):
    """
    Grab two frames `gap_seconds` apart; return (diff_L_image, first_frame_jpeg)
    or (None, None). The diff is shared by motion, tripwire and the heatmap.
    """
    url = media_client.playback_urls(camera)["rtsp"]
    tmpdir = tempfile.mkdtemp(prefix="diff_")
    pattern = os.path.join(tmpdir, "f%d.jpg")
    cmd = [
        "ffmpeg", "-rtsp_transport", "tcp", "-i", url,
        "-vf", f"fps=1/{gap_seconds},scale=640:-1",
        "-frames:v", "2", "-q:v", "5", pattern,
    ]
    try:
        subprocess.run(
            cmd, timeout=25, check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        frames = sorted(glob.glob(os.path.join(tmpdir, "f*.jpg")))
        if len(frames) < 2:
            return None, None
        from PIL import Image, ImageChops

        with open(frames[0], "rb") as fh:
            first_bytes = fh.read()
        a = Image.open(frames[0]).convert("L")
        b = Image.open(frames[1]).convert("L")
        return ImageChops.difference(a, b), first_bytes
    except (subprocess.SubprocessError, OSError):
        logger.debug("frame diff failed for cam %s", camera.id)
        return None, None
    finally:
        for f in glob.glob(os.path.join(tmpdir, "*")):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass


def _raise_event(camera, etype, severity, details, snapshot_bytes=None):
    from apps.events.models import Event
    from apps.events.utils import broadcast_event

    ev = Event.objects.create(
        organization=camera.organization,
        camera=camera,
        type=etype,
        severity=severity,
        details=details,
    )
    if snapshot_bytes:
        ev.snapshot.save(f"{etype}_{ev.id}.jpg", ContentFile(snapshot_bytes), save=True)
    broadcast_event(ev)
    return ev


def _motion_score(diff, config, sensitivity):
    from PIL import ImageStat

    region = config.get("region")
    if not region:
        score = ImageStat.Stat(diff).mean[0]
        return score > float(config.get("sensitivity", sensitivity)), score

    left, top, right, bottom = region
    width, height = diff.size
    area = diff.crop((round(left * width), round(top * height),
                      round(right * width), round(bottom * height)))
    pixels = area.width * area.height
    if not pixels:
        return False, 0
    changed = sum(area.histogram()[config.get("pixel_threshold", 25):])
    percent = 100 * changed / pixels
    return percent >= config.get("min_changed_percent", 5), percent


def _include_previous_frame(rule, diff, frame):
    """Detect displacement that occurred between scheduled samples."""
    from PIL import Image, ImageChops

    if not frame:
        return diff
    key = f"analytics:motion:frame:{rule.pk}"
    previous = cache.get(key)
    cache.set(key, frame, timeout=max(30, 3 * rule.interval_seconds))
    if not previous:
        return diff
    with Image.open(io.BytesIO(previous)) as before, Image.open(io.BytesIO(frame)) as after:
        if before.size != after.size or after.size != diff.size:
            return diff
        displacement = ImageChops.difference(before.convert("L"), after.convert("L"))
    return ImageChops.lighter(diff, displacement)


@shared_task
def motion_worker(camera_id, gap_seconds=1.2, sensitivity=3.0, rule_id=None):
    """Create alarms only for enabled motion rules matching the selected area."""
    rules = _active_rules().filter(camera_id=camera_id, kind="motion")
    if rule_id is not None:
        rules = rules.filter(pk=rule_id)
    rules = list(rules)
    if not rules:
        return False
    camera = rules[0].camera
    diff, first = _frame_diff(camera, gap_seconds)
    if diff is None:
        return False

    heatmap.accumulate(camera, diff)
    emitted = False
    for rule in rules:
        config = rule.config or {}
        region_diff = _include_previous_frame(rule, diff, first) if config.get("region") else diff
        detected, score = _motion_score(region_diff, config, sensitivity)
        if detected and cache.add(
            f"analytics:motion:alarm:{rule.id}", True, config.get("cooldown_seconds", 60),
        ):
            if _active_rules().filter(pk=rule.pk, config=config).exists():
                _raise_event(
                    camera, "motion", config.get("severity", "info"),
                    {"message": "حرکت تشخیص داده شد.", "rule_id": rule.pk,
                     "rule_name": config.get("name", ""), "score": round(score, 2),
                     "region": config.get("region")},
                )
                emitted = True
            else:
                cache.delete(f"analytics:motion:alarm:{rule.id}")
    return emitted


@shared_task
def tripwire_worker(rule_id):
    """Virtual line-crossing: motion localized in a corridor around the line."""
    rule = _active_rules().filter(pk=rule_id, kind="tripwire").first()
    if not rule:
        return False
    config = rule.config or {}
    line = config.get("line")
    if not line or len(line) != 2:
        return False
    sensitivity = float(config.get("sensitivity", 6.0))

    camera = rule.camera
    diff, first = _frame_diff(camera)
    if diff is None:
        return False
    heatmap.accumulate(camera, diff)

    score = heatmap.line_score(diff, line, width_frac=float(config.get("width", 0.05)))
    detected = score > sensitivity
    if detected:
        _raise_event(
            camera, "tripwire", "critical",
            {"message": "عبور از خط تشخیص داده شد.", "score": round(score, 2), "line": line},
            snapshot_bytes=first,
        )
    return detected


@shared_task
def fire_worker(rule_id):
    rule = _active_rules().filter(pk=rule_id, kind="fire").first()
    if not rule:
        return False
    camera = rule.camera
    image = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    if not image:
        return False
    result = detectors.detect_fire(image, rule.config)
    if result.get("detected"):
        _raise_event(
            camera, "fire", "critical",
            {"message": "آتش تشخیص داده شد!", **result},
            snapshot_bytes=image,
        )
        return True
    return False


@shared_task
def smoke_worker(rule_id):
    rule = _active_rules().filter(pk=rule_id, kind="smoke").first()
    if not rule:
        return False
    camera = rule.camera
    image = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    if not image:
        return False
    result = detectors.detect_smoke(image, rule.config)
    if result.get("detected"):
        _raise_event(
            camera, "smoke", "critical",
            {"message": "دود تشخیص داده شد!", **result},
            snapshot_bytes=image,
        )
        return True
    return False


@shared_task
def alpr_worker(rule_id):
    from apps.events.models import Event
    from apps.events.utils import broadcast_event

    from .models import PlateRead, PlateWatchlist

    rule = _active_rules().filter(pk=rule_id, kind="alpr").first()
    if not rule:
        return 0
    camera = rule.camera
    image = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    if not image:
        return 0

    plates = detectors.detect_plates(image, rule.config)
    watch = set(
        PlateWatchlist.objects.filter(organization=rule.organization, active=True)
        .values_list("plate", flat=True)
    )
    created = 0
    for p in plates:
        hit = p["plate"] in watch
        ev = Event.objects.create(
            organization=rule.organization, camera=camera, type="alpr",
            severity="critical" if hit else "info",
            details={"plate": p["plate"], "confidence": p["confidence"], "watchlist": hit},
        )
        pr = PlateRead.objects.create(
            organization=rule.organization, camera=camera, plate=p["plate"],
            confidence=p["confidence"], country=p.get("country", "ir"),
            watchlist_hit=hit, event=ev,
        )
        pr.snapshot.save(f"plate_{pr.id}.jpg", ContentFile(image), save=True)
        broadcast_event(ev)
        created += 1
    return created


@shared_task
def object_worker(rule_id):
    from apps.events.models import Event
    from apps.events.utils import broadcast_event

    from .models import ObjectDetection

    rule = _active_rules().filter(pk=rule_id, kind="object").first()
    if not rule:
        return 0
    camera = rule.camera
    image = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    if not image:
        return 0

    objs = detectors.detect_objects(image, rule.config)
    created = 0
    for o in objs:
        ev = Event.objects.create(
            organization=rule.organization, camera=camera, type="object",
            severity="warning", details={"label": o["label"], "confidence": o["confidence"]},
        )
        od = ObjectDetection.objects.create(
            organization=rule.organization, camera=camera, label=o["label"],
            confidence=o["confidence"], bbox=o.get("bbox", []), event=ev,
        )
        od.snapshot.save(f"obj_{od.id}.jpg", ContentFile(image), save=True)
        broadcast_event(ev)
        created += 1
    return created
