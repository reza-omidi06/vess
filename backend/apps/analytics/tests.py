import io
import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import TestCase
from PIL import Image, ImageDraw
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras.models import Camera, CameraStatus
from apps.events.models import Event

from .models import AnalyticsRule
from .rule_runtime import armed, crossing_direction
from .tasks import _motion_score, motion_worker, offline_worker


class MotionRuleTests(TestCase):
    def test_schedule_can_continue_after_midnight(self):
        thursday = 3
        timezone = ZoneInfo("Asia/Tehran")
        settings = {"schedule": [{"day": thursday, "start": "22:00", "end": "04:00"}]}
        self.assertTrue(armed(settings, datetime(2026, 12, 4, 2, tzinfo=timezone)))
        self.assertFalse(armed(settings, datetime(2026, 12, 4, 4, tzinfo=timezone)))

    def test_crossing_requires_changing_sides_within_the_drawn_segment(self):
        line = [[0.2, 0.5], [0.8, 0.5]]
        self.assertEqual(crossing_direction(line, [0.5, 0.4], [0.5, 0.6]), "a-to-b")
        self.assertEqual(crossing_direction(line, [0.5, 0.6], [0.5, 0.4]), "b-to-a")
        self.assertIsNone(crossing_direction(line, [0.9, 0.4], [0.9, 0.6]))
        self.assertIsNone(crossing_direction(line, [0.5, 0.4], [0.7, 0.42]))

    def test_motion_ignores_exclusion_inside_a_selected_region(self):
        diff = Image.new("L", (100, 100))
        ImageDraw.Draw(diff).rectangle((31, 31, 48, 48), fill=255)
        detected, score = _motion_score(diff, {
            "regions": [[0.1, 0.1, 0.6, 0.6], [0.7, 0.7, 0.9, 0.9]],
            "exclusions": [[0.3, 0.3, 0.5, 0.5]],
        }, sensitivity=3)
        self.assertFalse(detected)
        self.assertEqual(score, 0)

    def test_motion_outside_the_selected_area_cannot_trigger_an_alarm(self):
        cache.clear()
        organization = Organization.objects.create(name="Test", slug="test")
        camera = Camera.objects.create(organization=organization, name="Camera")
        rule = AnalyticsRule.objects.create(
            organization=organization, camera=camera, kind="motion",
            config={"region": [0.1, 0.1, 0.4, 0.4], "min_changed_percent": 5},
        )
        outside = Image.new("L", (100, 100))
        ImageDraw.Draw(outside).rectangle((60, 60, 90, 90), fill=255)
        inside = Image.new("L", (100, 100))
        ImageDraw.Draw(inside).rectangle((15, 15, 35, 35), fill=255)
        with patch("apps.analytics.tasks._frame_diff", return_value=(outside, None)):
            self.assertFalse(motion_worker(camera.pk))
        with patch("apps.analytics.tasks._frame_diff", return_value=(inside, None)):
            self.assertTrue(motion_worker(camera.pk))
            self.assertFalse(motion_worker(camera.pk))
        self.assertEqual(Event.objects.get().details["rule_id"], rule.pk)

    def test_motion_worker_writes_evidence_to_the_rule_folder(self):
        cache.clear()
        organization = Organization.objects.create(name="Test", slug="test")
        camera = Camera.objects.create(organization=organization, name="Camera")
        rule = AnalyticsRule.objects.create(
            organization=organization, camera=camera, kind="motion",
            config={"regions": [[0.1, 0.1, 0.4, 0.4]], "output_folder": "folder1", "save_snapshot": True},
        )
        diff = Image.new("L", (100, 100), color=255)
        snapshot = io.BytesIO()
        diff.save(snapshot, format="JPEG")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.settings(RECORDINGS_DIR=root / "recordings", MEDIA_ROOT=root / "media"):
                with patch("apps.analytics.tasks._frame_diff", return_value=(diff, snapshot.getvalue())):
                    self.assertTrue(motion_worker(camera.pk))
                event = Event.objects.get()
                folder = root / "recordings" / f"org_{organization.pk}" / "folder1"
                payload = json.loads((folder / f"event_{event.pk}.json").read_text(encoding="utf-8"))
                self.assertEqual(payload["details"]["rule_id"], rule.pk)
                self.assertEqual((folder / payload["snapshot"]).read_bytes(), snapshot.getvalue())

    def test_video_loss_waits_before_notifying_and_groups_a_continuous_outage(self):
        cache.clear()
        organization = Organization.objects.create(name="Test", slug="test")
        camera = Camera.objects.create(organization=organization, name="Camera", status=CameraStatus.OFFLINE)
        rule = AnalyticsRule.objects.create(
            organization=organization, camera=camera, kind="offline",
            config={"min_active_seconds": 30},
        )
        started = datetime(2026, 12, 4, 9, tzinfo=ZoneInfo("Asia/Tehran"))
        with patch("apps.analytics.rule_runtime.timezone.now", return_value=started):
            self.assertFalse(offline_worker(rule.pk))
        with patch("apps.analytics.rule_runtime.timezone.now", return_value=started.replace(minute=1)):
            self.assertTrue(offline_worker(rule.pk))
            self.assertFalse(offline_worker(rule.pk))
        self.assertEqual(Event.objects.get().details["rule_id"], rule.pk)


