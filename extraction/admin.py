from django.contrib import admin

from .models import ExtractedRecord, ExtractionJob


class ExtractedRecordInline(admin.TabularInline):
    model = ExtractedRecord
    extra = 0
    readonly_fields = ("id_from_service", "email", "first_name", "last_name", "company")


@admin.register(ExtractionJob)
class ExtractionJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "source",
        "status",
        "record_count",
        "requested_limit",
        "created_at",
        "completed_at",
    )
    list_filter = ("status", "source")
    search_fields = ("id", "source", "external_reference")
    readonly_fields = (
        "id",
        "token_hash",
        "dedupe_key",
        "created_at",
        "updated_at",
        "started_at",
        "completed_at",
    )
    inlines = [ExtractedRecordInline]


@admin.register(ExtractedRecord)
class ExtractedRecordAdmin(admin.ModelAdmin):
    list_display = ("id_from_service", "email", "first_name", "last_name", "job")
    search_fields = ("email", "first_name", "last_name", "id_from_service")
    list_select_related = ("job",)

# Register your models here.
