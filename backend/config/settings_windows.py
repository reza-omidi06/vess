from .settings import *

# Keep resolving evidence generated before the configurable recording path.
_previous_recording_root = BASE_DIR.parent / "Camera"
STORAGE_LEGACY_CAMERA_ROOTS = {1: _previous_recording_root} if _previous_recording_root.is_dir() else {}

DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": BASE_DIR / "db.sqlite3",
    "OPTIONS": {"timeout": 30},
}}
