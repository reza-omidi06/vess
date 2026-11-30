---
name: persiansecure-architecture
description: Map or change service boundaries, configuration, and data flow in PersianSecure.
---

Trace REST routes from `backend/config/urls.py` through app views and `frontend/src/api`. Trace live events through Channels in `backend/apps/events` and media separately through MediaMTX. Compare `docker-compose.yml` with `Start-PersianSecure.ps1` when changing service assumptions. Document which service owns each write and which paths must be shared.
