from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("recording-schedules", views.RecordingScheduleViewSet, basename="schedule")
router.register("recordings", views.RecordingViewSet, basename="recording")
router.register("exports", views.ExportJobViewSet, basename="export")

urlpatterns = [
    path("storage-settings/", views.StorageSettingsView.as_view(), name="storage-settings"),
    path("storage-settings/folders/", views.storage_folders, name="storage-folders"),
    path("", include(router.urls)),
]
