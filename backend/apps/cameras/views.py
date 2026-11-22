from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission, OrgScopedQuerysetMixin
from apps.mediactl import client as media_client
from apps.mediactl import ffmpeg

from . import onvif
from .models import Camera, CameraGroup, PtzPreset
from .serializers import CameraGroupSerializer, CameraSerializer, PtzPresetSerializer


class CameraViewSet(OrgScopedQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = CameraSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "camera.manage"
    required_perm_read = "camera.view"
    queryset = Camera.objects.all().prefetch_related("stream_profiles", "ptz_presets")
    search_fields = ["name", "location", "manufacturer", "model"]
    filterset_fields = ["status", "enabled"]

    def perform_create(self, serializer):
        camera = serializer.save()
        media_client.sync_camera_path(camera, record=camera.is_recording)
        log_action(self.request, "camera.create", camera.name)

    def perform_update(self, serializer):
        camera = serializer.save()
        media_client.sync_camera_path(camera, record=camera.is_recording)
        log_action(self.request, "camera.update", camera.name)

    def perform_destroy(self, instance):
        media_client.remove_camera_path(instance)
        log_action(self.request, "camera.delete", instance.name)
        instance.delete()

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Probe connectivity to the camera's RTSP source."""
        camera = self.get_object()
        url = media_client.build_source_url(camera)
        ok = ffmpeg.probe_connectivity(url)
        return Response({"reachable": ok, "source": _mask(url)})

    @action(detail=True, methods=["get"])
    def snapshot(self, request, pk=None):
        """Return a fresh JPEG snapshot from the camera."""
        camera = self.get_object()
        url = media_client.build_source_url(camera)
        data = ffmpeg.grab_snapshot(url)
        if not data:
            return Response(
                {"detail": "دریافت تصویر ناموفق بود."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        from django.http import HttpResponse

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
    devices = onvif.discover(timeout=int(request.data.get("timeout", 4)))
    return Response({"devices": devices})


@api_view(["POST"])
@permission_classes([HasVmsPermission])
def onvif_probe(request):
    """Given host/port/creds, fetch device info + RTSP URI via ONVIF."""
    if not request.user.has_vms_perm("camera.manage"):
        return Response({"detail": "عدم دسترسی."}, status=403)
    host = request.data.get("host")
    port = int(request.data.get("port", 80))
    user = request.data.get("username", "")
    pwd = request.data.get("password", "")
    info = onvif.get_device_info(host, port, user, pwd)
    uri = onvif.get_stream_uri(host, port, user, pwd)
    return Response({"info": info, "rtsp_url": uri})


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
