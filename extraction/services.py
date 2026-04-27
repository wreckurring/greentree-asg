import hashlib
import json
import random

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import ExtractedRecord, ExtractionJob


class ProviderAuthError(Exception):
    pass


class ProviderUnavailableError(Exception):
    pass


class ProviderRateLimitError(Exception):
    pass


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def build_dedupe_key(token_hash, source, requested_limit, filters):
    payload = {
        "token_hash": token_hash,
        "source": source,
        "requested_limit": requested_limit,
        "filters": filters or {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()


class MockContactProvider:
    simulation_tokens = {"downstream-down", "rate-limit-demo"}
    first_names = [
        "Ava",
        "Noah",
        "Lena",
        "Kai",
        "Mila",
        "Ethan",
        "Ivy",
        "Leo",
        "Nora",
        "Theo",
    ]
    last_names = [
        "Patel",
        "Garcia",
        "Morris",
        "Nguyen",
        "Johnson",
        "Chen",
        "Smith",
        "Brown",
        "Singh",
        "Martin",
    ]
    companies = [
        "GreenTree",
        "Northwind",
        "Summit Labs",
        "Aster Works",
        "Blue River",
    ]
    titles = [
        "Analyst",
        "Sales Manager",
        "Operations Lead",
        "Account Executive",
        "Product Specialist",
    ]

    def validate_token(self, token):
        if token in self.simulation_tokens:
            return
        if token not in settings.EXTRACTION_VALID_TOKENS:
            raise ProviderAuthError("Invalid API token provided.")

    def fetch_records(self, token, source, requested_limit, filters):
        if token == "downstream-down":
            raise ProviderUnavailableError("The upstream provider is temporarily unavailable.")
        if token == "rate-limit-demo":
            raise ProviderRateLimitError("The upstream provider rate limit has been reached.")

        seed_input = json.dumps(
            {
                "token": token,
                "source": source,
                "requested_limit": requested_limit,
                "filters": filters or {},
            },
            sort_keys=True,
        )
        seed = int(hashlib.sha256(seed_input.encode("utf-8")).hexdigest()[:8], 16)
        generator = random.Random(seed)
        records = []

        for index in range(requested_limit):
            first_name = generator.choice(self.first_names)
            last_name = generator.choice(self.last_names)
            company = generator.choice(self.companies)
            title = generator.choice(self.titles)
            identifier = f"{source}-{seed % 100000}-{index + 1}"
            email = f"{first_name.lower()}.{last_name.lower()}{index + 1}@example.com"
            record = {
                "id_from_service": identifier,
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "company": company,
                "job_title": title,
                "raw_payload": {
                    "source": source,
                    "company": company,
                    "job_title": title,
                    "filters": filters or {},
                },
            }
            records.append(record)

        return records


provider = MockContactProvider()


def run_extraction_job(job, api_token):
    if job.status == ExtractionJob.Status.CANCELLED:
        return job

    job.status = ExtractionJob.Status.IN_PROGRESS
    job.started_at = timezone.now()
    job.error_message = ""
    job.save(update_fields=("status", "started_at", "error_message", "updated_at"))

    try:
        records = provider.fetch_records(
            token=api_token,
            source=job.source,
            requested_limit=job.requested_limit,
            filters=job.filters,
        )
    except (ProviderUnavailableError, ProviderRateLimitError) as exc:
        job.status = ExtractionJob.Status.FAILED
        job.error_message = str(exc)
        job.completed_at = timezone.now()
        job.record_count = 0
        job.save(
            update_fields=(
                "status",
                "error_message",
                "completed_at",
                "record_count",
                "updated_at",
            )
        )
        return job

    ExtractedRecord.objects.bulk_create(
        [
            ExtractedRecord(
                job=job,
                id_from_service=record["id_from_service"],
                email=record["email"],
                first_name=record["first_name"],
                last_name=record["last_name"],
                company=record["company"],
                job_title=record["job_title"],
                raw_payload=record["raw_payload"],
            )
            for record in records
        ]
    )

    job.status = ExtractionJob.Status.COMPLETED
    job.record_count = len(records)
    job.external_reference = f"{job.source}-{str(job.id)[:8]}"
    job.completed_at = timezone.now()
    job.save(
        update_fields=(
            "status",
            "record_count",
            "external_reference",
            "completed_at",
            "updated_at",
        )
    )
    return job


def start_extraction_job(validated_data):
    api_token = validated_data["api_token"]
    source = validated_data["source"]
    requested_limit = validated_data["requested_limit"]
    filters = validated_data.get("filters", {})

    provider.validate_token(api_token)

    token_hash = hash_token(api_token)
    dedupe_key = build_dedupe_key(token_hash, source, requested_limit, filters)
    existing_job = (
        ExtractionJob.objects.filter(
            dedupe_key=dedupe_key,
            status__in=[ExtractionJob.Status.PENDING, ExtractionJob.Status.IN_PROGRESS],
        )
        .order_by("-created_at")
        .first()
    )
    if existing_job:
        return existing_job, True

    job = ExtractionJob.objects.create(
        source=source,
        status=ExtractionJob.Status.PENDING,
        requested_limit=requested_limit,
        token_hash=token_hash,
        dedupe_key=dedupe_key,
        filters=filters,
    )
    run_extraction_job(job, api_token)
    job.refresh_from_db()
    return job, False


def cancel_job(job):
    if job.status not in {ExtractionJob.Status.PENDING, ExtractionJob.Status.IN_PROGRESS}:
        raise ValueError("This job cannot be cancelled in its current state.")

    job.status = ExtractionJob.Status.CANCELLED
    job.completed_at = timezone.now()
    job.save(update_fields=("status", "completed_at", "updated_at"))
    return job


def build_statistics():
    queryset = ExtractionJob.objects.all()
    status_breakdown = {
        status_name: queryset.filter(status=status_name).count()
        for status_name in ExtractionJob.Status.values
    }
    duration_values = [
        job.duration_seconds
        for job in queryset.filter(started_at__isnull=False, completed_at__isnull=False)
        if job.duration_seconds is not None
    ]
    latest_job = queryset.order_by("-created_at").first()
    jobs_by_day = list(
        queryset.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )

    return {
        "total_jobs": queryset.count(),
        "total_records": queryset.aggregate(total=Sum("record_count"))["total"] or 0,
        "completed_jobs": status_breakdown[ExtractionJob.Status.COMPLETED],
        "failed_jobs": status_breakdown[ExtractionJob.Status.FAILED],
        "cancelled_jobs": status_breakdown[ExtractionJob.Status.CANCELLED],
        "pending_jobs": status_breakdown[ExtractionJob.Status.PENDING],
        "in_progress_jobs": status_breakdown[ExtractionJob.Status.IN_PROGRESS],
        "average_duration_seconds": round(
            sum(duration_values) / len(duration_values), 2
        )
        if duration_values
        else 0.0,
        "latest_job_created_at": latest_job.created_at if latest_job else None,
        "status_breakdown": status_breakdown,
        "jobs_by_day": [
            {
                "date": item["day"].isoformat(),
                "count": item["count"],
            }
            for item in jobs_by_day
        ],
    }
