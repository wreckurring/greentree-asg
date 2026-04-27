from datetime import timedelta
from uuid import uuid4

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import ExtractedRecord, ExtractionJob
from .services import build_dedupe_key, hash_token


@override_settings(EXTRACTION_VALID_TOKENS=("demo-token", "qa-token"))
class ExtractionAPITests(APITestCase):
    def create_job(
        self,
        *,
        job_status=ExtractionJob.Status.PENDING,
        source="mock_crm",
        requested_limit=3,
        record_count=0,
        filters=None,
        started_at=None,
        completed_at=None,
        error_message="",
        dedupe_key=None,
    ):
        return ExtractionJob.objects.create(
            source=source,
            status=job_status,
            requested_limit=requested_limit,
            record_count=record_count,
            token_hash=hash_token("seed-token"),
            dedupe_key=dedupe_key or f"seed-{uuid4()}",
            filters=filters or {},
            started_at=started_at,
            completed_at=completed_at,
            error_message=error_message,
        )

    def create_records(self, job, count):
        for index in range(count):
            ExtractedRecord.objects.create(
                job=job,
                id_from_service=f"svc-{index + 1}",
                email=f"user{index + 1}@example.com",
                first_name=f"First{index + 1}",
                last_name=f"Last{index + 1}",
                company="Example Co",
                job_title="Analyst",
                raw_payload={"index": index + 1},
            )

    def test_health_endpoint_returns_ok(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")

    def test_status_endpoint_returns_seeded_job_details(self):
        started_at = timezone.now() - timedelta(seconds=5)
        completed_at = timezone.now()
        job = self.create_job(
            job_status=ExtractionJob.Status.COMPLETED,
            record_count=4,
            started_at=started_at,
            completed_at=completed_at,
        )

        response = self.client.get(reverse("scan-status", kwargs={"job_id": job.id}))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(str(response.data["job_id"]), str(job.id))
        self.assertEqual(response.data["status"], ExtractionJob.Status.COMPLETED)
        self.assertEqual(response.data["record_count"], 4)
        self.assertGreaterEqual(response.data["duration_seconds"], 5.0)

    def test_results_endpoint_returns_paginated_seeded_records(self):
        job = self.create_job(
            job_status=ExtractionJob.Status.COMPLETED,
            record_count=12,
            started_at=timezone.now() - timedelta(seconds=2),
            completed_at=timezone.now(),
        )
        self.create_records(job, 12)

        response = self.client.get(
            reverse("scan-result", kwargs={"job_id": job.id}),
            {"page_size": 5},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 5)
        self.assertIn("email", response.data["results"][0])

    def test_jobs_list_and_statistics_reflect_seeded_data(self):
        completed_job = self.create_job(
            job_status=ExtractionJob.Status.COMPLETED,
            record_count=3,
            started_at=timezone.now() - timedelta(seconds=3),
            completed_at=timezone.now(),
        )
        self.create_records(completed_job, 3)
        self.create_job(job_status=ExtractionJob.Status.PENDING)
        self.create_job(job_status=ExtractionJob.Status.CANCELLED, completed_at=timezone.now())

        list_response = self.client.get(reverse("jobs-list"), {"status": ExtractionJob.Status.COMPLETED})
        stats_response = self.client.get(reverse("jobs-statistics"))

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(stats_response.status_code, status.HTTP_200_OK)
        self.assertEqual(stats_response.data["total_jobs"], 3)
        self.assertEqual(stats_response.data["total_records"], 3)
        self.assertEqual(stats_response.data["status_breakdown"]["completed"], 1)

    def test_cancel_pending_job_updates_status(self):
        job = self.create_job(job_status=ExtractionJob.Status.PENDING)

        response = self.client.post(reverse("scan-cancel", kwargs={"job_id": job.id}))

        job.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(job.status, ExtractionJob.Status.CANCELLED)
        self.assertEqual(response.data["detail"], "Job cancelled successfully.")

    def test_remove_job_deletes_records_and_returns_404_afterwards(self):
        job = self.create_job(
            job_status=ExtractionJob.Status.COMPLETED,
            record_count=2,
            started_at=timezone.now() - timedelta(seconds=2),
            completed_at=timezone.now(),
        )
        self.create_records(job, 2)

        delete_response = self.client.delete(reverse("scan-remove", kwargs={"job_id": job.id}))
        status_response = self.client.get(reverse("scan-status", kwargs={"job_id": job.id}))

        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)
        self.assertEqual(status_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(ExtractionJob.objects.filter(pk=job.id).exists())

    def test_start_extraction_with_valid_token_completes_job(self):
        response = self.client.post(
            reverse("scan-start"),
            {
                "api_token": "demo-token",
                "source": "mock_crm",
                "requested_limit": 4,
                "filters": {"department": "sales"},
            },
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        job_id = response.data["job_id"]
        status_response = self.client.get(reverse("scan-status", kwargs={"job_id": job_id}))
        result_response = self.client.get(reverse("scan-result", kwargs={"job_id": job_id}))

        self.assertEqual(status_response.status_code, status.HTTP_200_OK)
        self.assertEqual(status_response.data["status"], ExtractionJob.Status.COMPLETED)
        self.assertEqual(result_response.status_code, status.HTTP_200_OK)
        self.assertEqual(result_response.data["count"], 4)

    def test_duplicate_active_request_returns_existing_job(self):
        filters = {"department": "finance"}
        dedupe_key = build_dedupe_key(hash_token("demo-token"), "mock_crm", 6, filters)
        existing_job = self.create_job(
            job_status=ExtractionJob.Status.PENDING,
            source="mock_crm",
            requested_limit=6,
            filters=filters,
            dedupe_key=dedupe_key,
        )

        response = self.client.post(
            reverse("scan-start"),
            {
                "api_token": "demo-token",
                "source": "mock_crm",
                "requested_limit": 6,
                "filters": filters,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertTrue(response.data["deduplicated"])
        self.assertEqual(str(response.data["job_id"]), str(existing_job.id))

    def test_invalid_token_is_rejected(self):
        response = self.client.post(reverse("scan-start"), {"api_token": "invalid-token"})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("Invalid API token", response.data["detail"])

    def test_missing_api_token_and_malformed_json_are_rejected(self):
        missing_token_response = self.client.post(reverse("scan-start"), {"source": "mock_crm"})
        malformed_json_response = self.client.generic(
            "POST",
            reverse("scan-start"),
            "{bad json",
            content_type="application/json",
        )

        self.assertEqual(missing_token_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(malformed_json_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_existent_job_endpoints_return_404(self):
        missing_id = uuid4()
        endpoint_expectations = [
            ("scan-status", "get"),
            ("scan-result", "get"),
            ("scan-cancel", "post"),
            ("scan-remove", "delete"),
        ]

        for route_name, method in endpoint_expectations:
            with self.subTest(route_name=route_name):
                url = reverse(route_name, kwargs={"job_id": missing_id})
                response = getattr(self.client, method)(url)
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_results_for_incomplete_job_and_completed_job_cancellation_return_conflict(self):
        pending_job = self.create_job(job_status=ExtractionJob.Status.PENDING)
        completed_job = self.create_job(
            job_status=ExtractionJob.Status.COMPLETED,
            record_count=1,
            started_at=timezone.now() - timedelta(seconds=1),
            completed_at=timezone.now(),
        )

        result_response = self.client.get(reverse("scan-result", kwargs={"job_id": pending_job.id}))
        cancel_response = self.client.post(reverse("scan-cancel", kwargs={"job_id": completed_job.id}))

        self.assertEqual(result_response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(cancel_response.status_code, status.HTTP_409_CONFLICT)

    def test_provider_failure_marks_job_as_failed(self):
        response = self.client.post(
            reverse("scan-start"),
            {"api_token": "downstream-down", "requested_limit": 2},
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        status_response = self.client.get(reverse("scan-status", kwargs={"job_id": response.data["job_id"]}))
        self.assertEqual(status_response.data["status"], ExtractionJob.Status.FAILED)
        self.assertIn("temporarily unavailable", status_response.data["error_message"])

    def test_invalid_uuid_path_returns_404(self):
        response = self.client.get("/api/v1/scan/status/not-a-uuid")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

# Create your tests here.
