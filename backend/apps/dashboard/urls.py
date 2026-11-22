from django.urls import path

from . import health, reports, views

urlpatterns = [
    path("dashboard/summary", views.summary, name="dashboard-summary"),
    path("dashboard/events-timeseries", views.events_timeseries, name="dashboard-events-ts"),
    path("reports/<str:kind>", reports.report, name="report-csv"),
    path("system/health", health.system_health, name="system-health"),
]
