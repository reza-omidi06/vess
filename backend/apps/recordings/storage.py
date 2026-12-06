"""Resolve organization-owned folders on the shared recording volume."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

try:
    from ntpath import isreserved as is_windows_reserved
except ImportError:
    from pathlib import PureWindowsPath

    def is_windows_reserved(value):
        return PureWindowsPath(value).is_reserved()

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from .models import StorageSettings

_INVALID_FOLDER_CHARACTER = re.compile(r'[<>:"|?*\x00-\x1f\ud800-\udfff]')
_INVALID_FOLDER = "یک پوشهٔ نسبی معتبر در فضای ذخیره‌سازی سازمان وارد کنید."
_CAMERA_VOLUME = "camera"


def organization_storage_settings(organization_id):
    return (
        StorageSettings.objects.filter(organization_id=organization_id).first()
        or StorageSettings(organization_id=organization_id)
    )


def organization_storage_volumes(organization_id, *, include_registered=True):
    roots = {"default": Path(settings.RECORDINGS_DIR).resolve()}
    for value in getattr(settings, "STORAGE_EXTRA_ROOTS", []):
        name, separator, path = value.partition("=")
        if separator and re.fullmatch(r"[a-zA-Z0-9_-]+", name) and name not in roots and Path(path).is_absolute():
            roots[name] = Path(path).resolve()
    volumes = {name: root / f"org_{organization_id}" for name, root in roots.items()}
    camera_root = getattr(settings, "STORAGE_ORGANIZATION_RECORDING_ROOTS", {}).get(organization_id)
    if camera_root is not None:
        volumes[_CAMERA_VOLUME] = Path(camera_root)
    legacy = getattr(settings, "STORAGE_LEGACY_CAMERA_ROOTS", {}).get(organization_id)
    if legacy is not None:
        volumes.setdefault(_CAMERA_VOLUME, Path(legacy))
    if include_registered:
        configuration = organization_storage_settings(organization_id)
        volumes.update({alias: Path(value) for alias, value in configuration.recording_volumes.items()})
    return volumes


def organization_storage_root(organization_id, volume="default"):
    return organization_storage_volumes(organization_id)[volume]


def default_recording_folder(organization_id):
    return (f"@{_CAMERA_VOLUME}" if organization_id in getattr(settings, "STORAGE_ORGANIZATION_RECORDING_ROOTS", {})
            else "@default")


def register_recording_volume(organization_id, value):
    """Verify and register an administrator-selected, local server directory."""
    from apps.accounts.models import Organization

    path = Path(value)
    if (not path.is_absolute() or path == Path(path.anchor) or value.startswith(("//", "\\\\"))
            or any(part in (".", "..") or "%" in part
                   or _INVALID_FOLDER_CHARACTER.search(part) or is_windows_reserved(part)
                   for part in path.parts[1:])):
        raise ValidationError(_INVALID_FOLDER)
    try:
        if path.resolve() != path:
            raise ValidationError(_INVALID_FOLDER)
        protected = [Path(settings.BASE_DIR).resolve()]
        for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)"):
            if value := os.environ.get(key):
                protected.append(Path(value).resolve())
        for base in protected:
            if path.is_relative_to(base) or base.is_relative_to(path):
                raise ValidationError("یک پوشهٔ جداگانه برای داده‌های ضبط انتخاب کنید.")
        for other in Organization.objects.exclude(pk=organization_id).values_list("pk", flat=True):
            for base in organization_storage_volumes(other).values():
                if path.is_relative_to(base) or base.is_relative_to(path):
                    raise ValidationError("این مسیر همپوشانی با فضای ذخیرهٔ سازمان دیگری دارد.")
        path.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path) as probe:
            probe.write(b"ok")
    except (OSError, RuntimeError) as exc:
        raise ValidationError("ایجاد پوشه یا نوشتن در آن روی سرور ممکن نیست.") from exc
    alias = "disk-" + sha256(os.path.normcase(str(path)).encode()).hexdigest()[:18]
    return alias, str(path)


def recording_folder_display(organization_id, folder):
    selected = validate_rule_folder(folder or default_recording_folder(organization_id),
                                    organization_id=organization_id)
    return str(_organization_folder(organization_id, selected))


def validate_rule_folder(value, *, organization_id=None):
    """Normalize a relative path or an absolute path on approved organization storage."""
    if not isinstance(value, str):
        raise ValidationError(_INVALID_FOLDER)
    folder = value.strip().replace("\\", "/")
    if not folder:
        return ""
    if Path(folder).is_absolute() and organization_id is not None:
        for volume, root in organization_storage_volumes(organization_id).items():
            try:
                relative = Path(folder).relative_to(root).as_posix()
            except ValueError:
                continue
            folder = f"@{volume}" if relative == "." else f"@{volume}/{relative}"
            break
    if len(folder) > 215 or any(
        not part or part.endswith((".", " ")) or part != part.lstrip()
        or _INVALID_FOLDER_CHARACTER.search(part) or is_windows_reserved(part)
        or len(part.encode("utf-8")) > 255
        for part in folder.split("/")
    ):
        raise ValidationError(_INVALID_FOLDER)
    if organization_id is not None:
        _organization_folder(organization_id, folder)
    return folder


def _organization_folder(organization_id, folder):
    volume = "default"
    if folder.startswith("@"):
        root_tag, _, folder = folder.partition("/")
        volume = root_tag[1:]
    try:
        root = organization_storage_root(organization_id, volume)
    except KeyError as exc:
        raise ValidationError(_INVALID_FOLDER) from exc
    destination = root / folder
    # Reject symlinks, junctions and ancestors that are existing files. Checking
    # the organization root too prevents a link from redirecting to another tenant.
    try:
        is_redirected = destination.resolve() != destination
        has_file_ancestor = any(
            path.exists() and not path.is_dir()
            for path in (destination, *destination.parents)
        )
    except (OSError, RuntimeError) as exc:
        raise ValidationError(_INVALID_FOLDER) from exc
    if is_redirected or has_file_ancestor:
        raise ValidationError(_INVALID_FOLDER)
    return destination


def _destination(organization_id, folder):
    normalized = validate_rule_folder(folder, organization_id=organization_id)
    if not normalized:
        raise ValidationError(_INVALID_FOLDER)
    destination = _organization_folder(organization_id, normalized)
    destination.mkdir(parents=True, exist_ok=True)
    return destination


def export_directory(organization_id):
    configuration = organization_storage_settings(organization_id)
    return _destination(organization_id, configuration.export_folder)


def camera_recording_folder(camera):
    """Return the organization-scoped token for a camera's current recording location."""
    from apps.cameras.models import Camera

    camera_name = f"cam_{camera.pk}"
    if camera.nvr_channel and not Camera.objects.operational().filter(
        organization_id=camera.organization_id, nvr_channel=camera.nvr_channel,
    ).exclude(pk=camera.pk).exists():
        camera_name = f"D{camera.nvr_channel}"
    organization_id = camera.organization_id
    folder = organization_storage_settings(organization_id).recording_folder
    base = _browser_folder(organization_id, folder or default_recording_folder(organization_id))
    return f"{base}/{camera_name}"


