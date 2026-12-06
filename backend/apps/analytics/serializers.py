from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.events.notify import sms_available

from .models import AnalyticsRule, ObjectDetection, PlateRead, PlateWatchlist
from .rule_images import reference_cache_key

EDITABLE_RULE_KINDS = {"motion", "tripwire", "offline", "object_change", "alpr", "external"}


class ScheduleWindow(serializers.Serializer):
    day = serializers.IntegerField(min_value=0, max_value=6)
    start = serializers.RegexField(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end = serializers.RegexField(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    def validate(self, attrs):
        if attrs["start"] == attrs["end"]:
            raise serializers.ValidationError("زمان آغاز و پایان باید متفاوت باشند.")
        return attrs


class RuleActions(serializers.Serializer):
    in_app = serializers.BooleanField(default=True)
    sms = serializers.BooleanField(default=False)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    message = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs["sms"]:
            return {"sms": False, "in_app": attrs["in_app"]}
        if not self.context["request"].user.has_vms_perm("automation.manage"):
            raise serializers.ValidationError("ارسال پیامک به دسترسی مدیریت خودکارسازی نیاز دارد.")
        if not sms_available():
            raise serializers.ValidationError("سرویس پیامک در تنظیمات سرور آمادهٔ ارسال نیست.")

        phone = (attrs.get("phone") or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        phone = phone.replace(" ", "").replace("-", "")
        numbers = phone.removeprefix("+")
        if not 8 <= len(numbers) <= 15 or not numbers.isascii() or not numbers.isdigit():
            raise serializers.ValidationError({"phone": "شمارهٔ گیرندهٔ پیامک معتبر نیست."})
        attrs["phone"] = phone
        return attrs


class RuleOptions(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    brand = serializers.CharField(max_length=120, required=False, allow_blank=True)
    template = serializers.SlugField(max_length=80, required=False)
    custom = serializers.BooleanField(required=False)
    output_folder = serializers.CharField(max_length=160, required=False, allow_blank=True)
    save_snapshot = serializers.BooleanField(required=False)
    save_clip = serializers.BooleanField(required=False)
    clip_seconds = serializers.IntegerField(min_value=5, max_value=30, default=10)
    crop_snapshot = serializers.BooleanField(required=False)
    cooldown_seconds = serializers.IntegerField(min_value=5, max_value=3600, default=60)
    min_active_seconds = serializers.IntegerField(min_value=0, max_value=3600, required=False)
    severity = serializers.ChoiceField(choices=["info", "warning", "critical"], default="warning")
    schedule = ScheduleWindow(many=True, required=False, max_length=56)
    actions = RuleActions(required=False)


class CoordinateList(serializers.ListField):
    child = serializers.FloatField(min_value=0, max_value=1)

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        if any(not 0 <= value <= 1 for value in values):
            raise serializers.ValidationError("مختصات نامعتبر است.")
        return values


def validate_rectangle(region):
    x1, y1, x2, y2 = region
    if not (x2 - x1 >= 0.01 and y2 - y1 >= 0.01):
        raise serializers.ValidationError("محدوده باید دست‌کم یک درصد عرض و ارتفاع تصویر باشد.")
    return region


class MotionConfig(RuleOptions):
    region = CoordinateList(min_length=4, max_length=4, required=False)
    regions = serializers.ListField(child=CoordinateList(min_length=4, max_length=4),
                                    min_length=1, max_length=12, required=False)
    exclusions = serializers.ListField(child=CoordinateList(min_length=4, max_length=4),
                                       max_length=12, required=False)
    pixel_threshold = serializers.IntegerField(min_value=5, max_value=100, default=25)
    min_changed_percent = serializers.FloatField(min_value=0.1, max_value=100, default=5)

    def validate(self, attrs):
        if not (attrs.get("region") or attrs.get("regions")):
            raise serializers.ValidationError("حداقل یک محدوده انتخاب کنید.")
        for region in attrs.get("regions", []) + attrs.get("exclusions", []):
            validate_rectangle(region)
        if not 0.1 <= attrs["min_changed_percent"] <= 100:
            raise serializers.ValidationError("حداقل سطح تغییر نامعتبر است.")
        return attrs

    def validate_region(self, region):
        return validate_rectangle(region)


class ObjectChangeConfig(RuleOptions):
    region = CoordinateList(min_length=4, max_length=4)
    pixel_threshold = serializers.IntegerField(min_value=5, max_value=100, default=25)
    min_changed_percent = serializers.FloatField(min_value=1, max_value=100, default=25)
    min_active_seconds = serializers.IntegerField(min_value=5, max_value=3600, default=10)

    def validate_region(self, region):
        return validate_rectangle(region)


class IranianPlateConfig(RuleOptions):
    country = serializers.ChoiceField(choices=["ir"], default="ir")
    region = CoordinateList(min_length=4, max_length=4, required=False)
    min_confidence = serializers.FloatField(min_value=1, max_value=100, default=75)
    watchlist_only = serializers.BooleanField(default=False)

    def validate_region(self, region):
        return validate_rectangle(region)


class RuleReferenceCapture(serializers.Serializer):
    camera = serializers.IntegerField(min_value=1)


class TripwireConfig(RuleOptions):
    line = serializers.ListField(
        child=CoordinateList(min_length=2, max_length=2), min_length=2, max_length=2, required=False,
    )
    lines = serializers.ListField(
        child=serializers.ListField(child=CoordinateList(min_length=2, max_length=2), min_length=2, max_length=2),
        min_length=1, max_length=12, required=False,
    )
    direction = serializers.ChoiceField(choices=["both", "a-to-b", "b-to-a"], default="both")
    pixel_threshold = serializers.IntegerField(min_value=5, max_value=100, default=25)

    def validate_line(self, line):
        if sum((a - b) ** 2 for a, b in zip(*line)) < 0.0004:
            raise serializers.ValidationError("طول خط باید دست‌کم دو درصد اندازهٔ تصویر باشد.")
        return line

    def validate(self, attrs):
        lines = attrs.get("lines") or ([attrs["line"]] if "line" in attrs else [])
        if not lines:
            raise serializers.ValidationError({"lines": "یک خط یا بیشتر روی تصویر رسم کنید."})
        for line in lines:
            self.validate_line(line)
        return attrs


class AnalyticsRuleSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)
    interval_seconds = serializers.IntegerField(min_value=5, max_value=3600, default=15)
    reference_token = serializers.RegexField(r"^[0-9a-f]{32}$", required=False, write_only=True)
    reference_ready = serializers.SerializerMethodField()

    def get_reference_ready(self, rule):
        return rule.kind == "object_change" and bool(rule.object_reference)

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
        changing_kind = self.instance and kind != self.instance.kind
        if changing_kind and (self.instance.kind not in EDITABLE_RULE_KINDS or kind not in EDITABLE_RULE_KINDS):
            raise serializers.ValidationError({"kind": "نوع این قانون قابل تغییر نیست."})
        if changing_kind and config is None:
            raise serializers.ValidationError({"config": "تنظیمات نوع جدید قانون الزامی است."})
        if kind == "external" and attrs.get("enabled", getattr(self.instance, "enabled", True)):
            raise serializers.ValidationError({"enabled": "این الگو به اتصال دستگاه یا موتور تحلیل نیاز دارد."})
        if (not self.instance or changing_kind) and kind in {"object", "alpr", "fire", "smoke"} and (
            AnalyticsRule.objects.filter(camera_id=camera_id, kind=kind).exclude(pk=getattr(self.instance, "pk", None)).exists()
        ):
            raise serializers.ValidationError({"kind": "این نوع قانون برای دوربین ثبت شده است."})
        if config is not None:
            if not isinstance(config, dict):
                raise serializers.ValidationError({"config": "تنظیمات نامعتبر است."})
            if config.get("demo") and not settings.VMS_DEMO_MODE:
                raise serializers.ValidationError({"config": "حالت آزمایشی غیرفعال است."})
            if "output_folder" in config:
                from apps.recordings.storage import validate_rule_folder

                camera = attrs.get("camera") or self.instance.camera
                try:
                    config["output_folder"] = validate_rule_folder(
                        config["output_folder"], organization_id=camera.organization_id,
                    )
                except DjangoValidationError as exc:
                    raise serializers.ValidationError({"output_folder": exc.messages}) from exc
            config_type = None
            if kind == "motion" and (changing_kind or any(key in config for key in (
                "region", "regions", "template", "actions", "crop_snapshot",
            ))):
                config_type = MotionConfig
            elif kind == "tripwire" and (changing_kind or any(key in config for key in ("template", "name", "actions"))):
                config_type = TripwireConfig
            elif kind == "object_change":
                config_type = ObjectChangeConfig
            elif kind == "alpr" and (
                changing_kind or config.get("template") == "alpr"
                or (self.instance and self.instance.config.get("template") == "alpr")
            ):
                config_type = IranianPlateConfig
                config = {**config, "template": "alpr"}
            elif kind in {"offline", "external"}:
                config_type = RuleOptions
            if config_type:
                form = config_type(data=config, context=self.context)
                form.is_valid(raise_exception=True)
                attrs["config"] = form.validated_data
            elif "actions" in config:
                raise serializers.ValidationError({"actions": "این نوع قانون عملیات قابل تنظیم ندارد."})
        elif not self.instance and kind in {"offline", "external", "object_change"}:
            raise serializers.ValidationError({"config": "تنظیمات قانون الزامی است."})
        existing_config = self.instance.config if self.instance else {}
        effective_config = attrs.get("config", existing_config)
        enabled = attrs.get("enabled", getattr(self.instance, "enabled", True))
        if enabled and kind == "alpr" and effective_config.get("template") == "alpr":
            from .plates import iranian_ocr_available

            if not iranian_ocr_available():
                raise serializers.ValidationError({"enabled": "موتور تشخیص پلاک ایران در سرور آماده نیست."})
        if enabled and config is None and effective_config.get("actions", {}).get("sms"):
            if not self.context["request"].user.has_vms_perm("automation.manage"):
                raise serializers.ValidationError({"enabled": "فعال‌کردن ارسال پیامک به دسترسی مدیریت خودکارسازی نیاز دارد."})
        self._validate_reference(attrs, kind, camera_id)
        return attrs

    def _validate_reference(self, attrs, kind, camera_id):
        token = attrs.pop("reference_token", None)
        if kind != "object_change":
            if token:
                raise serializers.ValidationError({"reference_token": "تصویر مرجع برای این نوع قانون لازم نیست."})
            if self.instance and self.instance.kind == "object_change":
                attrs["object_reference"] = b""
            return
        if token:
            user_id = self.context["request"].user.pk
            reference = cache.get(reference_cache_key(user_id, camera_id, token))
            if not reference:
                raise serializers.ValidationError({"reference_token": "تصویر مرجع منقضی شده است. دوباره تصویر بگیرید."})
            attrs["object_reference"] = reference
            return
        if self.instance and self.instance.object_reference:
            config = attrs.get("config", self.instance.config)
            if config.get("region") == self.instance.config.get("region"):
                return
        raise serializers.ValidationError({"reference_token": "برای محدودهٔ شیء یک تصویر مرجع ثبت کنید."})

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
            "reference_token",
            "reference_ready",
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
    def validate_plate(self, value):
        from .plates import normalize_iranian_plate

        plate = normalize_iranian_plate(value)
        if not plate:
            raise serializers.ValidationError("پلاک را به شکل دو رقم، حرف، سه رقم و کد دورقمی وارد کنید.")
        organization = self.instance.organization if self.instance else self.context["request"].user.organization
        existing = PlateWatchlist.objects.filter(organization=organization, plate=plate)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if (existing if self.instance else existing.exclude(demo=True)).exists():
            raise serializers.ValidationError("این پلاک قبلاً ثبت شده است.")
        return plate

    def create(self, validated_data):
        sample = PlateWatchlist.objects.filter(
            organization=validated_data["organization"], plate=validated_data["plate"], demo=True,
        ).first()
        if sample:
            sample.demo = False
            return self.update(sample, validated_data)
        return super().create(validated_data)

    class Meta:
        model = PlateWatchlist
        fields = ["id", "plate", "reason", "active"]
