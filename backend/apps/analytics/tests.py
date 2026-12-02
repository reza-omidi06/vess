from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from PIL import Image, ImageDraw
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras.models import Camera
from apps.events.models import Event

from .models import AnalyticsRule
from .tasks import motion_worker


class MotionRuleTests(TestCase):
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


class MotionRuleApiTests(APITestCase):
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
