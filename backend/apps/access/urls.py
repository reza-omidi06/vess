from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("doors", views.DoorViewSet, basename="door")
router.register("cardholders", views.CardholderViewSet, basename="cardholder")
router.register("credentials", views.CredentialViewSet, basename="credential")
router.register("access-rules", views.AccessRuleViewSet, basename="accessrule")
router.register("access-events", views.AccessEventViewSet, basename="accessevent")
router.register("attendance-devices", views.AttendanceDeviceViewSet, basename="attendance-device")
router.register("attendance-logs", views.AttendanceLogViewSet, basename="attendance-log")

urlpatterns = [path("", include(router.urls))]
