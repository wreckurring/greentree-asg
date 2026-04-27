from django.urls import path

from .views import (
    CancelJobView,
    HealthCheckView,
    JobListView,
    JobResultView,
    JobStatisticsView,
    JobStatusView,
    RemoveJobView,
    StartExtractionView,
)

urlpatterns = [
    path("scan/start", StartExtractionView.as_view(), name="scan-start"),
    path("scan/status/<uuid:job_id>", JobStatusView.as_view(), name="scan-status"),
    path("scan/result/<uuid:job_id>", JobResultView.as_view(), name="scan-result"),
    path("scan/cancel/<uuid:job_id>", CancelJobView.as_view(), name="scan-cancel"),
    path("scan/remove/<uuid:job_id>", RemoveJobView.as_view(), name="scan-remove"),
    path("jobs/jobs", JobListView.as_view(), name="jobs-list"),
    path("jobs/statistics", JobStatisticsView.as_view(), name="jobs-statistics"),
    path("health", HealthCheckView.as_view(), name="health"),
]
