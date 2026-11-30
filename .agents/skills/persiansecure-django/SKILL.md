---
name: persiansecure-django
description: Implement or review Django models, DRF APIs, migrations, Channels, and Celery in PersianSecure.
---

Follow the existing app's URL, serializer, and view conventions. Verify permission classes and organization-scoped relations for writes. Preserve existing data with migrations. Locate asynchronous dispatch in app `tasks.py` and `signals.py`, scheduling in `backend/config/celery.py`, and WebSockets in `backend/apps/events`. Check broker and channel-layer behavior separately in Docker and local settings.

References: [Channels](https://channels.readthedocs.io/), [Celery](https://docs.celeryq.dev/), [Redis](https://redis.io/docs/latest/).
