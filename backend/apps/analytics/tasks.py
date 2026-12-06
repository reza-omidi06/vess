"""
Celery workers for analytics rules. Motion uses frame differences in selected
areas, tripwire detects a dominant moving target crossing a finite segment,
and video loss uses the camera health state. Legacy detector jobs handle fire,
smoke, plate recognition, and object recognition.
"""
import glob
import io
import logging
import os
import subprocess
import tempfile
from hashlib import sha256
from math import isfinite

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg

from . import detectors, heatmap
from .rule_images import changed_object_percent, crop_evidence, selection_mask
from .rule_runtime import armed, foreground_center, reset_incident, should_notify, tripwire_hits

logger = logging.getLogger(__name__)


@shared_task
def run_enabled_rules():
    """Dispatch each enabled analytics rule to its worker."""
    dispatched = 0
    rules = _active_rules()
    if settings.LIVE_ANALYTICS_ENABLED:
        rules = rules.exclude(kind__in=("motion", "tripwire"))
    for rule in rules:
        if not armed(rule.config):
            reset_incident(rule.pk)
            continue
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
        "alpr": alpr_worker, "object": object_worker, "offline": offline_worker,
        "object_change": object_change_worker,
    }.get(rule.kind)
    if rule.kind == "motion":
        motion_worker.delay(rule.camera_id, rule_id=rule.pk)
    elif worker:
        worker.delay(rule.pk)
    else:
        return False
    return True


