from unittest import mock

from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras.models import Camera
from apps.mediactl import client as media_client


class MediaCtlTests(APITestCase):
    def test_path_name_and_source_url(self):
        org = Organization.objects.create(name="O", slug="o")
        cam = Camera.objects.create(
            organization=org, name="c", host="1.2.3.4", port=554, path="/s",
            username="u", password="p",
        )
        self.assertEqual(media_client.path_name_for(cam), f"cam_{cam.id}")
        self.assertEqual(
            media_client.build_source_url(cam), "rtsp://u:p@1.2.3.4:554/s"
        )
        # Explicit rtsp_url wins.
        cam.rtsp_url = "rtsp://example/stream"
        self.assertEqual(media_client.build_source_url(cam), "rtsp://example/stream")

    def test_playback_urls_shape(self):
        org = Organization.objects.create(name="O", slug="o")
        cam = Camera.objects.create(organization=org, name="c")
        urls = media_client.playback_urls(cam)
        self.assertIn("whep", urls["webrtc"])
        self.assertTrue(urls["hls"].endswith("index.m3u8"))


class CameraOrgScopingTests(APITestCase):
    def setUp(self):
        self.org1 = Organization.objects.create(name="O1", slug="o1")
        self.org2 = Organization.objects.create(name="O2", slug="o2")
        role = Role.objects.create(
            organization=self.org1, name="r", permissions=["camera.view"]
        )
        self.user = User.objects.create_user(
            username="u", password="pw12345678", organization=self.org1, role=role
        )
        Camera.objects.create(organization=self.org1, name="mine")
        Camera.objects.create(organization=self.org2, name="theirs")

    def test_user_only_sees_own_org_cameras(self):
        res = self.client.post(
            "/api/auth/token/", {"username": "u", "password": "pw12345678"}, format="json"
        )
        token = res.data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        with mock.patch.object(media_client, "sync_camera_path", return_value=True):
            res = self.client.get("/api/cameras/")
        self.assertEqual(res.status_code, 200)
        names = [c["name"] for c in res.data["results"]]
        self.assertEqual(names, ["mine"])
