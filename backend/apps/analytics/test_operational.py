import io
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from PIL import Image, ImageDraw
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.cameras.models import Camera
from apps.events.models import Event

from .models import AnalyticsRule, ObjectDetection, PlateRead
from .tasks import tripwire_worker


class OperationalAnalyticsTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Site", slug="site")
        self.user = User.objects.create_user(username="admin", organization=self.org, is_superuser=True)
        self.camera = Camera.objects.create(organization=self.org, name="Entry")
        self.demo = Camera.objects.create(organization=self.org, name="Sample", manufacturer="Demo",
                                          model="TestPattern", path="/test_video")
        self.client.force_authenticate(self.user)

    @override_settings(VMS_DEMO_MODE=False)
    def test_analysis_tables_hide_sample_camera_data(self):
        for camera in (self.camera, self.demo):
            PlateRead.objects.create(organization=self.org, camera=camera, plate="12ب34567", confidence=84.3)
            ObjectDetection.objects.create(organization=self.org, camera=camera, label="person", confidence=94.1)
        for route, confidence in (("plate-reads", 84.3), ("object-detections", 94.1)):
            response = self.client.get(f"/api/{route}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual([row["camera"] for row in response.data["results"]], [self.camera.pk])
            self.assertEqual(response.data["results"][0]["confidence"], confidence)

    def test_watchlist_normalizes_iranian_plates_and_rejects_corrupt_input(self):
        route = "/api/plate-watchlist/"
        invalid = self.client.post(route, {"plate": "۱۲?۳۴۵–۶۷"}, format="json")
        self.assertEqual(invalid.status_code, 400)
        valid = self.client.post(route, {"plate": "۱۲ ب ۳۴۵ ایران ۶۷"}, format="json")
        self.assertEqual(valid.status_code, 201)
        self.assertEqual(valid.data["plate"], "12ب34567")

    def test_rule_accepts_multiple_lines_and_preserves_their_order(self):
        lines = [[[0.1, 0.3], [0.9, 0.3]], [[0.1, 0.7], [0.9, 0.7]]]
        response = self.client.post("/api/analytics-rules/", {
            "camera": self.camera.pk, "kind": "tripwire", "config": {
                "name": "Entry crossing", "template": "tripwire", "lines": lines, "direction": "a-to-b",
                "save_snapshot": True, "save_clip": True, "clip_seconds": 8,
            },
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["config"]["lines"], lines)
        self.assertEqual(response.data["config"]["clip_seconds"], 8)

    def test_one_track_emits_independent_events_for_both_lines(self):
        cache.clear()
        rule = AnalyticsRule.objects.create(
            organization=self.org, camera=self.camera, kind="tripwire",
            config={"name": "Two lines", "lines": [
                [[0.1, 0.3], [0.9, 0.3]], [[0.1, 0.7], [0.9, 0.7]],
            ], "direction": "a-to-b", "save_snapshot": False},
        )
        frames = []
        for center in (None, 12, 30, 46, 70, 84):
            frame = Image.new("L", (112, 100))
            if center is not None:
                ImageDraw.Draw(frame).rectangle((44, center - 5, 58, center + 5), fill=255)
            buffer = io.BytesIO()
            frame.save(buffer, format="JPEG")
            frames.append(buffer.getvalue())
        with patch("apps.analytics.tasks._capture_frames", return_value=frames):
            self.assertTrue(tripwire_worker(rule.pk))
            self.assertFalse(tripwire_worker(rule.pk))
        self.assertEqual(
            [event.details["line_number"] for event in Event.objects.order_by("id")],
            [1, 2],
        )
