from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras.models import Camera
from apps.events.models import AutomationRule, Event


class DemoSeedTests(TestCase):
    @override_settings(VMS_DEMO_MODE=False)
    def test_existing_demo_sms_rule_cannot_match_an_operational_camera(self):
        org = Organization.objects.create(name="Default", slug="default")
        camera = Camera.objects.create(organization=org, name="Real camera")
        demo = Camera.objects.create(
            organization=org, name="Demo", manufacturer="Demo", model="TestPattern", path="/test_video",
        )
        rule = AutomationRule.objects.create(
            organization=org, name="پیامک هشدار آتش", event_type="fire",
            min_severity="info", action="send_sms", params={"phone": "+989120000000"},
        )
        call_command("seed_demo", stdout=StringIO())
        rule.refresh_from_db()
        self.assertEqual(rule.camera, demo)
        self.assertFalse(rule.matches(Event(organization=org, camera=camera, type="fire", severity="critical")))


class AuthRbacTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Org", slug="org")
        self.admin_role = Role.objects.create(
            organization=self.org,
            name="admin",
            permissions=["user.manage", "camera.view"],
            is_system=True,
        )
        self.viewer_role = Role.objects.create(
            organization=self.org, name="viewer", permissions=["camera.view"]
        )
        self.admin = User.objects.create_user(
            username="a", password="pw12345678", organization=self.org, role=self.admin_role
        )
        self.viewer = User.objects.create_user(
            username="v", password="pw12345678", organization=self.org, role=self.viewer_role
        )

    def _login(self, username):
        res = self.client.post(
            "/api/auth/token/", {"username": username, "password": "pw12345678"}, format="json"
        )
        self.assertEqual(res.status_code, 200, res.content)
        return res.data["access"]

    def test_login_returns_user_and_permissions(self):
        res = self.client.post(
            "/api/auth/token/", {"username": "a", "password": "pw12345678"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("user", res.data)
        self.assertIn("user.manage", res.data["user"]["permissions"])

    def test_me_endpoint(self):
        token = self._login("v")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["username"], "v")
        self.assertEqual(res.data["permissions"], ["camera.view"])

    def test_viewer_cannot_manage_users(self):
        token = self._login("v")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, 403)

    def test_admin_can_list_users(self):
        token = self._login("a")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, 200)
