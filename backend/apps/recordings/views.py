import os

from django.http import FileResponse, Http404, StreamingHttpResponse
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.dateparse import parse_datetime
from rest_framework import viewsets
from rest_framework import status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Organization, log_action
from apps.accounts.permissions import HasVmsPermission
from apps.cameras.models import Camera

from .models import ExportJob, Recording, RecordingSchedule, StorageSettings
from .serializers import (
    ExportJobSerializer,
    RecordingScheduleSerializer,
    RecordingSerializer,
    StorageSettingsSerializer,
)
from .storage import (
    create_storage_folder,
    default_recording_folder,
    list_storage_folders,
    organization_storage_root,
    organization_storage_settings,
    recording_folder_display,
)


def _org_filter(request, qs, camera_path="camera__organization"):
    if request.user.is_superuser:
        return qs
    return qs.filter(**{camera_path: request.user.organization})


class StorageSettingsView(APIView):
    permission_classes = [HasVmsPermission]
    required_perm = "settings.manage"

    def get(self, request):
        return self._respond(request)

    def patch(self, request):
        with transaction.atomic():
            return self._respond(request, update=True)

    def _respond(self, request, *, update=False):
        requested_id = request.query_params.get("organization")
        organization = request.user.organization
        organizations = []
        if request.user.is_superuser:
            organizations = list(Organization.objects.order_by("name", "id").values("id", "name"))
            if requested_id is not None:
                organization = next((org for org in organizations if str(org["id"]) == requested_id), None)
                if organization is None:
                    raise Http404
            elif organization is None and organizations:
                organization = organizations[0]
        elif requested_id is not None and requested_id != str(request.user.organization_id):
            raise PermissionDenied()
        if organization is None:
            raise ValidationError({"detail": "ابتدا یک سازمان ایجاد کنید."})
        if isinstance(organization, Organization):
            organization = {"id": organization.pk, "name": organization.name}

        organization_id = organization["id"]
        if update:
            if request.user.is_superuser and "recording_folder" in request.data:
                list(Organization.objects.select_for_update().order_by("pk").values_list("pk", flat=True))
            else:
                Organization.objects.select_for_update().get(pk=organization_id)
        configuration = organization_storage_settings(organization_id)
        if update:
            serializer = StorageSettingsSerializer(
                configuration, data=request.data, partial=True, context={"allow_external_root": request.user.is_superuser},
            )
            serializer.is_valid(raise_exception=True)
            updates = dict(serializer.validated_data)
            if volume := getattr(serializer, "recording_volume", None):
                updates["recording_volumes"] = {**configuration.recording_volumes, **volume}
            old = configuration.recording_folder
            if "recording_folder" in updates and updates["recording_folder"] != old:
                from .tasks import apply_recording_folder

                updates["previous_recording_folders"] = list(dict.fromkeys(
                    [*configuration.previous_recording_folders, old] if old else configuration.previous_recording_folders,
                ))
                transaction.on_commit(lambda: apply_recording_folder.delay(organization_id), robust=True)
            configuration, _ = StorageSettings.objects.update_or_create(
                organization_id=organization_id, defaults=updates,
            )
            log_action(
                request, "storage.update", organization["name"],
                organization_id=organization_id, **serializer.validated_data,
            )

        default_folder = default_recording_folder(organization_id)
        return Response({
            **StorageSettingsSerializer(configuration).data,
            "storage_root": str(organization_storage_root(organization_id)),
            "default_recording_folder": default_folder,
            "default_recording_path": str(organization_storage_root(organization_id, default_folder[1:])),
            "active_recording_path": recording_folder_display(organization_id, configuration.recording_folder),
            "organization": organization,
            "organizations": organizations,
        })


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def storage_folders(request):
    user = request.user
    params = request.query_params
    organization_id = user.organization_id
    if params.get("camera"):
        if not user.has_vms_perm("analytics.manage"):
            raise PermissionDenied()
        camera_id = params["camera"]
        if not camera_id.isascii() or not camera_id.isdigit() or len(camera_id) > 18:
            raise ValidationError({"camera": "شناسهٔ دوربین معتبر نیست."})
        cameras = _org_filter(request, Camera.objects.operational(), "organization")
        camera = cameras.filter(pk=camera_id).first()
        if not camera:
            raise Http404
        organization_id = camera.organization_id
    else:
        if not user.has_vms_perm("settings.manage"):
            raise PermissionDenied()
        if requested := params.get("organization"):
            if not user.is_superuser and requested != str(organization_id):
                raise PermissionDenied()
            if not requested.isascii() or not requested.isdigit() or len(requested) > 18:
                raise ValidationError({"organization": "شناسهٔ سازمان معتبر نیست."})
            org = Organization.objects.filter(pk=requested).first()
            if not org:
                raise Http404
            organization_id = org.pk
    if organization_id is None:
        raise PermissionDenied()
    try:
        if request.method == "POST":
            entry = create_storage_folder(organization_id, request.data.get("path", ""), request.data.get("name"))
            return Response(entry, status=status.HTTP_201_CREATED)
        return Response(list_storage_folders(organization_id, params.get("path", "")))
    except FileExistsError:
        return Response({"name": "پوشه‌ای با این نام وجود دارد."}, status=status.HTTP_409_CONFLICT)
    except (OSError, DjangoValidationError) as exc:
        raise ValidationError({"path": "این پوشه قابل دسترسی نیست."}) from exc


class RecordingScheduleViewSet(viewsets.ModelViewSet):
    serializer_class = RecordingScheduleSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "camera.manage"
    required_perm_read = "camera.view"
    filterset_fields = ["camera", "mode"]

    def get_queryset(self):
        return _org_filter(self.request, RecordingSchedule.objects.select_related("camera").filter(
            camera__in=Camera.objects.operational(),
        ))

    def perform_update(self, serializer):
        sched = serializer.save()
        log_action(self.request, "schedule.update", sched.camera.name, mode=sched.mode)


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
