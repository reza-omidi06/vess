"""ffmpeg helpers: snapshots and lightweight motion sampling."""
import logging
import os
import subprocess
import tempfile

logger = logging.getLogger(__name__)


def grab_snapshot(rtsp_url, timeout=15):
    """
    Capture a single JPEG frame from an RTSP URL. Returns bytes or None.
    Used for camera thumbnails and event frames.
    """
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    tmp.close()
    cmd = [
        "ffmpeg",
        "-y",
        "-rtsp_transport",
        "tcp",
        "-i",
        rtsp_url,
        "-frames:v",
        "1",
        "-q:v",
        "3",
        tmp.name,
    ]
    try:
        subprocess.run(
            cmd,
            timeout=timeout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        with open(tmp.name, "rb") as fh:
            return fh.read()
    except (subprocess.SubprocessError, OSError):
        logger.debug("snapshot failed")
        return None
    finally:
        os.unlink(tmp.name)


def probe_connectivity(rtsp_url, timeout=10, *, transport="tcp"):
    """Return True if ffprobe can read a stream header from the URL."""
    protocol = {"auto": "tcp+udp", "multicast": "udp_multicast"}.get(transport, transport)
    cmd = [
        "ffprobe",
        "-rtsp_transport",
        protocol,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name,width,height",
        "-of",
        "json",
        rtsp_url,
    ]
    try:
        out = subprocess.run(
            cmd, timeout=timeout, capture_output=True, text=True
        )
        return out.returncode == 0 and "codec_name" in out.stdout
    except FileNotFoundError:
        # Direct Windows startup can ship FFmpeg without ffprobe.
        try:
            out = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-rtsp_transport", protocol, "-i", rtsp_url,
                 "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "null", "-"],
                timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return out.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    except (OSError, subprocess.SubprocessError):
        return False
