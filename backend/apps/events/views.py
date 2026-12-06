from uuid import uuid4

from django.db import transaction
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission

from .models import AutomationRule, Bookmark, Event
from .serializers import (
    AutomationRuleSerializer,
    BookmarkSerializer,
    EventSerializer,
    RestoreEventArchiveSerializer,
)
from .utils import broadcast_event, broadcast_events_changed


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "event.view"
    required_perm = "event.ack"
    filterset_fields = ["camera", "type", "severity", "acknowledged", "cleared"]
    ordering_fields = ["ts", "severity"]

    def get_queryset(self):
        qs = Event.objects.operational().active().select_related("camera", "ack_by")
        user = self.request.user
        if not user.is_superuser:
            qs = qs.filter(organization=user.organization)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        event = serializer.save(
            organization=user.organization, type="manual"
        )
        broadcast_event(event)

    @action(detail=True, methods=["get"])
    def photo(self, request, pk=None):
        event = self.get_object()
        if not event.snapshot:
            raise Http404
        try:
            image = event.snapshot.open("rb")
        except OSError as exc:
            raise Http404 from exc
        response = FileResponse(image, content_type="image/jpeg", filename=f"event_{event.pk}.jpg")
        response["Cache-Control"] = "private, no-store"
        return response

    @action(detail=True, methods=["get"])
    def clip(self, request, pk=None):
        from apps.recordings.storage import rule_event_clip_path

        event = self.get_object()
        if event.clip_status != Event.ClipStatus.READY or not event.clip_folder:
            raise Http404
        try:
            path = rule_event_clip_path(event)
            clip = path.open("rb")
        except (OSError, ValidationError) as exc:
            raise Http404 from exc
        response = FileResponse(clip, content_type="video/mp4", as_attachment=True, filename=path.name)
        response["Cache-Control"] = "private, no-store"
        return response

    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        event = self.get_object()
        event.acknowledged = True
        event.ack_by = request.user
        event.ack_at = timezone.now()
        event.save(update_fields=["acknowledged", "ack_by", "ack_at"])
        broadcast_event(event)
        log_action(request, "event.ack", event.id)
        return Response(EventSerializer(event).data)

    @action(detail=True, methods=["post"])
    def clear(self, request, pk=None):
        event = self.get_object()
        event.cleared = True
        if not event.acknowledged:
            event.acknowledged = True
            event.ack_by = request.user
            event.ack_at = timezone.now()
        event.save(update_fields=["cleared", "acknowledged", "ack_by", "ack_at"])
        broadcast_event(event)
        log_action(request, "event.clear", event.id)
        return Response(EventSerializer(event).data)

    @action(detail=False, methods=["post"])
    def acknowledge_all(self, request):
        qs = self.get_queryset().filter(acknowledged=False)
        count = qs.update(
            acknowledged=True, ack_by=request.user, ack_at=timezone.now()
        )
        log_action(request, "event.ack_all", count)
        return Response({"acknowledged": count})

    def _organization_events(self):
        org_id = self.request.user.organization_id
        if org_id is None:
            raise PermissionDenied("برای مدیریت بایگانی رویدادها باید عضو یک سازمان باشید.")
        return Event.objects.filter(organization_id=org_id)

    @action(detail=False, methods=["post"], url_path="clear-all")
    @transaction.atomic
    def clear_all(self, request):
        events = self._organization_events().operational().active()
        batch = uuid4()
        count = events.update(archive_batch=batch)
        if count:
            log_action(request, "event.clear_all", batch, archived=count)
            org_id = request.user.organization_id
            transaction.on_commit(lambda: broadcast_events_changed(org_id), robust=True)
        return Response({"archived": count, "archive_batch": str(batch) if count else None})

    @action(detail=False, methods=["post"], url_path="restore-archive", serializer_class=RestoreEventArchiveSerializer)
    @transaction.atomic
    def restore_archive(self, request):
        events = self._organization_events()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        batch = serializer.validated_data["archive_batch"]
        count = events.filter(archive_batch=batch).update(archive_batch=None)
        if count:
            log_action(request, "event.restore_archive", batch, restored=count)
            org_id = request.user.organization_id
            transaction.on_commit(lambda: broadcast_events_changed(org_id), robust=True)
        return Response({"restored": count})


class AutomationRuleViewSet(viewsets.ModelViewSet):
    serializer_class = AutomationRuleSerializer
    permission_classes = [HasVmsPermission]
    required_perm = "automation.manage"
    required_perm_read = "automation.manage"
    filterset_fields = ["enabled", "action", "event_type"]

    def get_queryset(self):
        qs = AutomationRule.objects.select_related("camera")
        user = self.request.user
        if not user.is_superuser:
            qs = qs.filter(organization=user.organization)
        return qs

    def perform_create(self, serializer):
        rule = serializer.save(organization=self.request.user.organization)
        log_action(self.request, "automation.create", rule.name)

    def perform_update(self, serializer):
        rule = serializer.save()
        log_action(self.request, "automation.update", rule.name)

    def perform_destroy(self, instance):
        log_action(self.request, "automation.delete", instance.name)
        instance.delete()


class BookmarkViewSet(viewsets.ModelViewSet):
    serializer_class = BookmarkSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "playback.view"
    required_perm = "playback.view"
    filterset_fields = ["camera"]

    def get_queryset(self):
        qs = Bookmark.objects.select_related("camera")
        user = self.request.user
        if not user.is_superuser:
            qs = qs.filter(camera__organization=user.organization)
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
