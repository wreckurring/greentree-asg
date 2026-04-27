import uuid

from django.db import models


class ExtractionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.CharField(max_length=64, default="mock_crm", db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    requested_limit = models.PositiveIntegerField(default=25)
    record_count = models.PositiveIntegerField(default=0)
    token_hash = models.CharField(max_length=64, editable=False)
    dedupe_key = models.CharField(max_length=64, db_index=True)
    error_message = models.TextField(blank=True)
    filters = models.JSONField(default=dict, blank=True)
    external_reference = models.CharField(max_length=128, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("status", "source")),
            models.Index(fields=("dedupe_key", "status")),
        ]

    def __str__(self):
        return f"{self.source} [{self.status}]"

    @property
    def duration_seconds(self):
        if not self.started_at or not self.completed_at:
            return None
        return round((self.completed_at - self.started_at).total_seconds(), 2)

    @property
    def is_terminal(self):
        return self.status in {
            self.Status.COMPLETED,
            self.Status.CANCELLED,
            self.Status.FAILED,
        }


class ExtractedRecord(models.Model):
    job = models.ForeignKey(
        ExtractionJob,
        on_delete=models.CASCADE,
        related_name="records",
    )
    id_from_service = models.CharField(max_length=128)
    email = models.EmailField()
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    company = models.CharField(max_length=100, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)
        constraints = [
            models.UniqueConstraint(
                fields=("job", "id_from_service"),
                name="uniq_job_service_record",
            )
        ]

    def __str__(self):
        return f"{self.email} ({self.id_from_service})"

# Create your models here.
