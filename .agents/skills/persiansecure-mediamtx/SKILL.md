---
name: persiansecure-mediamtx
description: Troubleshoot or change MediaMTX camera paths, settings, and control API wiring in PersianSecure.
---

Trace path naming and synchronization through `backend/apps/mediactl/client.py` and `backend/apps/cameras/tasks.py`. Compare `media_server/mediamtx.yml`, Docker routing, and Windows startup. Check control API connectivity separately from path readiness and browser playback. Preserve path names used by existing recordings and keep camera credentials out of logs.

Reference: [MediaMTX](https://mediamtx.org/).
