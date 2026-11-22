from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User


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
