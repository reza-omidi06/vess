#!/usr/bin/env bash
set -e

echo "==> PersianSecure backend starting (RUN_MODE=${RUN_MODE:-web})"

# Wait for the database
python - <<'PY'
import os, time, socket
host = os.environ.get("POSTGRES_HOST", "postgres")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
for _ in range(60):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("Database is up.")
            break
    except OSError:
        print("Waiting for database...")
        time.sleep(2)
else:
    raise SystemExit("Database not reachable")
PY

python manage.py makemigrations accounts cameras recordings events analytics access maps federation evidence --noinput || true
python manage.py migrate --noinput
python manage.py collectstatic --noinput || true

# Seed demo data (idempotent): superuser, roles, demo org + camera
python manage.py seed_demo || true

if [ "${RUN_MODE}" = "web" ]; then
    # ASGI server (HTTP + WebSocket via Channels)
    exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers 2
else
    exec "$@"
fi
