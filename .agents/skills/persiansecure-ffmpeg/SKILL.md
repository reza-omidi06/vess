---
name: persiansecure-ffmpeg
description: Work on FFmpeg or ffprobe for snapshots, stream checks, exports, and video performance in PersianSecure.
---

Start with `backend/apps/mediactl/ffmpeg.py` and `backend/apps/recordings/tasks.py`. Preserve argument-vector subprocess calls, timeouts, and redaction of source credentials. Check input codec and container metadata before changing remuxing or transcoding. Measure CPU and GPU paths separately when introducing acceleration and preserve the software fallback where supported.

References: [FFmpeg](https://ffmpeg.org/documentation.html), [Hardware acceleration](https://trac.ffmpeg.org/wiki/HWAccelIntro), [NVIDIA Video Codec SDK](https://developer.nvidia.com/video-codec-sdk).
