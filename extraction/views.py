from django.db import connection
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import TemplateView
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ExtractionJob
from .pagination import StandardResultsSetPagination
from .serializers import (
    ActionResponseSerializer,
    ExtractedRecordSerializer,
    ExtractionJobSerializer,
    HealthSerializer,
    JobStatisticsSerializer,
    StartExtractionResponseSerializer,
    StartExtractionSerializer,
)
from .services import (
    ProviderAuthError,
    build_statistics,
    cancel_job,
    start_extraction_job,
)


class SwaggerUIView(TemplateView):
    template_name = "swagger-ui.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["schema_url"] = reverse("openapi-schema")
        return context


class StatisticsDashboardView(TemplateView):
    template_name = "extraction/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        stats = build_statistics()
        max_count = max(stats["status_breakdown"].values(), default=0)
        context["stats"] = stats
        context["status_bars"] = [
            {
                "label": status_name.replace("_", " ").title(),
                "count": count,
                "width": 0 if max_count == 0 else round((count / max_count) * 100, 2),
            }
            for status_name, count in stats["status_breakdown"].items()
        ]
        return context


class HealthCheckView(APIView):
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            payload = {"status": "ok", "database": "ok"}
            return Response(HealthSerializer(payload).data)
        except Exception:  # pragma: no cover
            payload = {"status": "degraded", "database": "unavailable"}
            return Response(HealthSerializer(payload).data, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class StartExtractionView(APIView):
    def post(self, request):
        serializer = StartExtractionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            job, deduplicated = start_extraction_job(serializer.validated_data)
        except ProviderAuthError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)

        payload = {
            "job_id": job.id,
            "status": job.status,
            "source": job.source,
            "record_count": job.record_count,
            "deduplicated": deduplicated,
            "created_at": job.created_at,
        }
        return Response(
            StartExtractionResponseSerializer(payload).data,
            status=status.HTTP_202_ACCEPTED,
        )


class JobStatusView(APIView):
    def get(self, request, job_id):
        job = get_object_or_404(ExtractionJob, pk=job_id)
        return Response(ExtractionJobSerializer(job).data)


class JobResultView(APIView):
    pagination_class = StandardResultsSetPagination

    def get(self, request, job_id):
        job = get_object_or_404(ExtractionJob, pk=job_id)
        if job.status != ExtractionJob.Status.COMPLETED:
            return Response(
                {"detail": "Results are only available for completed jobs."},
                status=status.HTTP_409_CONFLICT,
            )

        paginator = self.pagination_class()
        queryset = job.records.all()
        page = paginator.paginate_queryset(queryset, request)
        serializer = ExtractedRecordSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class CancelJobView(APIView):
    def post(self, request, job_id):
        job = get_object_or_404(ExtractionJob, pk=job_id)
        try:
            cancel_job(job)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        payload = {
            "job_id": job.id,
            "status": job.status,
            "detail": "Job cancelled successfully.",
        }
        return Response(ActionResponseSerializer(payload).data, status=status.HTTP_200_OK)


class RemoveJobView(APIView):
    def delete(self, request, job_id):
        job = get_object_or_404(ExtractionJob, pk=job_id)
        deleted_job_id = job.id
        job.delete()
        payload = {
            "job_id": deleted_job_id,
            "status": "removed",
            "detail": "Job and extracted data removed successfully.",
        }
        return Response(ActionResponseSerializer(payload).data, status=status.HTTP_200_OK)


class JobListView(generics.ListAPIView):
    serializer_class = ExtractionJobSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        queryset = ExtractionJob.objects.all()
        status_filter = self.request.query_params.get("status")
        source_filter = self.request.query_params.get("source")

        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if source_filter:
            queryset = queryset.filter(source=source_filter)
        return queryset


class JobStatisticsView(APIView):
    def get(self, request):
        payload = build_statistics()
        return Response(JobStatisticsSerializer(payload).data)

# Create your views here.
