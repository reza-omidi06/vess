---
name: persiansecure-deployment
description: Maintain Docker Compose, Nginx proxy, or direct Windows startup for PersianSecure.
---

Compare `docker-compose.yml`, `frontend/nginx.conf`, `backend/entrypoint.sh`, and `Start-PersianSecure.ps1`. Validate Compose syntax, dependency readiness, migrations, static files, `/api` and `/ws` routing, and the shared recording volume. Use `.env.example` to document setting names and preserve local credentials and data during upgrades.

References: [Docker Compose](https://docs.docker.com/compose/), [Nginx](https://nginx.org/en/docs/).
