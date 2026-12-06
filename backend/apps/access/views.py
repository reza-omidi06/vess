from datetime import datetime, time, timedelta

from django.db import IntegrityError, models, transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission

from . import controller
from .attendance import MAX_RECORDS, import_records, read_csv
from .attendance_provider import AttendanceProviderError, fetch_provider_records
from .models import AccessEvent, AccessRule, AttendanceDevice, AttendanceLog, Cardholder, Credential, Door
from .serializers import (
    AccessEventSerializer,
    AccessRuleSerializer,
    AttendanceDeviceSerializer,
    AttendanceLogSerializer,
    AttendanceRecordSerializer,
    AttendanceReportFilter,
    CardholderSerializer,
    CredentialSerializer,
    DoorSerializer,
)


def _org(request, qs, path="organization"):
    if request.user.is_superuser:
        return qs
    return qs.filter(**{path: request.user.organization})


class DoorViewSet(viewsets.ModelViewSet):
    serializer_class = DoorSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "access.manage"
    required_perm_read = "access.view"
    filterset_fields = ["state"]

    def get_queryset(self):
        return _org(self.request, Door.objects.select_related("camera"))

    def perform_create(self, serializer):
        door = serializer.save(organization=self.request.user.organization)
        log_action(self.request, "door.create", door.name)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        """Momentarily unlock the door (video-verified manual override)."""
        door = self.get_object()
        if not request.user.has_vms_perm("access.manage"):
            return Response({"detail": "عدم دسترسی."}, status=403)
        ok = controller.unlock(door)
        AccessEvent.objects.create(
            organization=door.organization,
            door=door,
            decision="granted",
            reason="بازکردن دستی توسط اپراتور",
        )
        log_action(request, "door.unlock", door.name)
        return Response({"ok": ok})

    @action(detail=True, methods=["post"])
    def lock(self, request, pk=None):
        door = self.get_object()
        ok = controller.lock(door)
        return Response({"ok": ok})

    @action(detail=True, methods=["post"])
    def evaluate(self, request, pk=None):
        """
        Decide access for a presented credential at this door.
        Body: {value, kind}. Records an AccessEvent and unlocks if granted.
        Typically called by a reader/controller integration.
        """
        door = self.get_object()
        value = request.data.get("value", "")
        cred = (
            Credential.objects.filter(value=value, active=True, cardholder__active=True)
            .select_related("cardholder")
            .first()
        )
        decision, reason, cardholder = "denied", "اعتبارنامه نامعتبر", None
        if cred:
            cardholder = cred.cardholder
            rule = AccessRule.objects.filter(door=door, cardholder=cardholder).first()
            if rule and rule.allowed:
                decision, reason = "granted", "دسترسی مجاز"
            else:
                reason = "قانون دسترسی وجود ندارد"
        ev = AccessEvent.objects.create(
            organization=door.organization,
            door=door,
            cardholder=cardholder,
            credential_value=value,
            decision=decision,
            reason=reason,
        )
        if decision == "granted":
            controller.unlock(door)
        return Response(AccessEventSerializer(ev).data, status=status.HTTP_201_CREATED)


class CardholderViewSet(viewsets.ModelViewSet):
    serializer_class = CardholderSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "access.manage"
    required_perm_read = "access.view"
    search_fields = ["first_name", "last_name", "employee_id"]

    def get_queryset(self):
        return _org(self.request, Cardholder.objects.prefetch_related("credentials"))

    def perform_create(self, serializer):
        serializer.save(organization=self.request.user.organization)


class CredentialViewSet(viewsets.ModelViewSet):
    serializer_class = CredentialSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "access.manage"
    required_perm_read = "access.view"
    filterset_fields = ["cardholder", "kind"]

    def get_queryset(self):
        return _org(self.request, Credential.objects.all(), path="cardholder__organization")


class AccessRuleViewSet(viewsets.ModelViewSet):
    serializer_class = AccessRuleSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "access.manage"
    required_perm_read = "access.view"
    filterset_fields = ["door", "cardholder"]

    def get_queryset(self):
        return _org(self.request, AccessRule.objects.select_related("door", "cardholder"),
                    path="door__organization")


class AccessEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AccessEventSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "access.view"
    filterset_fields = ["door", "decision"]
    ordering_fields = ["ts"]

    def get_queryset(self):
        return _org(self.request, AccessEvent.objects.select_related("door", "cardholder"))


class AttendanceDeviceViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AttendanceDeviceSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "access.manage"
    required_perm_read = "access.view"
    pagination_class = None

    def get_queryset(self):
        devices = AttendanceDevice.objects.all()
        if self.action in {"update", "partial_update"}:
            devices = devices.select_for_update()
        return _org(self.request, devices)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def _save(self, serializer, action_code, **kwargs):
        try:
            with transaction.atomic():
                device = serializer.save(**kwargs)
                log_action(self.request, action_code, device.pk)
        except IntegrityError as exc:
            raise ValidationError({"ip_address": "این IP از قبل برای سازمان ثبت شده است."}) from exc

    def perform_create(self, serializer):
        org = self.request.user.organization
        if not org:
            raise PermissionDenied("برای ثبت دستگاه باید عضو یک سازمان باشید.")
        self._save(serializer, "attendance.device.create", organization=org)

    def perform_update(self, serializer):
        self._save(serializer, "attendance.device.update")

    def _active_device(self):
        device = self.get_object()
        if not device.enabled:
            raise ValidationError("دستگاه ثبت تردد غیرفعال است.")
        return device

    @action(detail=True, methods=["post"])
    def ingest(self, request, pk=None):
        device = self._active_device()
        upload = request.FILES.get("file")
        records = read_csv(upload) if upload is not None else request.data.get("records")
        serializer = AttendanceRecordSerializer(
            data=records, context={"device": device}, many=True, allow_empty=False, max_length=MAX_RECORDS,
        )
        serializer.is_valid(raise_exception=True)
        return self._import(device, serializer.validated_data, "attendance.ingest")

    def _provider_records(self, device):
        serializer = AttendanceRecordSerializer(
            data=fetch_provider_records(device), context={"device": device}, many=True, max_length=MAX_RECORDS,
        )
        if not serializer.is_valid():
            raise AttendanceProviderError("رکوردهای وب‌سرویس با قالب یا جهت تردد دستگاه مطابقت ندارند.")
        return serializer.validated_data

    @action(detail=True, methods=["post"], url_path="test-api")
    def test_api(self, request, pk=None):
        device = self._active_device()
        records = self._provider_records(device)
        return Response({"records": len(records)})

    @action(detail=True, methods=["post"], url_path="import-api")
    def import_api(self, request, pk=None):
        device = self._active_device()
        return self._import(device, self._provider_records(device), "attendance.api.import")

    def _import(self, device, records, action_code):
        result = import_records(device, records)
        log_action(self.request, action_code, device.pk, **result)
        return Response(result)


class AttendanceLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AttendanceLogSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "access.view"
    filter_backends = []

    def get_queryset(self):
        return _org(
            self.request, AttendanceLog.objects.select_related("device"), path="device__organization"
        )

    def list(self, request, *args, **kwargs):
        filters = AttendanceReportFilter(data=request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        local_zone = timezone.get_default_timezone()
        start = datetime.combine(values["date_from"], time.min, local_zone)
        stop = datetime.combine(values["date_to"] + timedelta(days=1), time.min, local_zone)
        logs = self.get_queryset().filter(occurred_at__gte=start, occurred_at__lt=stop)
        if "device" in values:
            logs = logs.filter(device_id=values["device"])
        entry = models.Q(direction=AttendanceLog.Direction.IN)
        exit_ = models.Q(direction=AttendanceLog.Direction.OUT)
        totals = logs.aggregate(
            entries=models.Count("id", filter=entry), exits=models.Count("id", filter=exit_),
            people_in=models.Count("person_code", distinct=True, filter=entry),
            people_out=models.Count("person_code", distinct=True, filter=exit_),
        )
        if "direction" in values:
            logs = logs.filter(direction=values["direction"])
        page = self.paginate_queryset(logs)
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data["totals"] = totals
        return response
