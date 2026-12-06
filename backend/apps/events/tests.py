import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AuditLog, Organization, Role, User
from apps.cameras.models import Camera

from .models import Event


@override_settings(VMS_DEMO_MODE=False)
class EventArchiveTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Mine", slug="mine")
        self.other_org = Organization.objects.create(name="Other", slug="other")
        role = Role.objects.create(
            organization=self.org, name="Operator", permissions=["event.view", "event.ack", "report.view"]
        )
        self.user = User.objects.create(username="operator", organization=self.org, role=role)
        self.client.force_authenticate(self.user)
        self.mine = Event.objects.create(
            organization=self.org, type="fire", details={"sample": 3}, snapshot="events/test.jpg"
        )
        self.acknowledged = Event.objects.create(
            organization=self.org, type="manual", acknowledged=True, ack_by=self.user, cleared=True
        )
        self.theirs = Event.objects.create(organization=self.other_org, type="tamper")
        demo = Camera.objects.create(
            organization=self.org, name="Demo", manufacturer="Demo", model="TestPattern", path="/test_video"
        )
        self.demo_event = Event.objects.create(organization=self.org, camera=demo, type="motion")

    def test_clear_archives_all_visible_events_for_own_organization_and_preserves_history(self):
        initial_count = self.client.get("/api/dashboard/summary").data["unacknowledged"]
        layer = get_channel_layer()
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(f"org_{self.org.pk}", channel)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            res = self.client.post("/api/events/clear-all/?acknowledged=false")

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["archived"], 2)
        self.assertEqual(initial_count, 1)
        self.assertEqual(self.client.get("/api/events/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/events/{self.mine.pk}/").status_code, 404)
        summary = self.client.get("/api/dashboard/summary").data
        self.assertEqual(summary["unacknowledged"], 0)
        self.assertEqual(summary["events_24h"], 0)
        self.assertEqual(self.client.get("/api/dashboard/events-timeseries").data, [])
        self.assertContains(self.client.get("/api/reports/events"), ",fire,")
        self.mine.refresh_from_db()
        self.acknowledged.refresh_from_db()
        self.theirs.refresh_from_db()
        self.demo_event.refresh_from_db()
        self.assertEqual(self.mine.snapshot.name, "events/test.jpg")
        self.assertEqual(self.mine.details, {"sample": 3})
        self.assertFalse(self.mine.acknowledged)
        self.assertTrue(self.acknowledged.cleared)
        self.assertIsNone(self.theirs.archive_batch)
        self.assertIsNone(self.demo_event.archive_batch)
        audit = AuditLog.objects.get(organization=self.org, user=self.user, action="event.clear_all")
        self.assertEqual(audit.target, res.data["archive_batch"])
        self.assertEqual(audit.detail["archived"], 2)
        self.assertEqual(len(callbacks), 1)
        message = async_to_sync(asyncio.wait_for)(layer.receive(channel), timeout=1)
        self.assertEqual(message, {"type": "events.changed"})

    def test_clip_download_requires_a_ready_event_from_the_organization(self):
        self.mine.clip_folder = self.theirs.clip_folder = "evidence"
        self.theirs.clip_status = Event.ClipStatus.READY
        self.theirs.save()
        url = f"/api/events/{self.mine.pk}/clip/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(f"/api/events/{self.theirs.pk}/clip/").status_code, 404)
        self.mine.clip_status = Event.ClipStatus.READY
        self.mine.save()
        with TemporaryDirectory() as temporary, self.settings(RECORDINGS_DIR=temporary):
            folder = Path(temporary) / f"org_{self.org.pk}" / "evidence"
            folder.mkdir(parents=True)
            (folder / f"event_{self.mine.pk}.mp4").write_bytes(b"clip contents")
            response = self.client.get(url)
            self.addCleanup(response.close)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"clip contents")
            response.close()

    def test_restore_recovers_only_the_requesting_organizations_selected_batch(self):
        first = self.client.post("/api/events/clear-all/")
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        new = Event.objects.create(organization=self.org, type="offline")
        self.assertEqual(self.client.get("/api/events/").data["count"], 1)
        second = self.client.post("/api/events/clear-all/")
        self.assertEqual(second.status_code, status.HTTP_200_OK)

        other = User.objects.create(username="other", organization=self.other_org, is_superuser=True)
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post("/api/events/restore-archive/", {
            "archive_batch": first.data["archive_batch"],
        }).data["restored"], 0)

        self.client.force_authenticate(self.user)
        response = self.client.post("/api/events/restore-archive/", {"archive_batch": first.data["archive_batch"]})
        self.assertEqual(response.data["restored"], 2)
        listed = {row["id"] for row in self.client.get("/api/events/").data["results"]}
        self.assertEqual(listed, {self.mine.pk, self.acknowledged.pk})
        new.refresh_from_db()
        self.assertEqual(str(new.archive_batch), second.data["archive_batch"])
        audit = AuditLog.objects.get(organization=self.org, user=self.user, action="event.restore_archive")
        self.assertEqual(audit.target, first.data["archive_batch"])
        self.assertEqual(audit.detail["restored"], 2)
        self.assertEqual(self.client.post("/api/events/restore-archive/", {
            "archive_batch": first.data["archive_batch"],
        }).data["restored"], 0)

    def test_clear_for_a_superuser_stays_within_the_organization(self):
        self.user.is_superuser = True
        self.user.save(update_fields=["is_superuser"])
        res = self.client.post("/api/events/clear-all/")
        self.assertEqual(res.data["archived"], 2)
        self.assertEqual(self.client.get("/api/events/").data["count"], 1)
        self.theirs.refresh_from_db()
        self.assertIsNone(self.theirs.archive_batch)

    def test_bulk_archive_requires_event_ack_permission_and_an_organization(self):
        self.user.role.permissions = ["event.view"]
        self.user.role.save(update_fields=["permissions"])
        self.assertEqual(self.client.post("/api/events/clear-all/").status_code, 403)
        self.assertEqual(self.client.post("/api/events/restore-archive/").status_code, 403)
        orphan = User.objects.create(username="orphan", is_superuser=True)
        self.client.force_authenticate(orphan)
        self.assertEqual(self.client.post("/api/events/clear-all/").status_code, 403)
        self.assertEqual(self.client.post("/api/events/restore-archive/").status_code, 403)