def camera_recording_directory(camera):
    return _destination(camera.organization_id, camera_recording_folder(camera))


def recording_index_roots():
    from apps.accounts.models import Organization

    yield None, str(settings.RECORDINGS_DIR)
    rows = {row.organization_id: row for row in StorageSettings.objects.all()}
    for organization_id in Organization.objects.values_list("pk", flat=True):
        row = rows.get(organization_id)
        folders = [default_recording_folder(organization_id)]
        if organization_id in getattr(settings, "STORAGE_LEGACY_CAMERA_ROOTS", {}):
            folders.append(f"@{_CAMERA_VOLUME}")
        if row:
            folders.extend([row.recording_folder, *row.previous_recording_folders])
        seen = set()
        for folder in filter(None, folders):
            try:
                normalized = validate_rule_folder(folder, organization_id=organization_id)
                directory = _organization_folder(organization_id, normalized)
            except (ValidationError, OSError):
                continue
            if directory not in seen:
                seen.add(directory)
                yield organization_id, directory.as_posix()


def _browser_folder(organization_id, path):
    folder = validate_rule_folder(path, organization_id=organization_id) or "@default"
    return folder if folder.startswith("@") else f"@default/{folder}"


def create_storage_folder(organization_id, path, name):
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name != name.strip():
        raise ValidationError(_INVALID_FOLDER)
    folder = _browser_folder(organization_id, path)
    child = validate_rule_folder(f"{folder}/{name}", organization_id=organization_id)
    _organization_folder(organization_id, child).mkdir(parents=True)
    return {"name": name, "path": child}


