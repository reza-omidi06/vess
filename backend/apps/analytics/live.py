"""Continuous motion and line-crossing analysis on registered camera streams."""
import io
import logging
import subprocess
import threading
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import hypot
from time import monotonic

from django.db import close_old_connections
from django.utils import timezone
from PIL import Image, ImageChops

from apps.events.models import Event
from apps.events.tasks import capture_event_clip, enqueue_event_clip
from apps.mediactl.client import playback_urls

from .rule_runtime import armed, foreground_center, should_notify, tripwire_hits
from .tasks import _active_rules, _motion_score, _raise_event, _rule_snapshot

logger = logging.getLogger(__name__)
LIVE_FPS = 10
LIVE_KINDS = ("motion", "tripwire")
PRE_EVENT_FRAMES = 2 * LIVE_FPS
MAX_PENDING_CLIPS = 8


@dataclass
class Detection:
    rule: object
    details: dict
    regions: list


class LineTrack:
    """Keep one compact moving target through consecutive frames."""

    def __init__(self):
        self.positions = deque(maxlen=6)
        self.crossed = set()
        self.missing = 0

    def update(self, center, lines, direction):
        if center is None:
            self.missing += 1
            if self.missing >= 3:
                self.positions.clear()
                self.crossed.clear()
            return
        if self.positions:
            prior = self.positions[-1]
            if hypot(center[0] - prior[0], center[1] - prior[1]) > .32:
                self.positions.clear()
                self.crossed.clear()
        self.missing = 0
        self.positions.append(center)
        for index, frame_index, actual_direction in tripwire_hits(lines, self.positions, direction):
            if frame_index == len(self.positions) - 1 and index not in self.crossed:
                self.crossed.add(index)
                yield index, actual_direction


class LiveFrameAnalysis:
    def __init__(self):
        self.frames = deque(maxlen=4)
        self.background = None
        self.tracks = {}

    def analyze(self, image, rules):
        frame = image.convert("L")
        if self.background is None or frame.size != self.background.size:
            self.background = frame
            self.frames.clear()
            self.tracks.clear()
        if not self.frames:
            self.frames.append(frame)
            return

        diff = ImageChops.difference(self.frames[0], frame)
        self.frames.append(frame)
        active_tracks = set()
        foreground = {}
        for rule in rules:
            if not armed(rule.config):
                continue
            config = rule.config
            if rule.kind == "motion":
                detected, score = _motion_score(diff, config, 3.0)
                if should_notify(rule, detected):
                    regions = config.get("regions") or ([config["region"]] if config.get("region") else [])
                    yield Detection(rule, {"score": round(score, 2), "regions": regions}, regions)
                continue

            lines = config.get("lines") or ([config["line"]] if config.get("line") else [])
            if not lines:
                continue
            active_tracks.add(rule.pk)
            track_config, track = self.tracks.get(rule.pk, (None, None))
            if config != track_config:
                track = LineTrack()
                self.tracks[rule.pk] = config, track
            threshold = config.get("pixel_threshold", 25)
            if threshold not in foreground:
                foreground[threshold] = foreground_center(self.background, frame, threshold)
            for index, direction in track.update(foreground[threshold], lines, config.get("direction", "both")):
                yield Detection(rule, {
                    "line": lines[index], "line_number": index + 1, "direction": direction,
                }, [])

        for key in self.tracks.keys() - active_tracks:
            del self.tracks[key]
        # Let long-term lighting changes update the reference when no compact target is visible.
        if not any(foreground.values()):
            self.background = Image.blend(self.background, frame, .04)


def jpeg_frames(pipe):
    """Read the size-delimited JPEG frames of FFmpeg's multipart stream."""
    while line := pipe.readline(512):
        if not line.lower().startswith(b"content-length:"):
            continue
        try:
            size = int(line.partition(b":")[2])
        except ValueError:
            return
        if not 0 < size < 2 * 1024 * 1024:
            return
        while line.strip():
            line = pipe.readline(512)
        frame = pipe.read(size)
        if len(frame) != size:
            return
        yield frame


def publish_detection(camera, jpeg, detection, observed, *, defer_clip=False):
    rule = detection.rule
    if not _active_rules().filter(pk=rule.pk, config=rule.config, kind=rule.kind).exists():
        return
    details = {
        **detection.details, "rule_id": rule.pk, "rule_name": rule.config.get("name", ""),
        "detected_at": observed.isoformat(),
    }
    default_snapshot = rule.kind == "tripwire"
    if rule.config.get("save_snapshot", default_snapshot):
        photo = _rule_snapshot(jpeg, rule.config, detection.regions) if detection.regions else jpeg
        details["snapshot_cropped"] = bool(photo and detection.regions and rule.config.get("crop_snapshot"))
    else:
        photo = None
    return _raise_event(
        camera, rule.kind, rule.config.get("severity", "warning"), details,
        snapshot_bytes=photo, rule=rule, defer_clip=defer_clip,
    )


