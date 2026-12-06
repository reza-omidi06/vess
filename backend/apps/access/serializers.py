from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .attendance_provider import approved_endpoint, encrypt_token
from .models import AccessEvent, AccessRule, AttendanceDevice, AttendanceLog, Cardholder, Credential, Door


class DoorSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.name", read_only=True)

    class Meta:
        model = Door
        fields = [
            "id",
            "name",
            "location",
            "controller_url",
            "relay",
            "unlock_seconds",
            "state",
            "camera",
            "camera_name",
            "created_at",
        ]
        read_only_fields = ["state", "created_at"]


class CredentialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Credential
        fields = ["id", "cardholder", "kind", "value", "active"]


class CardholderSerializer(serializers.ModelSerializer):
    credentials = CredentialSerializer(many=True, read_only=True)
    is_valid_now = serializers.BooleanField(read_only=True)

    class Meta:
        model = Cardholder
        fields = [
            "id",
            "first_name",
            "last_name",
            "employee_id",
            "kind",
            "valid_from",
            "valid_until",
            "host",
            "active",
            "is_valid_now",
            "photo",
            "credentials",
        ]


class AccessRuleSerializer(serializers.ModelSerializer):
    door_name = serializers.CharField(source="door.name", read_only=True)
    cardholder_name = serializers.SerializerMethodField()

    class Meta:
        model = AccessRule
        fields = [
            "id",
            "door",
            "door_name",
            "cardholder",
            "cardholder_name",
            "allowed",
            "weekly",
        ]

    def get_cardholder_name(self, obj):
        return f"{obj.cardholder.first_name} {obj.cardholder.last_name}"


class AccessEventSerializer(serializers.ModelSerializer):
    door_name = serializers.CharField(source="door.name", read_only=True)
    cardholder_name = serializers.SerializerMethodField()

    class Meta:
        model = AccessEvent
        fields = [
            "id",
            "door",
            "door_name",
            "cardholder",
            "cardholder_name",
            "credential_value",
            "decision",
            "reason",
            "ts",
        ]

    def get_cardholder_name(self, obj):
        return f"{obj.cardholder.first_name} {obj.cardholder.last_name}" if obj.cardholder else "—"


class AttendanceDeviceSerializer(serializers.ModelSerializer):
    api_token = serializers.RegexField(
        r"\A[A-Za-z0-9\-._~+/]+=*\Z", write_only=True, required=False, allow_blank=True, max_length=1024,
        error_messages={"invalid": "توکن Bearer معتبر وارد کنید."},
    )
    api_has_token = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceDevice
        fields = ["id", "name", "ip_address", "direction", "enabled", "api_endpoint", "api_token", "api_has_token"]

    def get_api_has_token(self, device):
        return bool(device.api_token_encrypted)

    def validate(self, attrs):
        if not {"api_endpoint", "api_token"} & attrs.keys():
            return attrs
        saved_endpoint = self.instance.api_endpoint if self.instance else ""
        saved_token = self.instance.api_token_encrypted if self.instance else ""
        endpoint = attrs.get("api_endpoint", saved_endpoint)
        token = attrs.get("api_token")
        if endpoint and endpoint != saved_endpoint and saved_token and token is None:
            raise serializers.ValidationError({"api_token": "برای تغییر آدرس، توکن جدید وارد کنید یا توکن قبلی را حذف کنید."})
        parsed_endpoint = None
        if endpoint and ("api_endpoint" in attrs or token):
            organization = self.instance.organization if self.instance else self.context["request"].user.organization
            parsed_endpoint = approved_endpoint(endpoint, organization.slug if organization else "")
        if token and (parsed_endpoint is None or parsed_endpoint.scheme != "https"):
            raise serializers.ValidationError({"api_endpoint": "برای ذخیرهٔ توکن، آدرس HTTPS لازم است."})
        attrs.pop("api_token", None)
        if not endpoint or token is not None:
            attrs["api_token_encrypted"] = encrypt_token(token)
        return attrs


class AttendanceRecordSerializer(serializers.Serializer):
    person_code = serializers.CharField(max_length=64)
    person_name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    occurred_at = serializers.DateTimeField()
    direction = serializers.ChoiceField(choices=AttendanceLog.Direction.choices, required=False)

    def validate(self, data):
        device_direction = self.context["device"].direction
        direction = data.get("direction")
        if device_direction == AttendanceDevice.Direction.BOTH and not direction:
            raise serializers.ValidationError({"direction": "جهت ورود یا خروج را وارد کنید."})
        if device_direction != AttendanceDevice.Direction.BOTH and direction and direction != device_direction:
            raise serializers.ValidationError({"direction": "جهت رکورد با جهت دستگاه مطابقت ندارد."})
        data["direction"] = direction or device_direction
        return data


class AttendanceLogSerializer(serializers.ModelSerializer):
    device_name = serializers.CharField(source="device.name", read_only=True)
    device_ip = serializers.IPAddressField(source="device.ip_address", read_only=True)

    class Meta:
        model = AttendanceLog
        fields = ["id", "device", "device_name", "device_ip", "person_code", "person_name", "direction", "occurred_at"]


class AttendanceReportFilter(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    device = serializers.IntegerField(min_value=1, required=False)
    direction = serializers.ChoiceField(choices=AttendanceLog.Direction.choices, required=False)

    def validate(self, data):
        today = timezone.localdate()
        last_day = data.setdefault("date_to", today)
        first_day = data.setdefault("date_from", last_day - timedelta(days=6) if last_day.year > 1 else last_day)
        if last_day < first_day or (last_day - first_day).days > 365 or last_day.year == 9999:
            raise serializers.ValidationError({"date_to": "بازهٔ تاریخ معتبر و حداکثر یک‌ساله انتخاب کنید."})
        return data
