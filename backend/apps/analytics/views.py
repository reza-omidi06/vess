from base64 import b64encode

from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.permissions import HasVmsPermission
from apps.cameras.models import Camera
from apps.events.notify import sms_available
from apps.mediactl import client as media_client, ffmpeg

from .models import AnalyticsRule, ObjectDetection, PlateRead, PlateWatchlist
from .rule_images import capture_reference
from .serializers import (
    AnalyticsRuleSerializer,
    ObjectDetectionSerializer,
    PlateReadSerializer,
    PlateWatchlistSerializer,
    RuleReferenceCapture,
)


def _org(request, qs):
    if request.user.is_superuser:
        return qs
    return qs.filter(organization=request.user.organization)


class AnalyticsRuleViewSet(viewsets.ModelViewSet):
    serializer_class = AnalyticsRuleSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "analytics.manage"
    filterset_fields = ["camera", "kind", "enabled"]
    pagination_class = None

    @property
    def required_perm_read(self):
        return "analytics.manage" if self.request.user.has_vms_perm("analytics.manage") else "analytics.view"

    def get_queryset(self):
        return _org(self.request, AnalyticsRule.objects.filter(
            camera__in=Camera.objects.operational(),
        ).select_related("camera"))

    def perform_create(self, serializer):
        serializer.save(organization=serializer.validated_data["camera"].organization)

    def perform_update(self, serializer):
        from .rule_runtime import reset_incident

        rule = serializer.save()
        reset_incident(rule.pk, clear_cooldown=True)

    @action(detail=False, methods=["get"], url_path="notification-options")
    def notification_options(self, request):
        from .plates import iranian_ocr_available

        return Response({
            "sms_available": bool(request.user.has_vms_perm("automation.manage") and sms_available()),
            "plate_available": iranian_ocr_available(),
        })

    @action(detail=False, methods=["post"], serializer_class=RuleReferenceCapture)
    def reference(self, request):
        if not request.user.has_vms_perm("camera.view"):
            raise PermissionDenied("برای ثبت تصویر مرجع، دسترسی مشاهدهٔ دوربین لازم است.")
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        camera = _org(request, Camera.objects.operational()).filter(
            pk=form.validated_data["camera"], enabled=True,
        ).first()
        if not camera:
            return Response({"detail": "دوربین فعال یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        jpeg = ffmpeg.grab_snapshot(media_client.playback_urls(camera)["rtsp"])
        if not jpeg:
            return Response({"detail": "دریافت تصویر مرجع از دوربین ناموفق بود."}, status=status.HTTP_502_BAD_GATEWAY)
        try:
            token, preview = capture_reference(request.user.pk, camera.pk, jpeg)
        except (OSError, ValueError):
            return Response({"detail": "تصویر مرجع دوربین قابل خواندن نیست."}, status=status.HTTP_502_BAD_GATEWAY)
        response = Response({"reference_token": token, "image": f"data:image/jpeg;base64,{b64encode(preview).decode('ascii')}"})
        response["Cache-Control"] = "no-store"
        return response

    @action(detail=True, methods=["post"])
    def run_now(self, request, pk=None):
        """Trigger this rule's worker immediately (for testing)."""
        from . import tasks

        rule = tasks._active_rules().filter(pk=self.get_object().pk).first()
        if not rule:
            return Response({"detail": "قانون یا دوربین غیرفعال است."}, status=400)
        return Response({"queued": tasks.dispatch_rule(rule)})


class PlateReadViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PlateReadSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "analytics.view"
    filterset_fields = ["camera", "watchlist_hit"]
    search_fields = ["plate"]
    ordering_fields = ["ts", "confidence"]

    def get_queryset(self):
        return _org(self.request, PlateRead.objects.operational().select_related("camera"))


class ObjectDetectionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ObjectDetectionSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "analytics.view"
    filterset_fields = ["camera", "label"]
    ordering_fields = ["ts", "confidence"]

    def get_queryset(self):
        return _org(self.request, ObjectDetection.objects.operational().select_related("camera"))


@api_view(["GET"])
@permission_classes([HasVmsPermission])
def motion_heatmap(request):
    """Summed motion heatmap grid for ?camera=<id>&days=<n> (default 7)."""
    from apps.cameras.models import Camera

    from . import heatmap as hm

    if not request.user.has_vms_perm("analytics.view"):
        return Response({"detail": "عدم دسترسی."}, status=403)
    cam_qs = Camera.objects.operational()
    if not request.user.is_superuser:
        cam_qs = cam_qs.filter(organization=request.user.organization)
    camera = cam_qs.filter(id=request.query_params.get("camera")).first()
    if not camera:
        return Response({"detail": "دوربین یافت نشد."}, status=404)
    days = min(int(request.query_params.get("days", 7)), 90)
    return Response(hm.summarize(camera, days=days))


class PlateWatchlistViewSet(viewsets.ModelViewSet):
    serializer_class = PlateWatchlistSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "analytics.manage"
    required_perm_read = "analytics.view"
    search_fields = ["plate"]

    def get_queryset(self):
        return _org(self.request, PlateWatchlist.objects.operational())

    def perform_create(self, serializer):
        serializer.save(organization=self.request.user.organization)