def list_storage_folders(organization_id, path):
    folder = _browser_folder(organization_id, path)
    directory = _organization_folder(organization_id, folder)
    children = []
    if directory.is_dir():
        with os.scandir(directory) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                try:
                    child = validate_rule_folder(f"{folder}/{entry.name}", organization_id=organization_id)
                except ValidationError:
                    continue
                children.append({"name": entry.name, "path": child})
    return {
        "path": folder, "display_path": str(directory),
        "parent": folder.rsplit("/", 1)[0] if "/" in folder else "",
        "volumes": [{"path": f"@{volume}", "name": str(root)}
                    for volume, root in organization_storage_volumes(organization_id).items()],
        "children": sorted(children, key=lambda entry: entry["name"].casefold()),
    }


def persist_camera_snapshot(camera, image):
    configuration = organization_storage_settings(camera.organization_id)
    destination = _destination(camera.organization_id, configuration.snapshot_folder)
    instant = timezone.now().strftime("%Y%m%dT%H%M%SZ")
    filename = f"camera_{camera.pk}_{instant}_{uuid4().hex}.jpg"
    _write_file(destination / filename, image)


def rule_event_folder(organization_id, folder):
    return folder or organization_storage_settings(organization_id).rule_folder or "events"


def rule_event_directory(organization_id, folder):
    return _destination(organization_id, rule_event_folder(organization_id, folder))


def rule_event_clip_path(event):
    folder = validate_rule_folder(event.clip_folder, organization_id=event.organization_id)
    path = _organization_folder(event.organization_id, folder) / f"event_{event.pk}.mp4"
    if path.resolve() != path:
        raise ValidationError(_INVALID_FOLDER)
    return path


def persist_rule_event(event, folder, snapshot_bytes=None):
    if not folder and not event.clip_status and not snapshot_bytes:
        folder = organization_storage_settings(event.organization_id).rule_folder
    if not folder and not event.clip_status and not snapshot_bytes:
        return
    destination = rule_event_directory(event.organization_id, folder)
    filename = f"event_{event.pk}"
    photo = destination / f"{filename}.jpg"
    if snapshot_bytes:
        _write_file(photo, snapshot_bytes)
    details = {
        "id": event.pk,
        "organization": event.organization_id,
        "camera": event.camera_id,
        "type": event.type,
        "severity": event.severity,
        "ts": event.ts,
        "details": event.details,
        "snapshot": photo.name if photo.is_file() else None,
        "clip": f"{filename}.mp4" if event.clip_status == "ready" else None,
        "clip_status": event.clip_status or None,
    }
    payload = json.dumps(details, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)
    _write_file(destination / f"{filename}.json", payload.encode("utf-8"))


def _write_file(path, contents):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(contents)
            temporary.close()
            os.replace(temporary_path, path)
        finally:
            temporary.close()
            temporary_path.unlink(missing_ok=True)