def encode_buffered_clip(event_id, seconds, frames):
    close_old_connections()
    try:
        capture_event_clip(event_id, seconds, buffered_frames=frames, frame_rate=LIVE_FPS)
    finally:
        close_old_connections()


class CameraAnalyzer(threading.Thread):
    def __init__(self, camera, rules, encoders):
        super().__init__(name=f"analytics-camera-{camera.pk}", daemon=True)
        self.camera = camera
        self.rules = rules
        self.encoders = encoders
        self.stopping = threading.Event()
        self.process = None
        self.last_frame = 0.0

    def interrupt(self):
        self.stopping.set()
        self.close_stream()

    def close_stream(self):
        process = self.process
        if process and process.poll() is None:
            process.terminate()

    def run(self):
        try:
            while not self.stopping.is_set():
                try:
                    self.read_stream()
                except (OSError, ValueError):
                    if not self.stopping.is_set():
                        logger.warning("Live analytics stream interrupted for camera %s", self.camera.pk)
                self.stopping.wait(1)
        finally:
            close_old_connections()

    def read_stream(self):
        command = [
            "ffmpeg", "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp",
            "-i", playback_urls(self.camera)["rtsp"],
            "-an", "-vf", f"fps={LIVE_FPS},scale=480:-2",
            "-c:v", "mjpeg", "-threads", "1", "-q:v", "5", "-f", "mpjpeg", "pipe:1",
        ]
        creation = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=creation) as process:
            self.last_frame = monotonic()
            self.process = process
            analysis = LiveFrameAnalysis()
            recent = deque(maxlen=PRE_EVENT_FRAMES + 1)
            clips = []
            try:
                if self.stopping.is_set():
                    return
                for jpeg in jpeg_frames(process.stdout):
                    if self.stopping.is_set():
                        break
                    now = monotonic()
                    if now - self.last_frame > .75:
                        analysis = LiveFrameAnalysis()
                        recent.clear()
                    self.last_frame = now
                    recent.append(jpeg)
                    unfinished = []
                    for event_id, seconds, frames in clips:
                        frames.append(jpeg)
                        if len(frames) >= seconds * LIVE_FPS:
                            self.encoders.submit(encode_buffered_clip, event_id, seconds, frames)
                        else:
                            unfinished.append((event_id, seconds, frames))
                    clips = unfinished
                    with Image.open(io.BytesIO(jpeg)) as frame:
                        observed = timezone.now()
                        for detection in analysis.analyze(frame, self.rules):
                            close_old_connections()
                            try:
                                event = publish_detection(self.camera, jpeg, detection, observed,
                                                          defer_clip=len(clips) < MAX_PENDING_CLIPS)
                                if event and event.clip_status == Event.ClipStatus.PENDING and len(clips) < MAX_PENDING_CLIPS:
                                    seconds = max(5, min(30, int(detection.rule.config.get("clip_seconds", 10))))
                                    clips.append((event.pk, seconds, list(recent)))
                            except Exception:
                                logger.exception("Could not write live detection for rule %s", detection.rule.pk)
            finally:
                for event_id, seconds, frames in clips:
                    if len(frames) >= LIVE_FPS:
                        self.encoders.submit(encode_buffered_clip, event_id, seconds, frames)
                    else:
                        enqueue_event_clip(event_id, seconds)
                if process.poll() is None:
                    process.terminate()
                self.process = None


def analyze_live_streams(stop):
    workers = {}
    encoders = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analytics-clip")
    try:
        while not stop.is_set():
            close_old_connections()
            cameras = defaultdict(list)
            for rule in _active_rules().filter(kind__in=LIVE_KINDS):
                if armed(rule.config):
                    cameras[rule.camera_id].append(rule)

            for camera_id in workers.keys() - cameras.keys():
                workers.pop(camera_id).interrupt()
            for camera_id, rules in cameras.items():
                worker = workers.get(camera_id)
                if worker is None or not worker.is_alive():
                    worker = CameraAnalyzer(rules[0].camera, rules, encoders)
                    workers[camera_id] = worker
                    worker.start()
                    logger.info("Analyzing camera %s at up to %s frames/s", camera_id, LIVE_FPS)
                else:
                    worker.rules = rules
                    if worker.process and monotonic() - worker.last_frame > 12:
                        worker.close_stream()
            stop.wait(1)
    finally:
        for worker in workers.values():
            worker.interrupt()
        for worker in workers.values():
            worker.join(timeout=6)
        encoders.shutdown()
