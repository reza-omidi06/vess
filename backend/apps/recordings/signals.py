"""Sync MediaMTX recording config when a schedule changes via admin/shell."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.mediactl import client as media_client

from .models import RecordingSchedule


@receiver(post_save, sender=RecordingSchedule)
def _sync_recording(sender, instance, **kwargs):
    media_client.sync_camera_path(
        instance.camera,
        record=instance.mode != "off",
        segment_seconds=instance.segment_seconds,
    )
