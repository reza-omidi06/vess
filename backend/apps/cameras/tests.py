from datetime import timedelta
from unittest import mock
from xml.etree import ElementTree

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras import device_info
from apps.cameras.models import Camera
from apps.cameras.tasks import health_check_all
from apps.events.models import Event
from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg


class MediaCtlTests(APITestCase):
    @override_settings(HIKVISION_NVR={"URL": "http://recorder",
        "USERNAME": "viewer", "PASSWORD": "test", "ORGANIZATION": "test"})
    def test_device_protocol_and_channel_come_from_matching_recorder_entry(self):
        organization = Organization.objects.create(name="Test", slug="test")
        camera = Camera(
            organization=organization, name="Camera", rtsp_url="rtsp://192.0.2.2/stream",
            manufacturer="Brand", model="Model",
        )
        channel = ElementTree.fromstring(
            "<InputProxyChannel><id>6</id><srcInputPortDescriptor>"
            "<ipAddress>192.0.2.2</ipAddress><proxyProtocol>HIKVISION</proxyProtocol>"
            "</srcInputPortDescriptor></InputProxyChannel>",
        )
        self.assertEqual(
            device_info.detect(camera, [channel]),
            {"device_protocol": "HIKVISION", "nvr_channel": 6},
        )
        camera.nvr_channel = 6
        camera.device_protocol = "HIKVISION"
        self.assertEqual(device_info.detect(camera, None), {"device_protocol": "HIKVISION"})
        with mock.patch.object(device_info.onvif, "get_device_info", return_value={}):
            self.assertEqual(
                device_info.detect(camera, []),
                {"device_protocol": "ONVIF", "nvr_channel": None},
            )

    def test_idle_on_demand_camera_uses_a_stream_probe(self):
        org = Organization.objects.create(name="O", slug="o")
        camera = Camera.objects.create(organization=org, name="Idle", status="offline")
        with (
            mock.patch.object(media_client, "get_path_status", return_value={"ready": False}),
            mock.patch.object(ffmpeg, "probe_connectivity", return_value=True),
        ):
            health_check_all()
        camera.refresh_from_db()
        self.assertEqual(camera.status, "online")
        self.assertIsNotNone(camera.last_seen)
        self.assertFalse(Event.objects.exists())

    def test_media_outage_expires_an_online_status_without_a_camera_alarm(self):
        org = Organization.objects.create(name="O", slug="o")
        camera = Camera.objects.create(
            organization=org, name="Camera", status="online",
            last_seen=timezone.now() - timedelta(minutes=5),
        )
        with mock.patch.object(media_client, "get_path_status", return_value=None):
            health_check_all()
        camera.refresh_from_db()
        self.assertEqual(camera.status, "unknown")
        self.assertFalse(Event.objects.exists())

    def test_recovering_a_missing_path_only_adds_without_overwriting(self):
        org = Organization.objects.create(name="O", slug="o")
        camera = Camera.objects.create(organization=org, name="Camera")
        with (
            mock.patch.object(media_client.requests, "post") as add,
            mock.patch.object(media_client.requests, "patch") as update,
        ):
            self.assertTrue(media_client.sync_camera_path(camera, create_only=True))
        add.assert_called_once()
        update.assert_not_called()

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

    def test_recording_requires_media_configuration_to_succeed(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        camera = Camera.objects.get(name="mine")
        url = f"/api/cameras/{camera.id}/recording/"
        with mock.patch.object(media_client, "sync_camera_path", return_value=False):
            rejected = self.client.post(url, {"enabled": True})
        self.assertEqual(rejected.status_code, 502)
        self.assertFalse(Camera.objects.get(pk=camera.pk).is_recording)
        with mock.patch.object(media_client, "sync_camera_path", return_value=True):
            accepted = self.client.post(url, {"enabled": True})
        self.assertEqual(accepted.status_code, 200)
        self.assertTrue(Camera.objects.get(pk=camera.pk).is_recording)

    @override_settings(VMS_DEMO_MODE=False)
    def test_demo_camera_and_its_alerts_are_excluded_from_the_operational_dashboard(self):
        self.client.force_authenticate(self.user)
        demo = Camera.objects.create(
            organization=self.org1, name="Test pattern", status="online",
            manufacturer="Demo", model="TestPattern", path="/test_video",
        )
        Event.objects.create(organization=self.org1, camera=demo, type="motion", severity="warning")
        res = self.client.get("/api/dashboard/summary")
        self.assertEqual(res.data["cameras"]["total"], 1)
        self.assertEqual(res.data["cameras"]["recording"], 0)
        self.assertEqual(res.data["unacknowledged"], 0)
        self.assertTrue(Event.objects.filter(camera=demo).exists())
