"""Celery tasks: index recorded segments, apply retention, build exports."""
import logging
import os
import re
import subprocess
from datetime import datetime, timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

# MediaMTX writes files like: /recordings/cam_12/2026-07-06_10-15-30-000000.mp4
_TS_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})")


def _parse_start(filename):
    m = _TS_RE.search(filename)
    if not m:
        return None
    y, mo, d, h, mi, s = map(int, m.groups())
    naive = datetime(y, mo, d, h, mi, s)
    return timezone.make_aware(naive, timezone.get_current_timezone())


@shared_task
def index_recordings():
    """Scan the recordings volume and create Recording rows for new segments."""
    from apps.cameras.models import Camera
    from .models import Recording

    root = settings.RECORDINGS_DIR
    if not os.path.isdir(root):
        return 0

    created = 0
    for entry in os.scandir(root):
        if not entry.is_dir() or not entry.name.startswith("cam_"):
            continue
        try:
            cam_id = int(entry.name.split("_", 1)[1])
        except ValueError:
            continue
        camera = Camera.objects.operational().filter(id=cam_id).first()
        if not camera:
            continue
        for f in os.scandir(entry.path):
            if not f.is_file() or not f.name.endswith((".mp4", ".ts")):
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
            Recording.objects.create(
                camera=camera,
                start=start,
                end=start + timedelta(seconds=duration),
                file_path=f.path,
                size=size,
                duration=duration,
                status=Recording.Status.COMPLETE,
            )
            created += 1
    if created:
        logger.info("index_recordings: %s new segments", created)
    return created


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

    job = ExportJob.objects.filter(id=job_id).first()
    if not job:
        return
    job.status = ExportJob.Status.RUNNING
    job.save(update_fields=["status"])

    segments = Recording.objects.filter(
        camera=job.camera, start__lt=job.end, end__gt=job.start
    ).order_by("start")
    if not segments:
        job.status = ExportJob.Status.FAILED
        job.save(update_fields=["status"])
        return

    out_dir = os.path.join(settings.RECORDINGS_DIR, "exports")
    os.makedirs(out_dir, exist_ok=True)
    list_file = os.path.join(out_dir, f"job_{job.id}.txt")
    out_file = os.path.join(out_dir, f"export_{job.id}.mp4")
    with open(list_file, "w") as fh:
        for seg in segments:
            if os.path.exists(seg.file_path):
                fh.write(f"file '{seg.file_path}'\n")

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", list_file, "-c", "copy", out_file,
    ]
    try:
        subprocess.run(cmd, timeout=600, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        job.output_file = out_file
        job.status = ExportJob.Status.DONE
    except subprocess.SubprocessError as exc:
        logger.warning("export %s failed: %s", job.id, exc)
        job.status = ExportJob.Status.FAILED
    finally:
        job.save(update_fields=["output_file", "status"])
        try:
            os.remove(list_file)
        except OSError:
            pass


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
