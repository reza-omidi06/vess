import logging
from ipaddress import ip_address
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError as RequestValidationError
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission, OrgScopedQuerysetMixin
from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg
from apps.recordings.models import RecordingSchedule
from apps.recordings.storage import persist_camera_snapshot
from apps.recordings.tasks import apply_recording_folder, provision_camera_folder

from . import device_info, discovery, onvif
from .models import Camera, CameraGroup, PtzPreset
from .serializers import (
    CameraGroupSerializer, CameraSerializer, DiscoveryRequest, OnvifProbeRequest,
    PtzPresetSerializer, RecordingRequest, StreamProbeRequest, stream_host,
)

logger = logging.getLogger(__name__)


class CameraViewSet(OrgScopedQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = CameraSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "camera.manage"
    required_perm_read = "camera.view"
    queryset = Camera.objects.select_related("schedule", "organization").prefetch_related(
        "stream_profiles", "ptz_presets",
    )
    search_fields = ["name", "location", "manufacturer", "model"]
    filterset_fields = ["status", "enabled"]

    def get_queryset(self):
        return super().get_queryset().operational()

    @action(detail=False, methods=["post"])
    def discover(self, request):
        payload = DiscoveryRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        organization = request.user.organization
        return Response(discovery.discover_devices(
            payload.validated_data["timeout"], organization_slug=organization.slug if organization else None,
        ))

    def perform_create(self, serializer):
        camera = serializer.save()
        provision_camera_folder(camera)
        media_client.sync_camera_path(camera, record=camera.is_recording)
        log_action(self.request, "camera.create", camera.name)

    def perform_update(self, serializer):
        previous_channel = serializer.instance.nvr_channel
        camera = serializer.save()
        schedule = getattr(camera, "schedule", None)
        media_client.sync_camera_path(
            camera, record=camera.is_recording,
            segment_seconds=schedule.segment_seconds if schedule else 60,
        )
        if previous_channel != camera.nvr_channel:
            self._resync_recording_folders(camera.organization_id)
        log_action(self.request, "camera.update", camera.name)

    def perform_destroy(self, instance):
        media_client.remove_camera_path(instance)
        log_action(self.request, "camera.delete", instance.name)
        instance.delete()
        if instance.nvr_channel:
            self._resync_recording_folders(instance.organization_id)

    @action(detail=True, methods=["post"])
    def identify(self, request, pk=None):
        camera = self.get_object()
        fields = device_info.detect(camera, device_info.recorder_channels(), refresh=True)
        updated = Camera.objects.filter(pk=camera.pk, updated_at=camera.updated_at).update(**fields)
        if updated and fields.get("nvr_channel", camera.nvr_channel) != camera.nvr_channel:
            self._resync_recording_folders(camera.organization_id)
        camera.refresh_from_db()
        return Response(self.get_serializer(camera).data)

    @staticmethod
    def _resync_recording_folders(organization_id):
        transaction.on_commit(lambda: apply_recording_folder.delay(organization_id), robust=True)

    @action(detail=True, methods=["post"])
    def recording(self, request, pk=None):
        payload = RecordingRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        enable = payload.validated_data["enabled"]
        camera_id = self.get_object().pk
        with transaction.atomic():
            # Take the write lock before touching the media server, including on SQLite.
            if not Camera.objects.filter(pk=camera_id).update(enabled=F("enabled")):
                return Response(status=404)
            camera = Camera.objects.get(pk=camera_id)
            if enable and not camera.enabled:
                return Response({"detail": "ابتدا دوربین را فعال کنید."}, status=400)
            schedule = getattr(camera, "schedule", None)
            if not media_client.sync_camera_path(
                camera, record=enable, segment_seconds=schedule.segment_seconds if schedule else 60,
            ):
                transaction.set_rollback(True)
                return Response({"detail": "اعمال تنظیم ضبط در سرور تصویر ناموفق بود."}, status=502)
            if schedule:
                mode = RecordingSchedule.Mode.CONTINUOUS if enable else RecordingSchedule.Mode.OFF
                RecordingSchedule.objects.filter(pk=schedule.pk).update(mode=mode)
            elif enable:
                # The media path has already been updated, so skip the save signal.
                RecordingSchedule.objects.bulk_create([
                    RecordingSchedule(camera=camera, mode=RecordingSchedule.Mode.CONTINUOUS),
                ])
            log_action(request, "camera.recording", camera.name, enabled=enable)
        camera.refresh_from_db()
        return Response(self.get_serializer(camera).data)

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Probe connectivity to the camera's RTSP source."""
        camera = self.get_object()
        url = media_client.build_source_url(camera)
        ok = ffmpeg.probe_connectivity(url, transport=camera.rtsp_transport)
        return Response({"reachable": ok, "source": _mask(url)})

    @action(detail=False, methods=["post"], url_path="test-connection")
    def test_connection(self, request):
        payload = StreamProbeRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        values = dict(payload.validated_data)
        camera_id = values.pop("camera", None)
        transport = values.pop("transport")
        existing = self.get_queryset().filter(pk=camera_id).first() if camera_id else None
        draft = Camera(**values)
        target = urlsplit(media_client.build_source_url(draft)).hostname
        saved_target = urlsplit(media_client.build_source_url(existing)).hostname if existing else None
        _check_probe_target(target, saved_target)
        if not draft.password and existing and target == saved_target and draft.username == existing.username:
            draft.password = existing.password
        return Response({"reachable": ffmpeg.probe_connectivity(media_client.build_source_url(draft), transport=transport)})

    @action(detail=True, methods=["get", "post"], required_perm="camera.view")
    def snapshot(self, request, pk=None):
        """Return a fresh JPEG. An explicit capture also saves a server copy."""
        camera = self.get_object()
        url = media_client.playback_urls(camera)["rtsp"]
        data = ffmpeg.grab_snapshot(url)
        if not data:
            return Response(
                {"detail": "دریافت تصویر ناموفق بود."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        if request.method == "POST":
            try:
                persist_camera_snapshot(camera, data)
            except (OSError, ValidationError) as exc:
                logger.warning("Snapshot storage failed for camera %s: %s", camera.pk, exc)
                return Response(
                    {"detail": "ذخیرهٔ تصویر ناموفق بود."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

        return HttpResponse(data, content_type="image/jpeg")

    @action(detail=True, methods=["post"])
    def ptz(self, request, pk=None):
        """
        PTZ control. Body: {action: move|stop|preset, pan, tilt, zoom, token}.
        Requires ptz.control permission.
        """
        camera = self.get_object()
        if not request.user.has_vms_perm("ptz.control"):
            return Response({"detail": "عدم دسترسی PTZ."}, status=403)
        act = request.data.get("action", "move")
        if act == "stop":
            ok = onvif.ptz_stop(camera)
        elif act == "preset":
            ok = onvif.ptz_goto_preset(camera, request.data.get("token", ""))
        else:
            ok = onvif.ptz_move(
                camera,
                pan=float(request.data.get("pan", 0)),
                tilt=float(request.data.get("tilt", 0)),
                zoom=float(request.data.get("zoom", 0)),
            )
        return Response({"ok": ok})

    @action(detail=True, methods=["get", "post"], url_path="ptz-presets")
    def ptz_presets(self, request, pk=None):
        camera = self.get_object()
        if request.method == "POST":
            ser = PtzPresetSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            ser.save(camera=camera)
            return Response(ser.data, status=201)
        return Response(PtzPresetSerializer(camera.ptz_presets.all(), many=True).data)


@api_view(["POST"])
@permission_classes([HasVmsPermission])
def onvif_discover(request):
    """Scan the local network for ONVIF devices."""
    if not request.user.has_vms_perm("camera.manage"):
        return Response({"detail": "عدم دسترسی."}, status=403)
    payload = DiscoveryRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    try:
        devices = onvif.discover(payload.validated_data["timeout"])
    except OSError:
        devices = []
    return Response({"devices": devices})


@api_view(["POST"])
@permission_classes([HasVmsPermission])
def onvif_probe(request):
    """Given host/port/creds, fetch device info + RTSP URI via ONVIF."""
    if not request.user.has_vms_perm("camera.manage"):
        return Response({"detail": "عدم دسترسی."}, status=403)
    payload = OnvifProbeRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    values = dict(payload.validated_data)
    camera_id = values.pop("camera", None)
    cameras = Camera.objects.operational()
    if not request.user.is_superuser:
        cameras = cameras.filter(organization=request.user.organization)
    camera = cameras.filter(pk=camera_id).first() if camera_id else None
    saved_host = (camera.onvif_host.lower().strip("[]") or stream_host(camera.rtsp_url, camera.host)) if camera else None
    probe_host = values["host"].lower().strip("[]")
    _check_probe_target(probe_host, saved_host)
    if (camera and not values["password"] and probe_host == saved_host
            and values["port"] == camera.onvif_port and values["username"] == camera.username):
        values["password"] = camera.password
    return Response(onvif.probe_device(**values))


class CameraGroupViewSet(OrgScopedQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = CameraGroupSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "camera.manage"
    required_perm_read = "camera.view"
    queryset = CameraGroup.objects.all().prefetch_related("cameras")


def _mask(url):
    """Hide credentials in an RTSP URL for display."""
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        return f"{scheme}://***@{rest.split('@', 1)[1]}"
    return url


def _check_probe_target(target, saved_target):
    if target and target == saved_target:
        return
    try:
        address = ip_address((target or "").strip("[]"))
        if address.is_private and not (address.is_loopback or address.is_link_local
                                       or address.is_unspecified or address.is_multicast or address.is_reserved):
            return
    except ValueError:
        pass
    raise RequestValidationError({"host": "برای آزمایش دستگاه جدید، نشانی IP شبکهٔ محلی را وارد کنید."})
