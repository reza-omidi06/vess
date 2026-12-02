from rest_framework import serializers

from .models import ExportJob, Recording, RecordingSchedule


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
