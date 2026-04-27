from django.conf import settings
from rest_framework import serializers

from .models import ExtractedRecord, ExtractionJob


class StartExtractionSerializer(serializers.Serializer):
    api_token = serializers.CharField(write_only=True, trim_whitespace=True)
    source = serializers.CharField(
        required=False,
        default=settings.EXTRACTION_DEFAULT_SOURCE,
        max_length=64,
    )
    requested_limit = serializers.IntegerField(
        required=False,
        default=10,
        min_value=1,
        max_value=settings.EXTRACTION_MAX_PAGE_SIZE,
    )
    filters = serializers.JSONField(required=False, default=dict)

    def validate_api_token(self, value):
        if not value.strip():
            raise serializers.ValidationError("API token is required.")
        return value


class StartExtractionResponseSerializer(serializers.Serializer):
    job_id = serializers.UUIDField()
    status = serializers.CharField()
    source = serializers.CharField()
    record_count = serializers.IntegerField()
    deduplicated = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class ExtractionJobSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(source="id", read_only=True)
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = ExtractionJob
        fields = (
            "job_id",
            "source",
            "status",
            "requested_limit",
            "record_count",
            "filters",
            "external_reference",
            "error_message",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
            "duration_seconds",
        )

    def get_duration_seconds(self, obj):
        return obj.duration_seconds


class ExtractedRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExtractedRecord
        fields = (
            "id",
            "id_from_service",
            "email",
            "first_name",
            "last_name",
            "company",
            "job_title",
            "raw_payload",
            "created_at",
        )


class JobStatisticsSerializer(serializers.Serializer):
    total_jobs = serializers.IntegerField()
    total_records = serializers.IntegerField()
    completed_jobs = serializers.IntegerField()
    failed_jobs = serializers.IntegerField()
    cancelled_jobs = serializers.IntegerField()
    pending_jobs = serializers.IntegerField()
    in_progress_jobs = serializers.IntegerField()
    average_duration_seconds = serializers.FloatField()
    latest_job_created_at = serializers.DateTimeField(allow_null=True)
    status_breakdown = serializers.DictField(child=serializers.IntegerField())
    jobs_by_day = serializers.ListField(child=serializers.DictField())


class ActionResponseSerializer(serializers.Serializer):
    job_id = serializers.UUIDField()
    status = serializers.CharField()
    detail = serializers.CharField()


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField()
