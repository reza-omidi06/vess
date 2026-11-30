---
name: persiansecure-testing
description: Choose and run existing backend, frontend, and synthetic video verification for PersianSecure changes.
---

Run `python manage.py test --settings=config.settings_test` from `backend` for isolated Django tests. The test settings use in-memory SQLite and Channels with eager Celery. Use the existing account and camera tests as examples. Run the build script listed in `frontend/package.json` for TypeScript and Vite changes. Use the Compose `test-video` service for media integration checks and report which checks actually ran.
