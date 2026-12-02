from django.conf import settings
from rest_framework import serializers

from .models import AnalyticsRule, ObjectDetection, PlateRead, PlateWatchlist


class MotionConfig(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    region = serializers.ListField(
        child=serializers.FloatField(min_value=0, max_value=1), min_length=4, max_length=4,
    )
    pixel_threshold = serializers.IntegerField(min_value=5, max_value=100, default=25)
    min_changed_percent = serializers.FloatField(min_value=0.1, max_value=100, default=5)
    cooldown_seconds = serializers.IntegerField(min_value=5, max_value=3600, default=60)
    severity = serializers.ChoiceField(choices=["info", "warning", "critical"], default="warning")

    def validate_region(self, region):
        x1, y1, x2, y2 = region
        if not (x2 - x1 >= 0.01 and y2 - y1 >= 0.01):
            raise serializers.ValidationError("محدوده باید دست‌کم یک درصد عرض و ارتفاع تصویر باشد.")
        return region


class AnalyticsRuleSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)
    interval_seconds = serializers.IntegerField(min_value=5, max_value=3600, default=15)

    def validate_camera(self, camera):
        request = self.context["request"]
        if not request.user.is_superuser and camera.organization_id != request.user.organization_id:
            raise serializers.ValidationError("دوربین خارج از سازمان شماست.")
        if self.instance and self.instance.camera_id != camera.pk:
            raise serializers.ValidationError("دوربین قانون قابل تغییر نیست.")
        return camera

    def validate(self, attrs):
        config = attrs.get("config")
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        camera_id = attrs["camera"].pk if "camera" in attrs else self.instance.camera_id
        if self.instance and kind != self.instance.kind:
            raise serializers.ValidationError({"kind": "نوع قانون قابل تغییر نیست."})
        if not self.instance and kind != "motion" and AnalyticsRule.objects.filter(
            camera_id=camera_id, kind=kind,
        ).exists():
            raise serializers.ValidationError({"kind": "این نوع قانون برای دوربین ثبت شده است."})
        if config is not None:
            if not isinstance(config, dict):
                raise serializers.ValidationError({"config": "تنظیمات نامعتبر است."})
            if config.get("demo") and not settings.VMS_DEMO_MODE:
                raise serializers.ValidationError({"config": "حالت آزمایشی غیرفعال است."})
            if kind == "motion" and "region" in config:
                motion = MotionConfig(data=config)
                motion.is_valid(raise_exception=True)
                attrs["config"] = motion.validated_data
        return attrs

    class Meta:
        model = AnalyticsRule
        fields = [
            "id",
            "camera",
            "camera_name",
            "kind",
            "enabled",
            "config",
            "interval_seconds",
        ]
        validators = []


class PlateReadSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    class Meta:
        model = PlateRead
        fields = [
            "id",
            "camera",
            "camera_name",
            "plate",
            "confidence",
            "country",
            "snapshot",
            "watchlist_hit",
            "ts",
        ]


class ObjectDetectionSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    class Meta:
        model = ObjectDetection
        fields = [
            "id",
            "camera",
            "camera_name",
            "label",
            "confidence",
            "bbox",
            "snapshot",
            "ts",
        ]


class PlateWatchlistSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlateWatchlist
        fields = ["id", "plate", "reason", "active"]
