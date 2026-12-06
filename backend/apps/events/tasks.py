"""Automation executor: runs event-to-action rules for a newly created Event."""
import logging
import subprocess
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import requests
from celery import shared_task
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils import timezone

logger = logging.getLogger(__name__)

TIMEOUT = 5


def enqueue_event_clip(event_id, seconds):
    try:
        capture_event_clip.delay(event_id, seconds)
    except Exception:
        from .models import Event
        from .utils import broadcast_events_changed

        event = Event.objects.filter(pk=event_id, clip_status=Event.ClipStatus.PENDING).first()
        if event:
            event.clip_status = Event.ClipStatus.FAILED
            event.save(update_fields=["clip_status"])
            broadcast_events_changed(event.organization_id)
        logger.warning("Couldn't queue event clip %s", event_id, exc_info=True)


@shared_task
def capture_event_clip(event_id, seconds, *, buffered_frames=None, frame_rate=10):
    """Write MP4 evidence from buffered analysis frames or from the live stream."""
    from apps.mediactl.client import playback_urls
    from apps.recordings.storage import persist_rule_event, rule_event_clip_path, rule_event_directory

    from .models import Event
    from .utils import broadcast_events_changed

    event = Event.objects.filter(pk=event_id, clip_status=Event.ClipStatus.PENDING).select_related("camera").first()
    if not event:
        return False
    if not cache.add(f"event:clip:{event_id}", True, timeout=60):
        return False
    duration = max(5, min(30, int(seconds)))
    try:
        if event.camera is None:
            raise ValueError("Event has no camera")
        target = rule_event_clip_path(event)
        if not target.is_file():
            destination = rule_event_directory(event.organization_id, event.clip_folder)
            with TemporaryDirectory(dir=destination, prefix=".clip_") as staging:
                temporary_file = Path(staging) / "event.mp4"
                if buffered_frames is None:
                    source = ["-rtsp_transport", "tcp", "-i", playback_urls(event.camera)["rtsp"]]
                    source_options = {"stdin": subprocess.DEVNULL}
                else:
                    source = ["-r", str(frame_rate), "-f", "image2pipe", "-c:v", "mjpeg", "-i", "pipe:0"]
                    source_options = {"input": b"".join(buffered_frames)}
                subprocess.run(
                    ["ffmpeg", "-nostdin", "-y", "-v", "error", *source, "-t", str(duration), "-map", "0:v:0", "-an",
                     "-vf", r"scale=min(960\,iw):-2", "-c:v", "libx264", "-threads", "2",
                     "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temporary_file)],
                    timeout=duration + 16, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    **source_options,
                )
                if not temporary_file.stat().st_size:
                    raise OSError("FFmpeg produced an empty clip")
                temporary_file.replace(target)
        event.clip_status = Event.ClipStatus.READY
    except (OSError, ValueError, ValidationError, subprocess.SubprocessError):
        logger.warning("Video capture failed for event %s", event_id)
        event.clip_status = Event.ClipStatus.FAILED
    event.save(update_fields=["clip_status"])
    additional = event.details.get("evidence_copy_folder")
    for folder in dict.fromkeys([event.clip_folder, additional]):
        if not folder:
            continue
        try:
            if folder != event.clip_folder and event.clip_status == Event.ClipStatus.READY:
                directory = rule_event_directory(event.organization_id, folder)
                alternate = directory / target.name
                if alternate != target:
                    with TemporaryDirectory(dir=directory, prefix=".clip_") as staging:
                        copy = Path(staging) / target.name
                        copyfile(target, copy)
                        copy.replace(alternate)
            persist_rule_event(event, folder)
        except (OSError, ValidationError):
            logger.warning("Couldn't finish storing clip evidence for event %s", event_id)
    broadcast_events_changed(event.organization_id)
    return event.clip_status == Event.ClipStatus.READY


@shared_task
def run_automation(event_id):
    """Match all enabled rules of the event's org and execute their actions."""
    from .models import AutomationRule, Event

    event = Event.objects.operational().filter(id=event_id).select_related("camera").first()
    if not event:
        return 0

    ran = int(_send_configured_rule_sms(event))
    rules = AutomationRule.objects.filter(
        organization=event.organization, enabled=True
    ).select_related("camera")
    for rule in rules:
        if not rule.matches(event):
            continue
        try:
            _execute(rule, event)
            rule.last_run = timezone.now()
            rule.run_count += 1
            rule.save(update_fields=["last_run", "run_count"])
            ran += 1
        except Exception as exc:  # never let one rule break the rest
            logger.warning("automation rule %s failed: %s", rule.id, exc)
    return ran


def _send_configured_rule_sms(event):
    from . import notify

    if not event.sms_rule_id or not notify.sms_available():
        return False
    rule = event.sms_rule
    if (
        not rule or not rule.enabled or rule.organization_id != event.organization_id
        or rule.camera_id != event.camera_id or rule.kind != event.type
    ):
        return False
    options = rule.config.get("actions", {})
    phone = options.get("phone")
    if not options.get("sms") or not phone:
        return False

    key = f"automation:event-sms:{event.pk}"
    if not cache.add(key, "sending", timeout=30):
        return False
    sent = notify.send_sms(phone, options.get("message") or _alarm_message(event))
    if sent:
        cache.set(key, "sent", timeout=86400)
    else:
        cache.delete(key)
        logger.warning("Configured SMS could not be sent for event %s", event.pk)
    return sent


def _execute(rule, event):
    from .utils import event_payload

    params = rule.params or {}
    if rule.action == "webhook":
        url = params.get("url")
        if url:
            requests.post(
                url,
                json={"rule": rule.name, "event": event_payload(event)},
                timeout=TIMEOUT,
            )
    elif rule.action in ("unlock_door", "lock_door"):
        from apps.access import controller
        from apps.access.models import AccessEvent, Door

        door = Door.objects.filter(
            id=params.get("door"), organization=rule.organization
        ).first()
        if door:
            if rule.action == "unlock_door":
                controller.unlock(door)
            else:
                controller.lock(door)
            AccessEvent.objects.create(
                organization=rule.organization,
                door=door,
                decision="granted",
                reason=f"خودکارسازی: {rule.name}",
            )
    elif rule.action == "set_threat":
        from apps.accounts.models import THREAT_LEVELS

        level = params.get("level")
        if level in dict(THREAT_LEVELS):
            org = rule.organization
            org.threat_level = level
            org.save(update_fields=["threat_level"])
    elif rule.action in ("send_sms", "voice_call"):
        from . import notify

        phone = params.get("phone")
        if phone:
            message = params.get("message") or _alarm_message(event)
            if rule.action == "send_sms":
                notify.send_sms(phone, message)
            else:
                notify.voice_call(phone, message)


def _alarm_message(event):
    """Default Persian alarm text: what, where, when."""
    type_label = event.get_type_display()
    cam = event.camera.name if event.camera else "—"
    ts = timezone.localtime(event.ts).strftime("%H:%M:%S") if event.ts else ""
    return f"هشدار پرشین‌سکیور: {type_label} | دوربین: {cam} | ساعت {ts}"
