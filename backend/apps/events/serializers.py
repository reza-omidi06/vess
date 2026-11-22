from rest_framework import serializers

from .models import AutomationRule, Bookmark, Event


class EventSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)
    ack_by_name = serializers.CharField(source="ack_by.username", read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "camera",
            "camera_name",
            "type",
            "severity",
            "details",
            "snapshot",
            "ts",
            "acknowledged",
            "ack_by",
            "ack_by_name",
            "ack_at",
            "cleared",
        ]
        read_only_fields = ["ts", "ack_by", "ack_at"]


class AutomationRuleSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    class Meta:
        model = AutomationRule
        fields = [
            "id",
            "name",
            "enabled",
            "event_type",
            "min_severity",
            "camera",
            "camera_name",
            "action",
            "params",
            "last_run",
            "run_count",
        ]
        read_only_fields = ["last_run", "run_count"]


class BookmarkSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    class Meta:
        model = Bookmark
        fields = ["id", "camera", "camera_name", "start", "end", "note", "created_at"]
        read_only_fields = ["created_at"]
