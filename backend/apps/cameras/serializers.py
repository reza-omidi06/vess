from urllib.parse import urlsplit

from django.db import transaction
from rest_framework import serializers

from apps.mediactl import client as media_client

from .identity import camera_brand
from .models import Camera, CameraGroup, PtzPreset, StreamProfile
from .onvif import service_url


RTSP_TRANSPORTS = ("auto", "tcp", "udp", "multicast")


def checked_onvif_service(endpoint, host, port):
    if endpoint and not service_url(endpoint, host, port):
        raise serializers.ValidationError({"onvif_service": "آدرس سرویس ONVIF باید روی همان میزبان و پورت باشد."})
    return endpoint


class StreamProfileSerializer(serializers.ModelSerializer):
    rtsp_transport = serializers.ChoiceField(choices=RTSP_TRANSPORTS, required=False)
    class Meta:
        model = StreamProfile
        fields = [
            "id",
            "kind",
            "codec",
            "resolution",
            "fps",
            "bitrate_kbps",
            "rtsp_transport",
        ]


class PtzPresetSerializer(serializers.ModelSerializer):
    class Meta:
        model = PtzPreset
        fields = ["id", "name", "token"]


class RecordingRequest(serializers.Serializer):
    enabled = serializers.BooleanField()


class DiscoveryRequest(serializers.Serializer):
    timeout = serializers.IntegerField(min_value=1, max_value=8, default=4)


class OnvifProbeRequest(serializers.Serializer):
    host = serializers.CharField(max_length=255)
    port = serializers.IntegerField(min_value=1, max_value=65535, default=80)
    username = serializers.CharField(max_length=120, allow_blank=True, default="")
    password = serializers.CharField(max_length=255, allow_blank=True, trim_whitespace=False, default="")
    endpoint = serializers.URLField(max_length=500, allow_blank=True, default="")
    camera = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        checked_onvif_service(attrs["endpoint"], attrs["host"], attrs["port"])
        return attrs


class StreamProbeRequest(serializers.Serializer):
    camera = serializers.IntegerField(min_value=1, required=False)
    host = serializers.CharField(max_length=255, allow_blank=True, default="")
    port = serializers.IntegerField(min_value=1, max_value=65535, default=554)
    path = serializers.CharField(max_length=255, default="/")
    rtsp_url = serializers.CharField(max_length=500, allow_blank=True, default="")
    username = serializers.CharField(max_length=120, allow_blank=True, default="")
    password = serializers.CharField(max_length=255, allow_blank=True, trim_whitespace=False, default="")
    transport = serializers.ChoiceField(choices=RTSP_TRANSPORTS, default="tcp")

    def validate(self, attrs):
        validate_stream_address(attrs["rtsp_url"], attrs["host"], attrs["path"])
        return attrs


def validate_stream_address(url, host, path):
    if url:
        try:
            parsed = urlsplit(url)
            if parsed.scheme in ("rtsp", "rtsps") and parsed.hostname and parsed.port != 0:
                return
        except ValueError:
            pass
        raise serializers.ValidationError({"rtsp_url": "آدرس معتبر RTSP یا RTSPS وارد کنید."})
    if not host or any(character.isspace() or character in "/?#@" for character in host):
        raise serializers.ValidationError({"host": "آدرس میزبان دوربین را وارد کنید."})
    if not path.startswith("/"):
        raise serializers.ValidationError({"path": "مسیر جریان باید با / آغاز شود."})


def stream_host(url, host):
    return ((urlsplit(url).hostname if url else host) or "").lower().strip("[]")


