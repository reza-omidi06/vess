"""Celery tasks: periodic camera health checks."""
import logging
from concurrent.futures import ThreadPoolExecutor

from celery import shared_task
from django.utils import timezone

from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg

logger = logging.getLogger(__name__)


@shared_task
def health_check_all():
    """
    Poll MediaMTX for each enabled camera's path readiness and update status.
    Updates status; operator-defined rules decide which outages raise alerts.
    """
    from django.core.cache import cache

    from .models import Camera, CameraStatus

    # Heartbeat for the health monitor: proves worker+beat are alive.
    cache.set("celery_heartbeat", timezone.now(), timeout=600)

    cameras = list(Camera.objects.operational().filter(enabled=True).select_related(
        "schedule",
    ).prefetch_related("stream_profiles"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_probe_stream, cameras))

    now = timezone.now()
    for camera, ready in zip(cameras, results):
        prev = camera.status
        stale = camera.last_seen is None or (now - camera.last_seen).total_seconds() >= 75
        if ready:
            Camera.objects.filter(pk=camera.pk, enabled=True).update(
                status=CameraStatus.ONLINE, last_seen=now,
            )
        elif ready is None and prev == CameraStatus.ONLINE and stale:
            Camera.objects.filter(
                pk=camera.pk, enabled=True, status=prev, last_seen=camera.last_seen,
            ).update(status=CameraStatus.UNKNOWN)
        elif ready is False and (prev != CameraStatus.ONLINE or stale):
            Camera.objects.filter(
                pk=camera.pk, enabled=True, status=prev, last_seen=camera.last_seen,
            ).update(
                status=CameraStatus.OFFLINE,
            )

    # Mark disabled cameras.
    Camera.objects.filter(enabled=False).exclude(
        status=CameraStatus.DISABLED
    ).update(status=CameraStatus.DISABLED)
    logger.info("health_check_all: %s cameras", len(cameras))
    return len(cameras)


def _probe_stream(camera):
    info = media_client.get_path_status(camera)
    if info is None:
        return None
    if not info:
        schedule = getattr(camera, "schedule", None)
        if not media_client.sync_camera_path(
            camera, record=camera.is_recording, segment_seconds=schedule.segment_seconds if schedule else 60,
            create_only=True,
        ):
            return None
    if info.get("ready"):
        return True
    # Idle on-demand paths have ready=False until the first reader opens them.
    return ffmpeg.probe_connectivity(media_client.playback_urls(camera)["rtsp"], timeout=8)


@shared_task
def refresh_device_info():
    from apps.recordings.tasks import apply_recording_folder

    from . import device_info
    from .models import Camera

    cameras = list(Camera.objects.operational().filter(enabled=True).select_related("organization"))
    channels = device_info.recorder_channels()
    changed_organizations = set()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for camera, fields in zip(cameras, pool.map(lambda cam: device_info.detect(cam, channels), cameras)):
            updated = Camera.objects.filter(pk=camera.pk, updated_at=camera.updated_at).update(**fields)
            if updated and fields.get("nvr_channel", camera.nvr_channel) != camera.nvr_channel:
                changed_organizations.add(camera.organization_id)
    for organization_id in changed_organizations:
        apply_recording_folder(organization_id)
    return len(cameras)


@shared_task
def resync_all_paths():
    """Push every enabled camera's path into MediaMTX (e.g. after a restart)."""
    from django.conf import settings
    from apps.recordings.tasks import provision_camera_folder
    from .models import Camera

    count = 0
    if not settings.VMS_DEMO_MODE:
        for demo in Camera.objects.demo():
            media_client.remove_camera_path(demo)
    for camera in Camera.objects.operational().select_related("schedule"):
        provision_camera_folder(camera)
        if not camera.enabled:
            continue
        schedule = getattr(camera, "schedule", None)
        media_client.sync_camera_path(
            camera, record=camera.is_recording,
            segment_seconds=schedule.segment_seconds if schedule else 60,
        )
        count += 1
    return count
