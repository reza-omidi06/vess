from pathlib import Path

from django.core.exceptions import ValidationError
from rest_framework import serializers

from .models import ExportJob, Recording, RecordingSchedule, StorageSettings
from .storage import register_recording_volume, validate_rule_folder


class StorageSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = StorageSettings
        fields = ["export_folder", "snapshot_folder", "rule_folder", "recording_folder"]

    def validate_export_folder(self, value):
        return self._validate_folder(value)

    def validate_snapshot_folder(self, value):
        return self._validate_folder(value)

    def validate_rule_folder(self, value):
        return self._validate_folder(value)

    def validate_recording_folder(self, value):
        try:
            return validate_rule_folder(value, organization_id=self.instance.organization_id)
        except ValidationError as exc:
            if not self.context.get("allow_external_root") or not Path(value).is_absolute():
                raise serializers.ValidationError(exc.messages) from exc
            try:
                alias, path = register_recording_volume(self.instance.organization_id, value)
            except ValidationError as error:
                raise serializers.ValidationError(error.messages) from error
            self.recording_volume = {alias: path}
            return f"@{alias}"

    def _validate_folder(self, value):
        try:
            return validate_rule_folder(value, organization_id=self.instance.organization_id)
        except ValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


class RecordingScheduleSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    def validate_camera(self, camera):
        request = self.context.get("request")
        if request and not request.user.is_superuser and camera.organization_id != request.user.organization_id:
            raise serializers.ValidationError("دوربین خارج از سازمان شماست.")
        if self.instance and camera.pk != self.instance.camera_id:
            raise serializers.ValidationError("دوربین زمان‌بندی قابل تغییر نیست.")
        return camera

    class Meta:
        model = RecordingSchedule
        fields = [
            "id",
            "camera",
            "camera_name",
            "mode",
            "weekly",
            "retention_days",
            "segment_seconds",
            "pre_event_seconds",
            "post_event_seconds",
        ]


class RecordingSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)
    stream_url = serializers.SerializerMethodField()

    class Meta:
        model = Recording
        fields = [
            "id",
            "camera",
            "camera_name",
            "start",
            "end",
            "duration",
            "size",
            "status",
            "has_motion",
            "stream_url",
        ]

    def get_stream_url(self, obj):
        # Served by the playback endpoint (streams the file with range support).
        return f"/api/recordings/{obj.id}/stream"


class ExportJobSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    def validate_camera(self, camera):
        user = self.context["request"].user
        if not user.is_superuser and camera.organization_id != user.organization_id:
            raise serializers.ValidationError("دوربین خارج از سازمان شماست.")
        if self.instance and camera.pk != self.instance.camera_id:
            raise serializers.ValidationError("دوربین خروجی قابل تغییر نیست.")
        return camera

    class Meta:
        model = ExportJob
        fields = [
            "id",
            "camera",
            "camera_name",
            "start",
            "end",
            "status",
            "output_file",
            "note",
            "created_at",
        ]
        read_only_fields = ["status", "output_file", "created_at"]
