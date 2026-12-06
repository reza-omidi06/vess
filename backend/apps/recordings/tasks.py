"""Celery tasks: index recorded segments, apply retention, build exports."""
import logging
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from celery import shared_task
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

logger = logging.getLogger(__name__)

# New segments look like D7/cam_12_2026-07-06_10-15-30-000000.mp4.
# Older segments used cam_12/2026-07-06_10-15-30-000000.mp4.
_TS_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})")
_CAMERA_DIRECTORY = re.compile(r"cam_([0-9]+)")
_CHANNEL_DIRECTORY = re.compile(r"D[1-9][0-9]*")
_CAMERA_FILENAME = re.compile(r"cam_([0-9]+)_(?=[0-9]{4}-)")


def _parse_start(filename):
    m = _TS_RE.search(filename)
    if not m:
        return None
    y, mo, d, h, mi, s = map(int, m.groups())
    try:
        naive = datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None
    return timezone.make_aware(naive, timezone.get_current_timezone())


@shared_task
def index_recordings():
    """Scan the recordings volume and create Recording rows for new segments."""
    from .storage import recording_index_roots

    return sum(_index_folder(root, organization_id) for organization_id, root in recording_index_roots())


def _index_folder(root, organization_id):
    from apps.cameras.models import Camera
    from .models import Recording

    if not os.path.isdir(root):
        return 0
    cameras = Camera.objects.operational()
    if organization_id is not None:
        cameras = cameras.filter(organization_id=organization_id)
    cameras_by_id = {camera.pk: camera for camera in cameras}

    created = 0
    for entry in os.scandir(root):
        if not entry.is_dir(follow_symlinks=False):
            continue
        directory_camera = _CAMERA_DIRECTORY.fullmatch(entry.name)
        if not directory_camera and (organization_id is None or not _CHANNEL_DIRECTORY.fullmatch(entry.name)):
            continue
        legacy_id = int(directory_camera[1]) if directory_camera else None
        for f in os.scandir(entry.path):
            if not f.is_file(follow_symlinks=False) or not f.name.endswith((".mp4", ".ts")):
                continue
            filename_camera = _CAMERA_FILENAME.match(f.name)
            camera_id = int(filename_camera[1]) if filename_camera else legacy_id
            camera = cameras_by_id.get(camera_id)
            if camera is None or (legacy_id is not None and camera_id != legacy_id):
                continue
            if Recording.objects.filter(file_path=f.path).exists():
                continue
            start = _parse_start(f.name)
            if not start:
                continue
            size = f.stat().st_size
            duration = _probe_duration(f.path)
            if not duration:
                # A partially written or unreadable file can be retried on the next scan.
                continue
            _, added = Recording.objects.get_or_create(
                file_path=f.path, defaults={
                    "camera": camera, "start": start, "end": start + timedelta(seconds=duration),
                    "size": size, "duration": duration, "status": Recording.Status.COMPLETE,
                },
            )
            created += int(added)
    if created:
        logger.info("index_recordings: %s new segments", created)
    return created


@shared_task
def apply_recording_folder(organization_id):
    from apps.cameras.models import Camera
    from apps.mediactl.client import sync_camera_path

    cameras = list(Camera.objects.operational().filter(organization_id=organization_id).select_related("schedule"))
    for camera in cameras:
        provision_camera_folder(camera)
    return sum(
        sync_camera_path(camera, record=True, segment_seconds=camera.schedule.segment_seconds)
        for camera in cameras if camera.is_recording
    )


def provision_camera_folder(camera):
    from .storage import camera_recording_directory

    try:
        camera_recording_directory(camera)
    except (OSError, ValidationError):
        logger.warning("Cannot create the storage folder for camera %s", camera.pk)


@shared_task
def apply_retention():
    """Delete Recording rows + files older than each camera's retention window."""
    from apps.cameras.models import Camera
    from .models import Recording, RecordingSchedule

    removed = 0
    for sched in RecordingSchedule.objects.filter(camera__in=Camera.objects.operational()):
        cutoff = timezone.now() - timedelta(days=sched.retention_days)
        old = Recording.objects.filter(camera=sched.camera, start__lt=cutoff)
        for rec in old:
            try:
                if os.path.exists(rec.file_path):
                    os.remove(rec.file_path)
            except OSError:
                pass
            rec.delete()
            removed += 1
    if removed:
        logger.info("apply_retention: removed %s recordings", removed)
    return removed


@shared_task
def build_export(job_id):
    """Concatenate/cut recordings covering a time range into one mp4."""
    from .models import ExportJob, Recording
    from .storage import export_directory

    job = ExportJob.objects.select_related("camera").filter(id=job_id).first()
    if not job or job.status == ExportJob.Status.DONE:
        return
    job.status = ExportJob.Status.RUNNING
    job.save(update_fields=["status"])

    segments = Recording.objects.filter(
        camera=job.camera, start__lt=job.end, end__gt=job.start
    ).order_by("start").values_list("file_path", flat=True)
    sources = [Path(path).absolute() for path in segments if os.path.isfile(path)]
    if not sources:
        job.status = ExportJob.Status.FAILED
        job.save(update_fields=["status"])
        return

    try:
        out_dir = export_directory(job.camera.organization_id)
        out_file = out_dir / f"export_{job.id}.mp4"
        with TemporaryDirectory(dir=out_dir, prefix=".export_") as temporary:
            list_file = Path(temporary) / "segments.txt"
            temporary_output = Path(temporary) / "export.mp4"
            with list_file.open("w", encoding="utf-8") as playlist:
                for source in sources:
                    escaped_source = source.as_posix().replace("'", "'\\''")
                    playlist.write(f"file '{escaped_source}'\n")
            cmd = [
                "ffmpeg", "-nostdin", "-y", "-f", "concat", "-safe", "0",
                "-i", str(list_file), "-c", "copy", str(temporary_output),
            ]
            subprocess.run(cmd, timeout=600, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            temporary_output.replace(out_file)
        job.output_file = str(out_file)
        job.status = ExportJob.Status.DONE
    except (OSError, ValidationError, subprocess.SubprocessError) as exc:
        logger.warning("export %s failed: %s", job.id, exc)
        job.status = ExportJob.Status.FAILED
    finally:
        job.save(update_fields=["output_file", "status"])


def _probe_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=20,
        )
        return float(out.stdout.strip() or 0)
    except FileNotFoundError:
        # Windows startup may have only ffmpeg available. Stream-copy to null
        # and read the output timestamp without re-encoding the video.
        try:
            out = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:v:0",
                 "-c", "copy", "-f", "null", "-", "-progress", "pipe:1", "-nostats"],
                capture_output=True, text=True, timeout=20,
            )
            timestamps = re.findall(r"^out_time_us=(\d+)$", out.stdout, re.MULTILINE)
            return int(timestamps[-1]) / 1_000_000 if out.returncode == 0 and timestamps else 0.0
        except (OSError, subprocess.SubprocessError):
            return 0.0
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0
