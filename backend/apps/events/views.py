from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import log_action
from apps.accounts.permissions import HasVmsPermission

from .models import AutomationRule, Bookmark, Event
from .serializers import (
    AutomationRuleSerializer,
    BookmarkSerializer,
    EventSerializer,
)
from .utils import broadcast_event


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    permission_classes = [HasVmsPermission]
    required_perm_read = "event.view"
    required_perm = "event.ack"
    filterset_fields = ["camera", "type", "severity", "acknowledged", "cleared"]
    ordering_fields = ["ts", "severity"]

    def get_queryset(self):
        qs = Event.objects.operational().select_related("camera", "ack_by")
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
        event.save()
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
