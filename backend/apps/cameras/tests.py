from datetime import timedelta
from unittest import mock
from xml.etree import ElementTree

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, Role, User
from apps.cameras import device_info, onvif
from apps.cameras.models import Camera
from apps.cameras.tasks import health_check_all
from apps.events.models import Event
from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg


class MediaCtlTests(APITestCase):
    def test_discovery_only_uses_video_advertisements_from_the_responding_address(self):
        packet = f"""<Envelope xmlns:a="{onvif.ADDRESSING_NS}" xmlns:d="{onvif.DISCOVERY_NS}">
        <a:RelatesTo>probe1</a:RelatesTo><d:ProbeMatches>
          <d:ProbeMatch>
            <d:Types>dn:NetworkVideoTransmitter</d:Types>
            <d:Scopes>onvif://www.onvif.org/name/Front%20door</d:Scopes>
            <d:XAddrs>http://192.168.1.2/onvif http://192.168.1.1/onvif</d:XAddrs>
          </d:ProbeMatch>
        </d:ProbeMatches></Envelope>""".encode()
        result = list(onvif._matches(packet, "192.168.1.2", "probe1"))
        self.assertEqual(result, [{
            "host": "192.168.1.2", "port": 80,
            "xaddr": "http://192.168.1.2/onvif", "name": "Front door",
        }])
        self.assertEqual(list(onvif._matches(packet, "192.168.1.2", "other")), [])
        unrelated = packet.replace(b"dn:NetworkVideoTransmitter", b"tds:Device")
        self.assertEqual(list(onvif._matches(unrelated, "192.168.1.2", "probe1")), [])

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
                {"device_protocol": "", "nvr_channel": None},
            )

    @override_settings(HIKVISION_NVR={"URL": "http://recorder",
        "USERNAME": "viewer", "PASSWORD": "test", "ORGANIZATION": "test"})
    def test_recorder_identity_distinguishes_brand_from_connection_protocol(self):
        organization = Organization.objects.create(name="Test", slug="test")
        for reported, model, expected, protocol in (
            ("PEA", "IPC-E2F4D-I30", "Hares", "ONVIF"),
            ("Hikvision", "IPC-T120-D", "HiLook", "HIKVISION"),
            ("Hikvision", "IPC-D120", "HiLook", "HIKVISION"),
            ("Hikvision", "DS-2CD2120F-I", "Hikvision", "HIKVISION"),
            ("PEA", "Unrelated", "PEA", "ONVIF"),
        ):
            with self.subTest(model=model):
                camera = Camera(organization=organization, name="Tiandy_Manager",
                    rtsp_url="rtsp://recorder/Streaming/Channels/801")
                channel = ElementTree.fromstring(f"""
                    <InputProxyChannel><id>8</id><sourceInputPortDescriptor>
                      <manufacturer>{reported}</manufacturer><model>{model}</model>
                      <proxyProtocol>{protocol}</proxyProtocol>
                    </sourceInputPortDescriptor></InputProxyChannel>
                """)
                self.assertEqual(device_info.detect(camera, [channel]), {
                    "manufacturer": expected, "model": model,
                    "device_protocol": protocol, "nvr_channel": 8,
                })

    def test_isapi_model_identifies_hilook_with_hikvision_transport(self):
        organization = Organization.objects.create(name="Test", slug="test")
        camera = Camera(organization=organization, name="Direct", host="192.168.1.3",
            path="/Streaming/Channels/101")
        device = ElementTree.fromstring("<DeviceInfo><model>IPC-T120-D</model></DeviceInfo>")
        with mock.patch.object(device_info, "_read_isapi", return_value=device):
            self.assertEqual(device_info.detect(camera, None), {
                "manufacturer": "HiLook", "model": "IPC-T120-D", "device_protocol": "HIKVISION",
            })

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

    def test_camera_list_resolves_previously_saved_hardware_identity(self):
        Camera.objects.filter(organization=self.org1).update(
            manufacturer="PEA", model="IPC-E2F4D-I30", device_protocol="ONVIF",
        )
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/cameras/")
        camera = response.data["results"][0]
        self.assertEqual((camera["manufacturer"], camera["model"], camera["device_protocol"]),
            ("Hares", "IPC-E2F4D-I30", "ONVIF"))

    def test_discovery_needs_camera_management_permission(self):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/cameras/discover/", {"timeout": 1})
        self.assertEqual(response.status_code, 403)

    @override_settings(CAMERA_DISCOVERY_ADAPTERS=["sadp=adapters.hikvision"])
    def test_discovery_merges_protocols_and_returns_only_local_devices(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        with (
            mock.patch("apps.cameras.onvif.discover", return_value=[
                {"host": "192.168.1.3", "port": 80, "name": "Front"},
                {"host": "127.0.0.1", "port": 80},
            ]),
            mock.patch("apps.cameras.discovery._run_adapter", return_value=[
                {"host": "192.168.1.3", "manufacturer": "Hikvision", "model": "IPC-D120"},
            ]),
        ):
            response = self.client.post("/api/cameras/discover/", {"timeout": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["devices"]), 1)
        camera = response.data["devices"][0]
        self.assertEqual(camera["host"], "192.168.1.3")
        self.assertEqual(camera["manufacturer"], "HiLook")
        self.assertEqual(camera["onvif_port"], 80)
        self.assertEqual(camera["protocols"], ["onvif", "sadp"])

    def test_discovery_rejects_long_or_invalid_timeout(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/cameras/discover/", {"timeout": "infinite"})
        self.assertEqual(response.status_code, 400)

    @override_settings(HIKVISION_NVR={
        "URL": "http://192.168.10.1", "USERNAME": "viewer",
        "PASSWORD": "test", "ORGANIZATION": "o2",
    })
    def test_discovery_includes_configured_recorder_inventory_only_for_its_organization(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        channel = ElementTree.fromstring("""
            <InputProxyChannel><id>6</id><name>Door</name><sourceInputPortDescriptor>
              <ipAddress>192.168.10.3</ipAddress><proxyProtocol>ONVIF</proxyProtocol><managePortNo>80</managePortNo>
            </sourceInputPortDescriptor></InputProxyChannel>
        """)
        with (
            mock.patch("apps.cameras.onvif.discover", return_value=[]),
            mock.patch.object(device_info, "recorder_channels", return_value=[channel]) as inventory,
        ):
            other = self.client.post("/api/cameras/discover/", {})
            self.assertEqual(other.data["devices"], [])
            inventory.assert_not_called()
            self.user.organization = self.org2
            self.user.save(update_fields=["organization"])
            own = self.client.post("/api/cameras/discover/", {})
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.data["devices"], [{
            "host": "192.168.10.3", "name": "Door", "protocols": ["nvr"],
            "onvif_port": 80, "nvr_channel": 6,
        }])

    def test_probe_reports_only_services_advertised_by_the_device(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        camera = mock.Mock()
        camera.devicemgmt.GetServices.return_value = [
            mock.Mock(Namespace="http://www.onvif.org/ver20/ptz/wsdl"),
            mock.Mock(Namespace="http://www.onvif.org/ver10/events/wsdl"),
        ]
        camera.devicemgmt.GetDeviceInformation.return_value = mock.Mock(
            Manufacturer="PEA", Model="IPC-E2F4D-I30", FirmwareVersion="1.0",
        )
        media = camera.create_media_service.return_value
        media.GetProfiles.return_value = [mock.Mock(token="main"), mock.Mock(token="sub")]
        media.GetStreamUri.return_value.Uri = "rtsp://provided:secret@0.0.0.0:554/stream"
        endpoint = "https://192.168.1.3:8443/device/soap"
        with mock.patch("apps.cameras.onvif._connect", return_value=camera) as connect:
            response = self.client.post("/api/cameras/onvif/probe", {
                "host": "192.168.1.3", "port": 8443, "endpoint": endpoint,
            })
        connect.assert_called_once_with("192.168.1.3", 8443, "", "", endpoint)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["info"]["manufacturer"], "Hares")
        self.assertEqual(response.data["info"]["model"], "IPC-E2F4D-I30")
        self.assertEqual(response.data["capabilities"], {"profiles": 2, "services": ["events", "ptz"]})
        self.assertEqual(response.data["rtsp_url"], "rtsp://192.168.1.3:554/stream")

    def test_connection_test_uses_the_selected_transport_without_saving(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        with mock.patch.object(ffmpeg, "probe_connectivity", return_value=True) as probe:
            response = self.client.post("/api/cameras/test-connection/", {
                "host": "192.168.1.3", "port": 8554, "path": "/main", "transport": "udp",
            })
        self.assertEqual(response.data, {"reachable": True})
        probe.assert_called_once_with("rtsp://192.168.1.3:8554/main", transport="udp")
        self.assertFalse(Camera.objects.filter(host="192.168.1.3").exists())

    def test_probe_reuses_saved_credentials_for_a_full_url_on_the_same_host(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        camera = Camera.objects.get(name="mine")
        Camera.objects.filter(pk=camera.pk).update(host="", rtsp_url="rtsp://camera.lan/main", username="viewer", password="saved")
        with mock.patch.object(onvif, "probe_device", return_value={}) as probe:
            response = self.client.post("/api/cameras/onvif/probe", {
                "host": "camera.lan", "camera": camera.pk, "username": "viewer",
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(probe.call_args.kwargs["password"], "saved")

    def test_camera_update_does_not_send_saved_password_to_a_new_onvif_host(self):
        self.user.role.permissions.append("camera.manage")
        self.user.role.save()
        self.client.force_authenticate(self.user)
        camera = Camera.objects.get(name="mine")
        Camera.objects.filter(pk=camera.pk).update(host="192.168.1.2", onvif_host="192.168.1.3", password="saved")
        with mock.patch.object(media_client, "sync_camera_path", return_value=True):
            response = self.client.patch(f"/api/cameras/{camera.pk}/", {"onvif_host": "192.168.1.4"})
        self.assertEqual(response.status_code, 200)
        camera.refresh_from_db()
        self.assertEqual(camera.password, "")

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
