from django.contrib import admin

from .models import ExportJob, Recording, RecordingSchedule


@admin.register(RecordingSchedule)
class RecordingScheduleAdmin(admin.ModelAdmin):
    list_display = ("camera", "mode", "retention_days", "segment_seconds")
    list_filter = ("mode",)


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ("camera", "start", "end", "duration", "size", "status", "has_motion")
    list_filter = ("camera", "status", "has_motion")
    date_hierarchy = "start"


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = ("camera", "start", "end", "status", "requested_by", "created_at")
    list_filter = ("status",)
