import json
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.access.models import AttendanceDevice, AttendanceLog
from apps.accounts.models import Organization, Role, User


class AttendanceApiTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Example", slug="example")
        self.user = self.user_for(self.org, "operator", ["access.view", "access.manage"])
        self.client.force_authenticate(self.user)

    def user_for(self, organization, username, permissions):
        role = Role.objects.create(organization=organization, name=username, permissions=permissions)
        return User.objects.create_user(username=username, organization=organization, role=role)

    def device(self, ip, direction="both"):
        response = self.client.post("/api/attendance-devices/", {
            "name": "Lobby clock", "ip_address": ip, "direction": direction,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def test_device_ingest_is_idempotent_and_report_uses_tehran_day(self):
        device = self.device("192.0.2.5")
        url = f"/api/attendance-devices/{device}/ingest/"
        records = [
            {"person_code": "007", "direction": "in", "occurred_at": "2026-12-04T21:00:00Z"},
            {"person_code": "007", "direction": "in", "occurred_at": "2026-12-05T09:00:00+03:30"},
            {"person_code": "022", "direction": "out", "occurred_at": "2026-12-05T17:00:00+03:30"},
            {"person_code": "045", "direction": "out", "occurred_at": "2026-12-06T00:00:00+03:30"},
        ]
        response = self.client.post(url, {"records": records}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"imported": 4, "duplicates": 0})
        retry = self.client.post(url, {"records": records}, format="json")
        self.assertEqual(retry.data, {"imported": 0, "duplicates": 4})

        report = self.client.get("/api/attendance-logs/", {"date_from": "2026-12-05", "date_to": "2026-12-05"})
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.data["totals"], {"entries": 2, "exits": 1, "people_in": 1, "people_out": 1})
        self.assertEqual(report.data["count"], 3)
        self.assertEqual(report.data["results"][0]["device_ip"], "192.0.2.5")

    def test_csv_import_uses_fixed_direction_and_rejects_invalid_batches(self):
        device = self.device("192.0.2.5", "in")
        url = f"/api/attendance-devices/{device}/ingest/"
        uploaded = SimpleUploadedFile("records.csv", (
            "person_code,occurred_at,person_name\r\n"
            "00043,2026-12-05T10:30:00+03:30,آزمایش"
        ).encode("utf-8-sig"), content_type="text/csv")
        response = self.client.post(url, {"file": uploaded}, format="multipart")
        self.assertEqual(response.data, {"imported": 1, "duplicates": 0})

        invalid = self.client.post(url, {"records": [
            {"person_code": "011", "occurred_at": "2026-12-05T11:00:00+03:30"},
            {"person_code": "012", "direction": "out", "occurred_at": "2026-12-05T12:00:00+03:30"},
        ]}, format="json")
        self.assertEqual(invalid.status_code, 400)
        report = self.client.get("/api/attendance-logs/", {"date_from": "2026-12-05", "date_to": "2026-12-05"})
        self.assertEqual(report.data["count"], 1)
        self.assertEqual(report.data["results"][0]["person_code"], "00043")

    def test_view_only_and_other_organization_cannot_ingest(self):
        device = self.device("192.0.2.5")
        payload = {"records": [{"person_code": "1", "direction": "in", "occurred_at": "2026-12-05T08:00:00Z"}]}
        url = f"/api/attendance-devices/{device}/ingest/"
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 200)

        observer = self.user_for(self.org, "observer", ["access.view"])
        self.client.force_authenticate(observer)
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)

        other = Organization.objects.create(name="Other", slug="other")
        self.client.force_authenticate(self.user_for(other, "other", ["access.view", "access.manage"]))
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 404)
        report = self.client.get("/api/attendance-logs/", {"date_from": "2026-12-05", "date_to": "2026-12-05"})
        self.assertEqual(report.data["count"], 0)

    @override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=[
        "example=https://clock.example/records", "example=https://bridge.example/records",
    ])
    def test_api_configuration_encrypts_credential_and_requires_explicit_replacement(self):
        device = self.device("192.0.2.5")
        url = f"/api/attendance-devices/{device}/"
        response = self.client.patch(url, {
            "api_endpoint": "https://clock.example/records", "api_token": "sample-token",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["api_has_token"])
        self.assertNotIn("api_token", response.data)
        self.assertNotIn("sample-token", str(self.client.get(url).data))
        stored = AttendanceDevice.objects.get(pk=device)
        self.assertNotIn("sample-token", stored.api_token_encrypted)

        change = {"api_endpoint": "https://bridge.example/records"}
        self.assertEqual(self.client.patch(url, change, format="json").status_code, 400)
        cleared = self.client.patch(url, {**change, "api_token": ""}, format="json")
        self.assertEqual(cleared.status_code, 200, cleared.data)
        self.assertFalse(cleared.data["api_has_token"])

    @override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=["example=http://192.0.2.5/records"])
    def test_api_configuration_requires_exact_allowlist_and_tls_for_token(self):
        device = self.device("192.0.2.5")
        url = f"/api/attendance-devices/{device}/"
        for endpoint in (
            "http://192.0.2.5/other", "https://192.0.2.5/records", "http://192.0.2.6/records",
            "http://user@192.0.2.5/records", "http://192.0.2.5/records?token=sensitive",
        ):
            with self.subTest(endpoint=endpoint):
                response = self.client.patch(url, {"api_endpoint": endpoint}, format="json")
                self.assertEqual(response.status_code, 400, response.data)
        response = self.client.patch(url, {
            "api_endpoint": "http://192.0.2.5/records", "api_token": "sample-token",
        }, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.patch(url, {"api_endpoint": "http://192.0.2.5/records"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    @override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=["example=https://clock.example/records"])
    def test_api_test_and_import_use_saved_settings_and_deduplicate(self):
        device_id = self.device("192.0.2.5", "in")
        url = f"/api/attendance-devices/{device_id}/"
        response = self.client.patch(url, {
            "api_endpoint": "https://clock.example/records", "api_token": "sample-token",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        payload = {"records": [{"person_code": "00014", "occurred_at": "2026-12-05T09:00:00+03:30"}]}
        with patch("http.client.HTTPSConnection") as connect:
            connection = connect.return_value
            source = connection.getresponse.return_value
            source.status = 200
            source.getheader.side_effect = {"Content-Type": "application/json"}.get
            source.read1.side_effect = [json.dumps(payload).encode(), b""] * 3
            tested = self.client.post(f"{url}test-api/", format="json")
            self.assertEqual(tested.status_code, 200, tested.data)
            self.assertEqual(tested.data, {"records": 1})
            self.assertFalse(AttendanceLog.objects.filter(device_id=device_id).exists())
            self.assertEqual(connect.call_args.args, ("clock.example", None))
            args, kwargs = connection.request.call_args
            self.assertEqual(args, ("GET", "/records"))
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sample-token")

            imported = self.client.post(f"{url}import-api/", format="json")
            self.assertEqual(imported.data, {"imported": 1, "duplicates": 0})
            retry = self.client.post(f"{url}import-api/", format="json")
            self.assertEqual(retry.data, {"imported": 0, "duplicates": 1})
            self.assertEqual(AttendanceLog.objects.get(device_id=device_id).direction, "in")

    @override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=["example=https://clock.example/records"])
    def test_api_import_rejects_redirects_invalid_records_and_oversized_bodies(self):
        device_id = self.device("192.0.2.5")
        url = f"/api/attendance-devices/{device_id}/"
        self.client.patch(url, {"api_endpoint": "https://clock.example/records"}, format="json")
        with patch("http.client.HTTPSConnection") as connect:
            source = connect.return_value.getresponse.return_value
            source.getheader.side_effect = {"Content-Type": "application/json"}.get
            for status_code, chunks in (
                (302, []),
                (200, [b'{"records":[{"person_code":"1","occurred_at":"invalid"}]}']),
                (200, [b'{"records":[' + b" " * (512 * 1024) + b"]}"]),
            ):
                with self.subTest(status_code=status_code, chunks=len(chunks)):
                    source.status = status_code
                    source.read1.side_effect = [*chunks, b""]
                    response = self.client.post(f"{url}import-api/", format="json")
                    self.assertEqual(response.status_code, 502, response.data)
            self.assertEqual(connect.call_count, 3)
            self.assertFalse(AttendanceLog.objects.filter(device_id=device_id).exists())

    @override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=["example=https://clock.example/records"])
    def test_api_actions_check_permissions_device_state_and_current_allowlist(self):
        device_id = self.device("192.0.2.5")
        url = f"/api/attendance-devices/{device_id}/"
        self.client.patch(url, {"api_endpoint": "https://clock.example/records"}, format="json")
        with patch("http.client.HTTPSConnection") as connect:
            with override_settings(ATTENDANCE_API_ALLOWED_ENDPOINTS=[]):
                self.assertEqual(self.client.post(f"{url}import-api/").status_code, 400)
            AttendanceDevice.objects.filter(pk=device_id).update(enabled=False)
            self.assertEqual(self.client.post(f"{url}test-api/").status_code, 400)

            observer = self.user_for(self.org, "observer", ["access.view"])
            self.client.force_authenticate(observer)
            self.assertEqual(self.client.patch(url, {"api_token": "example"}, format="json").status_code, 403)
            self.assertEqual(self.client.post(f"{url}test-api/").status_code, 403)
            other = Organization.objects.create(name="Other", slug="other")
            self.client.force_authenticate(self.user_for(other, "other", ["access.view", "access.manage"]))
            self.assertEqual(self.client.post(f"{url}import-api/").status_code, 404)
            other_device = self.device("192.0.2.5")
            response = self.client.patch(f"/api/attendance-devices/{other_device}/", {
                "api_endpoint": "https://clock.example/records",
            }, format="json")
            self.assertEqual(response.status_code, 400, response.data)
            connect.assert_not_called()