class MotionRuleApiTests(APITestCase):
    def test_external_template_can_be_saved_only_as_disabled(self):
        organization = Organization.objects.create(name="Test", slug="test")
        role = Role.objects.create(organization=organization, name="Analyst", permissions=["analytics.manage"])
        user = User.objects.create_user(username="analyst", organization=organization, role=role)
        camera = Camera.objects.create(organization=organization, name="Camera")
        self.client.force_authenticate(user)
        body = {"camera": camera.pk, "kind": "external", "enabled": False,
                "config": {"name": "Object removal", "template": "object-removal"}}
        response = self.client.post("/api/analytics-rules/", body, format="json")
        self.assertEqual(response.status_code, 201)
        saved = self.client.get("/api/analytics-rules/")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual([rule["id"] for rule in saved.data], [response.data["id"]])
        update = self.client.patch(f"/api/analytics-rules/{response.data['id']}/", {"enabled": True})
        self.assertEqual(update.status_code, 400)

    def test_operator_can_define_several_regions_on_one_camera(self):
        organization = Organization.objects.create(name="Test", slug="test")
        role = Role.objects.create(organization=organization, name="Analyst", permissions=["analytics.manage"])
        user = User.objects.create_user(username="analyst", organization=organization, role=role)
        camera = Camera.objects.create(organization=organization, name="Camera")
        self.client.force_authenticate(user)

        for name, region in [("Door", [0.1, 0.1, 0.3, 0.4]), ("Desk", [0.55, 0.4, 0.8, 0.8])]:
            response = self.client.post("/api/analytics-rules/", {
                "camera": camera.pk, "kind": "motion", "interval_seconds": 15,
                "config": {"name": name, "region": region},
            }, format="json")
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.data["config"]["region"], region)
        self.assertEqual(AnalyticsRule.objects.filter(camera=camera).count(), 2)

        foreign_org = Organization.objects.create(name="Other", slug="other")
        foreign_camera = Camera.objects.create(organization=foreign_org, name="Other camera")
        response = self.client.post("/api/analytics-rules/", {
            "camera": foreign_camera.pk, "kind": "motion",
            "config": {"name": "Unauthorized", "region": [0.1, 0.1, 0.5, 0.5]},
        }, format="json")
        self.assertEqual(response.status_code, 400)


class ObjectRuleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.organization = Organization.objects.create(name="Test", slug="test")
        role = Role.objects.create(organization=self.organization, name="Analyst",
                                   permissions=["analytics.manage", "camera.view", "automation.manage"])
        self.user = User.objects.create_user(username="analyst", organization=self.organization, role=role)
        self.camera = Camera.objects.create(organization=self.organization, name="Camera")
        self.client.force_authenticate(self.user)

    @staticmethod
    def frame(*, object_left=28, illumination=0):
        image = Image.new("L", (200, 120), 100 + illumination)
        ImageDraw.Draw(image).rectangle((object_left, 24, object_left + 30, 62), fill=200 + illumination)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=95)
        return buffer.getvalue()

    def capture(self):
        with patch("apps.mediactl.ffmpeg.grab_snapshot", return_value=self.frame()):
            return self.client.post("/api/analytics-rules/reference/", {"camera": self.camera.pk}, format="json")

    def test_saved_external_rule_can_become_an_object_rule_without_replacing_its_id(self):
        draft = AnalyticsRule.objects.create(
            organization=self.organization, camera=self.camera, kind="external", enabled=False,
            config={"name": "Object removal", "template": "removed"},
        )
        capture = self.capture()
        self.assertEqual(capture.status_code, 200)
        self.assertTrue(capture.data["image"].startswith("data:image/jpeg;base64,"))

        url = f"/api/analytics-rules/{draft.pk}/"
        config = {"name": "Object removal", "region": [0.1, 0.16, 0.36, 0.6]}
        without_reference = self.client.patch(url, {"kind": "object_change", "config": config}, format="json")
        self.assertEqual(without_reference.status_code, 400)
        response = self.client.patch(url, {
            "kind": "object_change", "enabled": True, "config": config,
            "reference_token": capture.data["reference_token"],
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], draft.pk)
        self.assertTrue(response.data["reference_ready"])
        self.assertNotIn("object_reference", response.data)
        repeat = self.client.patch(url, {"config": {**config, "severity": "critical"}}, format="json")
        self.assertEqual(repeat.status_code, 200)

        other_camera = Camera.objects.create(organization=self.organization, name="Other")
        mismatch = self.client.post("/api/analytics-rules/", {
            "camera": other_camera.pk, "kind": "object_change", "config": config,
            "reference_token": capture.data["reference_token"],
        }, format="json")
        self.assertEqual(mismatch.status_code, 400)

    def test_object_change_ignores_lighting_and_requires_persistent_displacement(self):
        from .tasks import object_change_worker

        capture = self.capture()
        response = self.client.post("/api/analytics-rules/", {
            "camera": self.camera.pk, "kind": "object_change",
            "reference_token": capture.data["reference_token"],
            "config": {
                "name": "Object movement", "region": [0.1, 0.16, 0.36, 0.6],
                "min_active_seconds": 10, "save_snapshot": True, "crop_snapshot": True,
            },
        }, format="json")
        self.assertEqual(response.status_code, 201)
        rule_id = response.data["id"]
        with patch("apps.mediactl.ffmpeg.grab_snapshot", return_value=self.frame(illumination=40)):
            self.assertFalse(object_change_worker(rule_id))
        started = datetime(2026, 12, 4, 9, tzinfo=ZoneInfo("Asia/Tehran"))
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            with patch("apps.mediactl.ffmpeg.grab_snapshot", return_value=self.frame(object_left=115)):
                with patch("apps.analytics.rule_runtime.timezone.now", return_value=started):
                    self.assertFalse(object_change_worker(rule_id))
                with patch("apps.analytics.rule_runtime.timezone.now", return_value=started.replace(minute=1)):
                    self.assertTrue(object_change_worker(rule_id))
                    self.assertFalse(object_change_worker(rule_id))
            event = Event.objects.get()
            self.assertEqual(event.type, "object_change")
            with event.snapshot.open("rb") as file, Image.open(file) as evidence:
                self.assertEqual(evidence.size, (52, 53))

    def test_rule_logs_event_and_sends_configured_sms_once_without_app_alarm(self):
        from apps.events.tasks import run_automation

        body = {"camera": self.camera.pk, "kind": "offline", "config": {
            "name": "Camera offline", "severity": "critical",
            "actions": {"sms": True, "in_app": False, "phone": "۰۹۱۲۳۴۵۶۷۸۹", "message": "Camera offline"},
        }}
        with self.settings(NOTIFY={"PROVIDER": "console"}):
            self.assertFalse(self.client.get("/api/analytics-rules/notification-options/").data["sms_available"])
            self.assertEqual(self.client.post("/api/analytics-rules/", body, format="json").status_code, 400)
        with self.settings(NOTIFY={"PROVIDER": "kavenegar", "KAVENEGAR_API_KEY": "test"}):
            self.assertTrue(self.client.get("/api/analytics-rules/notification-options/").data["sms_available"])
            response = self.client.post("/api/analytics-rules/", body, format="json")
            self.assertEqual(response.status_code, 201)
            self.camera.status = CameraStatus.OFFLINE
            self.camera.save(update_fields=["status"])
            self.assertTrue(offline_worker(response.data["id"]))
            event = Event.objects.get()
            self.assertTrue(event.acknowledged)
            self.assertEqual(event.severity, "critical")
            with patch("apps.events.notify.send_sms", return_value=True) as sender:
                self.assertEqual(run_automation(event.pk), 1)
                self.assertEqual(run_automation(event.pk), 0)
            sender.assert_called_once_with("09123456789", "Camera offline")

    @patch("apps.analytics.plates.iranian_ocr_available", return_value=True)
    def test_iranian_plate_watchlist_controls_alarms_not_read_history(self, availability):
        from .models import PlateRead, PlateWatchlist
        from .tasks import alpr_worker

        PlateWatchlist.objects.create(organization=self.organization, plate="۱۲ ب ۳۴۵ - ۶۷")
        detections = [
            {"plate": "12ب34567", "confidence": 91, "country": "ir"},
            {"plate": "34ب56789", "confidence": 88, "country": "ir"},
            {"plate": "56ب78912", "confidence": 30, "country": "ir"},
        ]
        response = self.client.post("/api/analytics-rules/", {
            "camera": self.camera.pk, "kind": "alpr",
            "config": {"name": "Plate", "template": "alpr", "watchlist_only": True, "min_confidence": 75},
        }, format="json")
        self.assertEqual(response.status_code, 201)
        with (
            patch("apps.mediactl.ffmpeg.grab_snapshot", return_value=self.frame()),
            patch("apps.analytics.plates.recognize_iranian", return_value=detections),
        ):
            self.assertEqual(alpr_worker(response.data["id"]), 2)
            self.assertEqual(alpr_worker(response.data["id"]), 0)
        self.assertEqual(PlateRead.objects.count(), 2)
        event = Event.objects.get()
        self.assertTrue(event.details["watchlist"])
        self.assertTrue(PlateRead.objects.get(event=event).watchlist_hit)
