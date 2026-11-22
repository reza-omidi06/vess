from rest_framework import serializers

from apps.mediactl import client as media_client

from .models import Camera, CameraGroup, PtzPreset, StreamProfile


class StreamProfileSerializer(serializers.ModelSerializer):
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


class CameraSerializer(serializers.ModelSerializer):
    stream_profiles = StreamProfileSerializer(many=True, required=False)
    ptz_presets = PtzPresetSerializer(many=True, read_only=True)
    playback = serializers.SerializerMethodField()
    is_recording = serializers.BooleanField(read_only=True)
    # password is write-only for safety
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, style={"input_type": "password"}
    )

    class Meta:
        model = Camera
        fields = [
            "id",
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
            "onvif_enabled",
            "manufacturer",
            "model",
            "status",
            "last_seen",
            "ptz_enabled",
            "thumbnail",
            "is_recording",
            "stream_profiles",
            "ptz_presets",
            "playback",
            "created_at",
        ]
        read_only_fields = ["status", "last_seen", "thumbnail", "created_at"]

    def get_playback(self, obj):
        return media_client.playback_urls(obj)

    def create(self, validated_data):
        profiles = validated_data.pop("stream_profiles", [])
        request = self.context.get("request")
        if request and not request.user.is_superuser:
            validated_data["organization"] = request.user.organization
        camera = Camera.objects.create(**validated_data)
        if not profiles:
            profiles = [{"kind": "main"}]
        for prof in profiles:
            StreamProfile.objects.create(camera=camera, **prof)
        return camera

    def update(self, instance, validated_data):
        profiles = validated_data.pop("stream_profiles", None)
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password is not None and password != "":
            instance.password = password
        instance.save()
        if profiles is not None:
            instance.stream_profiles.all().delete()
            for prof in profiles:
                StreamProfile.objects.create(camera=instance, **prof)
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
