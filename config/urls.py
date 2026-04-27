from django.contrib import admin
from django.urls import include, path
from rest_framework.schemas import get_schema_view

from extraction.views import StatisticsDashboardView, SwaggerUIView

schema_view = get_schema_view(
    title="Data Extraction Service API",
    description="API for managing extraction jobs, results, statistics, and health checks.",
    version="1.0.0",
    public=True,
    authentication_classes=[],
    permission_classes=[],
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("extraction.urls")),
    path("api/schema/", schema_view, name="openapi-schema"),
    path("api/docs/", SwaggerUIView.as_view(), name="swagger-ui"),
    path("dashboard/", StatisticsDashboardView.as_view(), name="dashboard"),
]
