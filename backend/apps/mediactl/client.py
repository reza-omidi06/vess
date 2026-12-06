"""
Thin client for the MediaMTX control API (v3).

Django owns the source of truth (Camera rows). When a camera is created,
enabled, updated or deleted we push a matching "path" into MediaMTX so it
pulls the camera's RTSP feed and re-publishes it as WebRTC/HLS, optionally
recording segments to the shared volume.

Docs: MediaMTX exposes /v3/config/paths/{add,patch,delete}/<name> and
/v3/paths/get/<name> for runtime status.
"""
import logging
from urllib.parse import quote, urlsplit, urlunsplit

import requests
from django.conf import settings
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

TIMEOUT = 5


def _api(path):
    base = settings.MEDIAMTX["API_URL"].rstrip("/")
    return f"{base}{path}"


def path_name_for(camera):
    """Stable, URL-safe MediaMTX path name for a camera (e.g. 'cam_12')."""
    return f"cam_{camera.id}"


def build_source_url(camera):
    """
    Build the upstream RTSP URL MediaMTX should pull from.
    Prefers an explicit rtsp_url, else assembles from parts + credentials.
    """
    auth = ""
    if camera.username:
        auth = f"{quote(camera.username, safe='')}:{quote(camera.password, safe='')}@"
    if camera.rtsp_url:
        parsed = urlsplit(camera.rtsp_url)
        if auth and parsed.username is None and parsed.hostname == camera.host.lower().strip("[]"):
            return urlunsplit(parsed._replace(netloc=auth + parsed.netloc))
        return camera.rtsp_url
    host = f"[{camera.host}]" if ":" in camera.host and not camera.host.startswith("[") else camera.host
    return f"rtsp://{auth}{host}:{camera.port}{camera.path}"


def sync_camera_path(camera, record=False, segment_seconds=60, *, create_only=False):
    """
    Create or update the MediaMTX path for a camera. Returns True on success.
    Never raises — logs and returns False so a media-server outage doesn't
    break the API.
    """
    name = path_name_for(camera)
    payload = {
        "source": build_source_url(camera),
        # Continuous/motion recording needs the stream pulled at all times
        # (MediaMTX's recorder is not a "reader" that triggers on-demand);
        # without recording, pull on demand to save camera bandwidth.
        "sourceOnDemand": not record,
        "rtspTransport": "automatic" if camera.rtsp_transport == "auto" else camera.rtsp_transport or "tcp",
    }
    if record:
        from apps.recordings.storage import camera_recording_directory

        try:
            root = camera_recording_directory(camera).as_posix()
        except (OSError, ValidationError):
            logger.warning("Recording folder unavailable for %s", name)
            return False
        payload.update(
            {
                "record": True,
                # MediaMTX requires %path. In the filename it identifies the
                # camera even when the directory is named for its NVR channel.
                "recordPath": f"{root}/%path_%Y-%m-%d_%H-%M-%S-%f",
                "recordFormat": "fmp4",
                "recordSegmentDuration": f"{segment_seconds}s",
            }
        )
    else:
        payload["record"] = False

    if not camera.enabled:
        return False if create_only else remove_camera_path(camera)

    try:
        if create_only:
            # Health recovery must not overwrite a path created by a concurrent write.
            response = requests.post(_api(f"/v3/config/paths/add/{name}"), json=payload, timeout=TIMEOUT)
            response.raise_for_status()
            return True
        # Try patch first (path may already exist), fall back to add.
        r = requests.patch(_api(f"/v3/config/paths/patch/{name}"), json=payload, timeout=TIMEOUT)
        if r.status_code == 404:
            r = requests.post(_api(f"/v3/config/paths/add/{name}"), json=payload, timeout=TIMEOUT)
        r.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.warning("MediaMTX sync failed for %s: %s", name, exc)
        return False


def remove_camera_path(camera):
    name = path_name_for(camera)
    try:
        r = requests.delete(_api(f"/v3/config/paths/delete/{name}"), timeout=TIMEOUT)
        return r.status_code in (200, 404)
    except requests.RequestException as exc:
        logger.warning("MediaMTX delete failed for %s: %s", name, exc)
        return False


def get_path_status(camera):
    """Return runtime info, an empty dict for a missing path, or None when unavailable."""
    name = path_name_for(camera)
    try:
        r = requests.get(_api(f"/v3/paths/get/{name}"), timeout=TIMEOUT)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 404:
            return {}
    except (requests.RequestException, ValueError):
        pass
    return None


def is_camera_ready(camera):
    """True if MediaMTX reports the source as connected/ready."""
    info = get_path_status(camera)
    if not info:
        return False
    return bool(info.get("ready"))


def playback_urls(camera):
    """Public URLs the browser uses to view the live stream."""
    name = path_name_for(camera)
    return {
        "webrtc": f"{settings.MEDIAMTX['WEBRTC_URL'].rstrip('/')}/{name}/whep",
        "hls": f"{settings.MEDIAMTX['HLS_URL'].rstrip('/')}/{name}/index.m3u8",
        "rtsp": f"rtsp://{settings.MEDIAMTX['RTSP_HOST']}:{settings.MEDIAMTX['RTSP_PORT']}/{name}",
    }
