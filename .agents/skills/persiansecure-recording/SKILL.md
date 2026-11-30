---
name: persiansecure-recording
description: Maintain recording schedules, segment indexing, retention, or export jobs in PersianSecure.
---

Read `backend/apps/recordings/tasks.py`, `models.py`, and `signals.py` alongside the MediaMTX record path. Preserve segment identity and timestamps when indexing repeatedly. Verify path resolution on shared storage, retention scope, and handling of partial or missing segments. Use synthetic footage for destructive retention and export verification.

References: [FFmpeg](https://ffmpeg.org/documentation.html), [Shinobi](https://gitlab.com/Shinobi-Systems/Shinobi).
