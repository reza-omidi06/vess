import os

from django.http import FileResponse, Http404, StreamingHttpResponse
from django.utils.dateparse import parse_datetime
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission
from apps.mediactl import client as media_client

from .models import ExportJob, Recording, RecordingSchedule
from .serializers import (
    ExportJobSerializer,
    RecordingScheduleSerializer,
    RecordingSerializer,
)


def _org_filter(request, qs, camera_path="camera__organization"):
    if request.user.is_superuser:
        return qs
    return qs.filter(**{camera_path: request.user.organization})


class RecordingScheduleViewSet(viewsets.ModelViewSet):
    serializer_class = RecordingScheduleSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "camera.manage"
    required_perm_read = "camera.view"
    filterset_fields = ["camera", "mode"]

    def get_queryset(self):
        return _org_filter(self.request, RecordingSchedule.objects.select_related("camera"))

    def perform_update(self, serializer):
        sched = serializer.save()
        # Reconfigure MediaMTX recording for the camera.
        media_client.sync_camera_path(
            sched.camera,
            record=sched.mode != "off",
            segment_seconds=sched.segment_seconds,
        )
        log_action(self.request, "schedule.update", sched.camera.name, mode=sched.mode)

    def perform_create(self, serializer):
        sched = serializer.save()
        media_client.sync_camera_path(
            sched.camera, record=sched.mode != "off", segment_seconds=sched.segment_seconds
        )


class RecordingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RecordingSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "playback.view"
    filterset_fields = ["camera", "has_motion", "status"]
    ordering_fields = ["start", "duration"]

    def get_queryset(self):
        qs = _org_filter(self.request, Recording.objects.select_related("camera"))
        # Time-range filtering for the playback timeline.
        params = self.request.query_params
        after = params.get("after")
        before = params.get("before")
        if after and (dt := parse_datetime(after)):
            qs = qs.filter(start__gte=dt)
        if before and (dt := parse_datetime(before)):
            qs = qs.filter(start__lte=dt)
        return qs

    @action(detail=False, methods=["get"])
    def timeline(self, request):
        """Compact list of segments for a camera + day (for the scrubber)."""
        qs = self.filter_queryset(self.get_queryset())
        data = [
            {
                "id": r.id,
                "start": r.start,
                "end": r.end,
                "duration": r.duration,
                "has_motion": r.has_motion,
            }
            for r in qs[:2000]
        ]
        return Response(data)

    @action(detail=True, methods=["get"])
    def stream(self, request, pk=None):
        """Stream a recording file with HTTP range support for playback."""
        rec = self.get_object()
        path = rec.file_path
        if not os.path.exists(path):
            raise Http404("فایل ضبط یافت نشد.")
        resp = FileResponse(open(path, "rb"), content_type="video/mp4")
        resp["Accept-Ranges"] = "bytes"
        return resp


class ExportJobViewSet(viewsets.ModelViewSet):
    serializer_class = ExportJobSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "playback.export"
    required_perm_read = "playback.view"

    def get_queryset(self):
        return _org_filter(self.request, ExportJob.objects.select_related("camera"))

    def perform_create(self, serializer):
        from .tasks import build_export

        job = serializer.save(requested_by=self.request.user, status=ExportJob.Status.PENDING)
        build_export.delay(job.id)
        log_action(self.request, "recording.export", job.camera.name)
