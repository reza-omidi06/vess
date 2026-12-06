import json
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras.models import Camera
from apps.events.models import Event

from .models import ExportJob, Recording, RecordingSchedule


class StorageSettingsTests(APITestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings_override = self.settings(RECORDINGS_DIR=self.root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.org = Organization.objects.create(name="First", slug="first")
        self.other_org = Organization.objects.create(name="Second", slug="second")
        self.role = Role.objects.create(
            name="Manager", organization=self.org,
            permissions=["settings.manage", "camera.view", "playback.export"],
        )
        self.user = User.objects.create(username="manager", organization=self.org, role=self.role)
        self.client.force_authenticate(self.user)
        self.camera = Camera.objects.create(name="Hall", organization=self.org)
        self.org_root = self.root / f"org_{self.org.pk}"

    def test_persists_settings_and_rejects_unsafe_paths(self):
        url = "/api/storage-settings/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["export_folder"], "exports")
        response = self.client.patch(url, {"export_folder": "team\\exports", "snapshot_folder": "images"})
        self.assertEqual(response.status_code, 200)
        for folder in ("../escape", "safe/../escape", "C:/outside", "//host/share", "images:stream", "CON.jpg"):
            with self.subTest(folder=folder):
                response = self.client.patch(url, {"export_folder": folder})
                self.assertEqual(response.status_code, 400)
        response = self.client.get(url)
        self.assertEqual(response.data["export_folder"], "team/exports")
        self.assertEqual(response.data["snapshot_folder"], "images")

    def test_storage_changes_require_permission_and_stay_in_the_organization(self):
        url = "/api/storage-settings/"
        response = self.client.patch(f"{url}?organization={self.other_org.pk}", {"export_folder": "other"})
        self.assertEqual(response.status_code, 403)
        self.role.permissions = ["camera.view"]
        self.role.save(update_fields=["permissions"])
        response = self.client.patch(url, {"export_folder": "other"})
        self.assertEqual(response.status_code, 403)

    def test_selected_folder_cannot_use_an_existing_file_as_a_directory(self):
        self.org_root.mkdir()
        (self.org_root / "blocked").write_bytes(b"not a directory")
        response = self.client.patch("/api/storage-settings/", {"export_folder": "blocked/subfolder"})
        self.assertEqual(response.status_code, 400)

    def test_folder_browser_lists_org_directories_and_accepts_a_selected_path(self):
        (self.org_root / "video").mkdir(parents=True)
        (self.org_root / "file.txt").touch()
        url = "/api/storage-settings/folders/"
        result = self.client.get(url, {"path": "@default"})
        self.assertEqual(result.data["children"], [{"name": "video", "path": "@default/video"}])
        self.assertEqual(self.client.get(url, {"organization": self.other_org.pk}).status_code, 403)
        self.assertEqual(self.client.get(url, {"path": "@default/../other"}).status_code, 400)
        selected = self.client.patch("/api/storage-settings/", {"recording_folder": str(self.org_root / "video")})
        self.assertEqual(selected.data["recording_folder"], "@default/video")

    def test_administrator_can_select_a_local_path_and_old_location_remains_available(self):
        from .storage import camera_recording_directory

        self.user.is_superuser = True
        self.user.save(update_fields=["is_superuser"])
        self.camera.nvr_channel = 6
        self.camera.save(update_fields=["nvr_channel"])
        with tempfile.TemporaryDirectory() as external:
            first = Path(external) / "camera-files"
            second = Path(external) / "archive-folder"
            url = "/api/storage-settings/"
            result = self.client.patch(url, {"recording_folder": str(first)})
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(result.data["active_recording_path"], str(first))
            first_token = result.data["recording_folder"]
            self.assertEqual(camera_recording_directory(self.camera), first / "D6")
            result = self.client.patch(url, {"recording_folder": str(second)})
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(camera_recording_directory(self.camera), second / "D6")
            result = self.client.get("/api/storage-settings/folders/", {"path": first_token})
            self.assertEqual(result.data["display_path"], str(first))

    def test_folder_browser_creates_a_child_in_the_selected_directory(self):
        (self.org_root / "video").mkdir(parents=True)
        url = "/api/storage-settings/folders/"
        response = self.client.post(url, {"path": "@default/video", "name": "بررسی"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["path"], "@default/video/بررسی")
        self.assertTrue((self.org_root / "video" / "بررسی").is_dir())
        self.assertEqual(self.client.get(url, {"path": "@default/video"}).data["children"], [
            {"name": "بررسی", "path": "@default/video/بررسی"},
        ])

    def test_folder_creation_requires_permission_and_rejects_parent_and_name_escapes(self):
        url = "/api/storage-settings/folders/"
        for path, name in (("@default", "../outside"), ("@default/..", "outside"), ("@default", "CON"),
                           ("@default", "nested/child"), ("@default", "."), ("@default", "")):
            with self.subTest(path=path, name=name):
                self.assertEqual(self.client.post(url, {"path": path, "name": name}).status_code, 400)
        self.assertEqual(self.client.post(f"{url}?organization={self.other_org.pk}", {"name": "outside"}).status_code, 403)
        self.role.permissions = ["camera.view"]
        self.role.save(update_fields=["permissions"])
        self.assertEqual(self.client.post(url, {"name": "outside"}).status_code, 403)
        self.assertFalse((self.org_root / "outside").exists())

    def test_analytics_manager_can_create_rule_folders_only_for_cameras_in_their_org(self):
        self.role.permissions = ["analytics.manage"]
        self.role.save(update_fields=["permissions"])
        other_camera = Camera.objects.create(name="Lobby", organization=self.other_org)
        url = "/api/storage-settings/folders/"
        self.assertEqual(self.client.post(f"{url}?camera={self.camera.pk}", {"name": "rule"}).status_code, 201)
        self.assertEqual(self.client.post(f"{url}?camera={other_camera.pk}", {"name": "rule"}).status_code, 404)
        self.assertTrue((self.org_root / "rule").is_dir())
        self.assertFalse((self.root / f"org_{self.other_org.pk}" / "rule").exists())

    def test_default_recording_root_can_be_assigned_to_one_organization(self):
        camera_root = self.root / "Camera"
        url = "/api/storage-settings/folders/"
        with self.settings(STORAGE_ORGANIZATION_RECORDING_ROOTS={self.org.pk: camera_root}):
            settings_result = self.client.get("/api/storage-settings/")
            self.assertEqual(settings_result.data["default_recording_folder"], "@camera")
            self.assertEqual(settings_result.data["default_recording_path"], str(camera_root))
            result = self.client.post(url, {"path": "@camera", "name": "test"})
            self.assertEqual(result.status_code, 201)
            self.assertTrue((camera_root / "test").is_dir())
            other_role = Role.objects.create(
                name="Manager", organization=self.other_org, permissions=["settings.manage"],
            )
            other_user = User.objects.create(username="other-manager", organization=self.other_org, role=other_role)
            self.client.force_authenticate(other_user)
            self.assertEqual(self.client.get(url, {"path": "@camera"}).status_code, 400)
            self.assertEqual(self.client.post(url, {"path": "@camera", "name": "other"}).status_code, 400)
            self.assertFalse((camera_root / "other").exists())

    def test_mediamtx_writes_to_camera_channel_directory_and_retains_the_playback_path(self):
        from apps.mediactl.client import sync_camera_path

        self.camera.nvr_channel = 7
        self.camera.save(update_fields=["nvr_channel"])
        self.assertEqual(self.client.patch("/api/storage-settings/", {"recording_folder": "video"}).status_code, 200)
        with patch("apps.mediactl.client.requests.patch") as update_path:
            self.assertTrue(sync_camera_path(self.camera, record=True))

        request = update_path.call_args
        self.assertTrue(request.args[0].endswith(f"/paths/patch/cam_{self.camera.pk}"))
        self.assertEqual(request.kwargs["json"]["recordPath"],
                         f"{(self.org_root / 'video' / 'D7').as_posix()}/%path_%Y-%m-%d_%H-%M-%S-%f")
        self.assertTrue((self.org_root / "video" / "D7").is_dir())

    def test_camera_directory_uses_stable_ids_for_ambiguous_or_unknown_channels(self):
        from .storage import camera_recording_folder

        self.camera.nvr_channel = 7
        self.camera.save(update_fields=["nvr_channel"])
        another = Camera.objects.create(name="Other angle", organization=self.org, nvr_channel=7)
        unknown = Camera.objects.create(name="No channel", organization=self.org)
        for camera in (self.camera, another, unknown):
            with self.subTest(camera=camera.pk):
                self.assertEqual(camera_recording_folder(camera), f"@default/cam_{camera.pk}")

    def test_channel_detection_updates_recording_folders_for_duplicate_channels(self):
        from apps.cameras.tasks import refresh_device_info

        self.camera.nvr_channel = 7
        self.camera.save(update_fields=["nvr_channel"])
        another = Camera.objects.create(name="Other angle", organization=self.org)
        RecordingSchedule.objects.bulk_create([
            RecordingSchedule(camera=self.camera, mode=RecordingSchedule.Mode.CONTINUOUS),
        ])

        def detect_channel(camera, channels):
            return {"nvr_channel": 7} if camera.pk == another.pk else {}

        with (patch("apps.cameras.device_info.recorder_channels", return_value=[]),
              patch("apps.cameras.device_info.detect", side_effect=detect_channel),
              patch("apps.mediactl.client.requests.patch") as update_path):
            refresh_device_info()

        another.refresh_from_db()
        self.assertEqual(another.nvr_channel, 7)
        request = update_path.call_args
        fallback = self.org_root / f"cam_{self.camera.pk}"
        self.assertEqual(request.kwargs["json"]["recordPath"], f"{fallback.as_posix()}/%path_%Y-%m-%d_%H-%M-%S-%f")

    def test_index_reads_camera_subfolders_in_legacy_default_and_previous_recording_bases(self):
        from .models import StorageSettings
        from .tasks import index_recordings

        camera_id = self.camera.pk
        other_camera = Camera.objects.create(name="Other office", organization=self.other_org, nvr_channel=7)
        StorageSettings.objects.create(organization=self.org, recording_folder="video", previous_recording_folders=["old"])
        legitimate = {
            self.root / f"cam_{camera_id}" / "2026-07-06_10-15-30-000000.mp4",
            self.org_root / "D7" / f"cam_{camera_id}_2026-07-06_10-15-31-000000.mp4",
            self.org_root / "video" / "D7" / f"cam_{camera_id}_2026-07-06_10-15-32-000000.mp4",
            self.org_root / "old" / "D9" / f"cam_{camera_id}_2026-07-06_10-15-33-000000.mp4",
            self.org_root / "old" / f"cam_{camera_id}" / "2026-07-06_10-15-34-000000.mp4",
        }
        unrelated = {
            self.org_root / "D7" / f"cam_{other_camera.pk}_2026-07-06_10-15-31-000000.mp4",
            self.org_root / "D7" / "event_123.mp4",
        }
        for segment in legitimate | unrelated:
            segment.parent.mkdir(parents=True, exist_ok=True)
            segment.write_bytes(b"synthetic-video")
        with patch("apps.recordings.tasks._probe_duration", return_value=3.25):
            self.assertEqual(index_recordings(), len(legitimate))
            self.assertEqual(index_recordings(), 0)
        indexed = Recording.objects.filter(camera=self.camera)
        self.assertEqual({Path(path) for path in indexed.values_list("file_path", flat=True)}, legitimate)
        self.assertFalse(Recording.objects.filter(camera=other_camera).exists())

    def test_snapshot_capture_writes_the_selected_folder_and_preview_writes_nothing(self):
        response = self.client.patch("/api/storage-settings/", {"snapshot_folder": "images"})
        self.assertEqual(response.status_code, 200)
        url = f"/api/cameras/{self.camera.pk}/snapshot/"
        with patch("apps.mediactl.ffmpeg.grab_snapshot", return_value=b"jpeg-image"):
            preview = self.client.get(url)
            self.assertEqual(preview.content, b"jpeg-image")
            self.assertEqual(list(self.org_root.rglob("*.jpg")), [])
            capture = self.client.post(url)
        self.assertEqual(capture.content, b"jpeg-image")
        captures = list((self.org_root / "images").glob("*.jpg"))
        self.assertEqual(len(captures), 1)
        self.assertEqual(captures[0].read_bytes(), b"jpeg-image")

    def test_rule_output_uses_the_rule_folder_or_the_organization_default(self):
        from .storage import persist_rule_event

        response = self.client.patch("/api/storage-settings/", {"rule_folder": "other-events"})
        self.assertEqual(response.status_code, 200)
        crossing = Event.objects.create(organization=self.org, camera=self.camera, type="tripwire")
        motion = Event.objects.create(organization=self.org, camera=self.camera, type="motion")
        persist_rule_event(crossing, "line-crossings", b"jpeg-image")
        persist_rule_event(motion, "")
        archive = self.org_root / "line-crossings" / f"event_{crossing.pk}.json"
        self.assertEqual(json.loads(archive.read_text(encoding="utf-8"))["type"], "tripwire")
        self.assertEqual(archive.with_suffix(".jpg").read_bytes(), b"jpeg-image")
        self.assertTrue((self.org_root / "other-events" / f"event_{motion.pk}.json").is_file())

    def test_export_uses_selected_folder_without_moving_source_recording(self):
        from .tasks import build_export

        response = self.client.patch("/api/storage-settings/", {"export_folder": "clips"})
        self.assertEqual(response.status_code, 200)
        source = self.root / f"cam_{self.camera.pk}" / "original.mp4"
        source.parent.mkdir()
        source.write_bytes(b"video")
        start = timezone.now()
        end = start + timedelta(seconds=1)
        Recording.objects.create(camera=self.camera, start=start, end=end, file_path=str(source))
        job = ExportJob.objects.create(camera=self.camera, start=start, end=end)

        def finish_ffmpeg(command, **kwargs):
            Path(command[-1]).write_bytes(source.read_bytes())

        with patch("apps.recordings.tasks.subprocess.run", side_effect=finish_ffmpeg):
            build_export(job.pk)
        job.refresh_from_db()
        self.assertEqual(job.status, ExportJob.Status.DONE)
        self.assertEqual(Path(job.output_file), self.org_root / "clips" / f"export_{job.pk}.mp4")
        self.assertEqual(Path(job.output_file).read_bytes(), b"video")
        self.assertEqual(source.read_bytes(), b"video")