def _capture_frames(camera, count, gap_seconds):
    url = media_client.playback_urls(camera)["rtsp"]
    tmpdir = tempfile.mkdtemp(prefix="diff_")
    pattern = os.path.join(tmpdir, "f%03d.jpg")
    cmd = [
        "ffmpeg", "-rtsp_transport", "tcp", "-i", url,
        "-vf", f"fps=1/{gap_seconds},scale=640:-1",
        "-frames:v", str(count), "-q:v", "5", pattern,
    ]
    try:
        subprocess.run(
            cmd, timeout=25, check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        frames = sorted(glob.glob(os.path.join(tmpdir, "f*.jpg")))
        from pathlib import Path

        return [Path(path).read_bytes() for path in frames]
    except (subprocess.SubprocessError, OSError):
        logger.debug("frame diff failed for cam %s", camera.id)
        return []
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


def _frame_diff(camera, gap_seconds=1.2):
    from PIL import Image, ImageChops

    frames = _capture_frames(camera, 2, gap_seconds)
    if len(frames) < 2:
        return None, None
    with Image.open(io.BytesIO(frames[0])) as first, Image.open(io.BytesIO(frames[1])) as second:
        return ImageChops.difference(first.convert("L"), second.convert("L")), frames[1]


def _raise_event(camera, etype, severity, details, snapshot_bytes=None, rule=None, *, defer_clip=False):
    from apps.events.models import Event
    from apps.events.utils import broadcast_event
    from apps.recordings.storage import camera_recording_folder, organization_storage_settings, persist_rule_event

    config = rule.config if rule else {}
    actions = config.get("actions", {})
    in_app = actions.get("in_app", True)
    capture_clip = bool(config.get("save_clip")) and etype != "offline"
    folder = ""
    additional = ""
    if rule:
        try:
            folder = camera_recording_folder(camera)
            additional = config.get("output_folder") or organization_storage_settings(camera.organization_id).rule_folder
        except ValidationError:
            logger.warning("Camera folder unavailable for event from rule %s", rule.pk)
        if additional and additional != folder:
            details = {**details, "evidence_copy_folder": additional}
    ev = Event.objects.create(
        organization=camera.organization,
        camera=camera,
        type=etype,
        severity=severity,
        details=details,
        acknowledged=not in_app,
        ack_at=None if in_app else timezone.now(),
        sms_rule=rule if actions.get("sms") else None,
        clip_status=(Event.ClipStatus.PENDING if folder else Event.ClipStatus.FAILED) if capture_clip else "",
        clip_folder=folder if capture_clip else "",
    )
    if snapshot_bytes:
        try:
            ev.snapshot.save(f"{etype}_{ev.id}.jpg", ContentFile(snapshot_bytes), save=True)
        except OSError:
            logger.warning("Failed to save snapshot for event %s", ev.pk, exc_info=True)
    if rule and (snapshot_bytes or capture_clip or additional):
        for destination in dict.fromkeys([folder, additional]):
            if destination:
                try:
                    persist_rule_event(ev, destination, snapshot_bytes)
                except (OSError, ValidationError):
                    logger.warning("Failed to store rule output for event %s", ev.pk, exc_info=True)
    broadcast_event(ev)
    if ev.clip_status == Event.ClipStatus.PENDING and not defer_clip:
        from apps.events.tasks import enqueue_event_clip

        transaction.on_commit(lambda: enqueue_event_clip(ev.pk, config.get("clip_seconds", 10)))
    return ev


def _motion_score(diff, config, sensitivity):
    from PIL import ImageStat

    regions = config.get("regions") or ([config["region"]] if config.get("region") else [])
    if not regions:
        score = ImageStat.Stat(diff).mean[0]
        return score > float(config.get("sensitivity", sensitivity)), score

    mask = selection_mask(diff.size, regions, config.get("exclusions", []))
    pixels = mask.histogram()[255]
    if not pixels:
        return False, 0
    changed = sum(diff.histogram(mask=mask)[config.get("pixel_threshold", 25):])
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
    rules = [rule for rule in rules if armed(rule.config)]
    if not rules:
        return False
    camera = rules[0].camera
    diff, frame = _frame_diff(camera, gap_seconds)
    if diff is None:
        return False

    heatmap.accumulate(camera, diff)
    emitted = False
    for rule in rules:
        config = rule.config or {}
        region_diff = _include_previous_frame(rule, diff, frame) if config.get("regions") or config.get("region") else diff
        detected, score = _motion_score(region_diff, config, sensitivity)
        if should_notify(rule, detected) and _active_rules().filter(pk=rule.pk, config=config).exists():
            regions = config.get("regions") or ([config["region"]] if config.get("region") else [])
            snapshot = _rule_snapshot(frame, config, regions)
            _raise_event(
                camera, "motion", config.get("severity", "info"),
                {"message": "حرکت تشخیص داده شد.", "rule_id": rule.pk,
                 "rule_name": config.get("name", ""), "score": round(score, 2),
                 "regions": regions, "snapshot_cropped": bool(snapshot and config.get("crop_snapshot") and regions)},
                snapshot_bytes=snapshot, rule=rule,
            )
            emitted = True
    return emitted


def _rule_snapshot(frame, config, regions):
    if not frame or not config.get("save_snapshot"):
        return None
    if regions and config.get("crop_snapshot"):
        try:
            return crop_evidence(frame, regions, config.get("exclusions", []))
        except (OSError, ValueError):
            logger.warning("Could not crop analytics snapshot", exc_info=True)
            return None
    return frame


@shared_task
def object_change_worker(rule_id):
    """Monitor a user-selected stationary object against its stored reference."""
    rule = _active_rules().filter(pk=rule_id, kind="object_change").first()
    if not rule or not armed(rule.config):
        return False
    config = rule.config
    region = config.get("region")
    if not region or not rule.object_reference:
        return False
    camera = rule.camera
    frame = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    try:
        percent = changed_object_percent(rule.object_reference, frame, region, config.get("pixel_threshold", 25)) if frame else None
    except (OSError, ValueError):
        percent = None
    detected = percent is not None and percent >= config.get("min_changed_percent", 25)
    if not should_notify(rule, detected):
        return False
    if not _active_rules().filter(pk=rule.pk, config=config, object_reference=rule.object_reference).exists():
        return False
    snapshot = _rule_snapshot(frame, config, [region])
    _raise_event(
        camera, "object_change", config.get("severity", "warning"),
        {"message": "شیء در محدودهٔ انتخاب‌شده جابه‌جا شده یا در جای قبلی دیده نمی‌شود.",
         "rule_id": rule.pk, "rule_name": config.get("name", ""), "region": region,
         "score": round(percent, 2), "snapshot_cropped": bool(snapshot and config.get("crop_snapshot"))},
        snapshot_bytes=snapshot, rule=rule,
    )
    return True


@shared_task
def tripwire_worker(rule_id):
    """Check a burst against a persistent scene reference and all configured lines."""
    from PIL import Image

    rule = _active_rules().filter(pk=rule_id, kind="tripwire").first()
    if not rule or not armed(rule.config):
        return False
    config = rule.config or {}
    lines = config.get("lines") or ([config["line"]] if config.get("line") else [])
    if not lines:
        return False
    camera = rule.camera
    frames = _capture_frames(camera, 12, 0.3)
    if len(frames) < 2:
        return False
    threshold = config.get("pixel_threshold", 25)
    key = f"analytics:tripwire:background:{rule.pk}"
    baseline = cache.get(key)
    positions = []
    try:
        with Image.open(io.BytesIO(baseline or frames[0])) as background:
            for data in frames:
                with Image.open(io.BytesIO(data)) as frame:
                    positions.append(foreground_center(background, frame, threshold))
    except (OSError, ValueError):
        cache.delete(key)
        return False
    if not baseline or not any(positions):
        cache.set(key, frames[0], timeout=900)
    hits = list(tripwire_hits(lines, positions, config.get("direction", "both")))
    if not hits or not _active_rules().filter(pk=rule.pk, config=config).exists():
        return False
    emitted = False
    for index, frame_index, direction in hits:
        if not cache.add(f"analytics:tripwire:cooldown:{rule.pk}:{index}", True, config.get("cooldown_seconds", 60)):
            continue
        _raise_event(
            camera, "tripwire", config.get("severity", "critical"),
            {"message": f"عبور از خط {index + 1} تشخیص داده شد.", "line": lines[index],
             "line_number": index + 1, "direction": direction,
             "rule_id": rule.pk, "rule_name": config.get("name", "")},
            snapshot_bytes=frames[frame_index] if config.get("save_snapshot", True) else None, rule=rule,
        )
        emitted = True
    return emitted


@shared_task
def offline_worker(rule_id):
    rule = _active_rules().filter(pk=rule_id, kind="offline").first()
    if not rule or not should_notify(rule, rule.camera.status == "offline"):
        return False
    _raise_event(
        rule.camera, "offline", rule.config.get("severity", "warning"),
        {"message": "تصویر دوربین در دسترس نیست.", "rule_id": rule.pk,
         "rule_name": rule.config.get("name", "")}, rule=rule,
    )
    return True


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
    if rule.config.get("template") == "alpr" and not armed(rule.config):
        return 0
    image = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
    if not image:
        return 0
    if rule.config.get("template") == "alpr":
        return _run_configured_alpr(rule, image)

    plates = detectors.detect_plates(image, rule.config)
    watch = set(
        PlateWatchlist.objects.operational().filter(organization=rule.organization, active=True)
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


def _run_configured_alpr(rule, image):
    from .models import PlateRead, PlateWatchlist
    from .plates import normalize_iranian_plate, recognize_iranian

    config = rule.config
    plates = recognize_iranian(image, config)
    if not plates or not _active_rules().filter(pk=rule.pk, config=config).exists():
        return 0
    watch = {
        normalize_iranian_plate(text)
        for text in PlateWatchlist.objects.operational().filter(organization_id=rule.organization_id, active=True)
        .values_list("plate", flat=True)
    }
    threshold = config.get("min_confidence", 75)
    region = config.get("region")
    snapshot = _rule_snapshot(image, config, [region] if region else [])
    created = 0
    for detection in plates:
        plate = normalize_iranian_plate(detection.get("plate", ""))
        confidence = detection.get("confidence", 0)
        if not plate or not isfinite(confidence) or not threshold <= confidence <= 100:
            continue
        plate_key = sha256(plate.encode()).hexdigest()
        if not cache.add(f"analytics:alpr:{rule.pk}:{plate_key}", True, config.get("cooldown_seconds", 60)):
            continue

        hit = plate in watch
        event = None
        if hit or not config.get("watchlist_only"):
            event = _raise_event(
                rule.camera, "alpr", config.get("severity", "warning"),
                {"plate": plate, "confidence": confidence, "watchlist": hit, "rule_id": rule.pk,
                 "rule_name": config.get("name", ""), "snapshot_cropped": bool(snapshot and region and config.get("crop_snapshot"))},
                snapshot_bytes=snapshot, rule=rule,
            )
        read = PlateRead.objects.create(
            organization_id=rule.organization_id, camera_id=rule.camera_id, plate=plate,
            confidence=confidence, country="ir", watchlist_hit=hit, event=event,
            snapshot=event.snapshot.name if event and event.snapshot else None,
        )
        if snapshot and not read.snapshot:
            try:
                read.snapshot.save(f"plate_{read.id}.jpg", ContentFile(snapshot), save=True)
            except OSError:
                logger.warning("Failed to save snapshot for plate read %s", read.pk, exc_info=True)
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