class CameraSerializer(serializers.ModelSerializer):
    organization_id = serializers.IntegerField(read_only=True)
    stream_profiles = StreamProfileSerializer(many=True, required=False)
    ptz_presets = PtzPresetSerializer(many=True, read_only=True)
    playback = serializers.SerializerMethodField()
    is_recording = serializers.BooleanField(read_only=True)
    recording_active = serializers.BooleanField(read_only=True)
    rtsp_transport = serializers.ChoiceField(choices=RTSP_TRANSPORTS, required=False)
    # password is write-only for safety
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, style={"input_type": "password"}
    )

    class Meta:
        model = Camera
        fields = [
            "id",
            "organization_id",
            "name",
            "location",
            "enabled",
            "protocol",
            "host",
            "port",
            "path",
            "rtsp_url",
            "username",
            "password",
            "onvif_host",
            "onvif_port",
            "onvif_service",
            "onvif_enabled",
            "manufacturer",
            "model",
            "device_protocol",
            "nvr_channel",
            "status",
            "last_seen",
            "ptz_enabled",
            "thumbnail",
            "is_recording",
            "recording_active",
            "stream_profiles",
            "rtsp_transport",
            "ptz_presets",
            "playback",
            "created_at",
        ]
        read_only_fields = [
            "status", "last_seen", "thumbnail", "created_at", "device_protocol", "nvr_channel",
        ]

    def get_playback(self, obj):
        return media_client.playback_urls(obj)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["manufacturer"] = camera_brand(instance.manufacturer, instance.model)
        return data

    def validate(self, attrs):
        def value(field, default):
            return attrs.get(field, getattr(self.instance, field, default))

        if "onvif_service" in attrs or "onvif_host" in attrs or "onvif_port" in attrs:
            endpoint = value("onvif_service", "")
            if endpoint:
                try:
                    host = value("onvif_host", "") or stream_host(value("rtsp_url", ""), value("host", ""))
                except ValueError:
                    host = ""
                checked_onvif_service(endpoint, host, value("onvif_port", 80))
        if any(field in attrs for field in ("rtsp_url", "host", "path")):
            validate_stream_address(value("rtsp_url", ""), value("host", ""), value("path", "/"))
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        profiles = validated_data.pop("stream_profiles", [])
        transport = validated_data.pop("rtsp_transport", None)
        request = self.context.get("request")
        if request:
            validated_data["organization"] = request.user.organization
        camera = Camera.objects.create(**validated_data)
        if not profiles:
            profiles = [{"kind": "main"}]
        for prof in profiles:
            StreamProfile.objects.create(camera=camera, **prof)
        if transport:
            StreamProfile.objects.update_or_create(camera=camera, kind="main", defaults={"rtsp_transport": transport})
        return camera

    @transaction.atomic
    def update(self, instance, validated_data):
        profiles = validated_data.pop("stream_profiles", None)
        transport = validated_data.pop("rtsp_transport", None)
        password = validated_data.pop("password", None)
        source_fields = ("rtsp_url", "host", "port", "path", "onvif_host", "onvif_port", "onvif_service")
        if any(field in validated_data and validated_data[field] != getattr(instance, field)
               for field in source_fields):
            instance.manufacturer = ""
            instance.model = ""
            instance.device_protocol = ""
            instance.nvr_channel = None
        prospective_host = stream_host(validated_data.get("rtsp_url", instance.rtsp_url), validated_data.get("host", instance.host))
        previous_host = stream_host(instance.rtsp_url, instance.host)
        onvif_host = validated_data.get("onvif_host", instance.onvif_host).lower().strip("[]") or prospective_host
        previous_onvif_host = instance.onvif_host.lower().strip("[]") or previous_host
        if not password and (prospective_host != previous_host or onvif_host != previous_onvif_host):
            instance.password = ""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password is not None and password != "":
            instance.password = password
        instance.save()
        if profiles is not None:
            instance.stream_profiles.all().delete()
            for prof in profiles:
                StreamProfile.objects.create(camera=instance, **prof)
        if transport and transport != instance.rtsp_transport:
            StreamProfile.objects.update_or_create(camera=instance, kind="main", defaults={"rtsp_transport": transport})
            getattr(instance, "_prefetched_objects_cache", {}).pop("stream_profiles", None)
        return instance


class CameraGroupSerializer(serializers.ModelSerializer):
    camera_details = CameraSerializer(source="cameras", many=True, read_only=True)

    class Meta:
        model = CameraGroup
        fields = ["id", "name", "layout", "cameras", "camera_details"]

    def create(self, validated_data):
        request = self.context.get("request")
        cameras = validated_data.pop("cameras", [])
        if request and not request.user.is_superuser:
            validated_data["organization"] = request.user.organization
        group = CameraGroup.objects.create(**validated_data)
        group.cameras.set(cameras)
        return group
