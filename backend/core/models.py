"""
Breathe ESG - Core Data Models

Design philosophy:
- Multi-tenant from day one (Tenant -> Organisation)
- Every emission row knows its source (which file, which run, when, by whom)
- Units are normalized at ingestion time, original values preserved for audit
- Scope 1/2/3 is assigned at ingestion with clear rationale
- Rows can be edited by analysts; edits are logged in AuditLog
- Rows must be analyst-approved before they're locked for auditors
"""

import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser


class Organisation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(
        Organisation, on_delete=models.CASCADE,
        null=True, blank=True, related_name="users"
    )
    role = models.CharField(
        max_length=20,
        choices=[("admin", "Admin"), ("analyst", "Analyst"), ("viewer", "Viewer")],
        default="analyst"
    )

    def __str__(self):
        return f"{self.email} ({self.organisation})"


class IngestionRun(models.Model):
    SOURCE_SAP = "sap"
    SOURCE_UTILITY = "utility"
    SOURCE_TRAVEL = "travel"
    SOURCE_CHOICES = [
        (SOURCE_SAP, "SAP Fuel & Procurement"),
        (SOURCE_UTILITY, "Utility / Electricity"),
        (SOURCE_TRAVEL, "Corporate Travel"),
    ]

    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_DONE = "done"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_PROCESSING, "Processing"),
        (STATUS_DONE, "Done"),
        (STATUS_FAILED, "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name="ingestion_runs")
    source_type = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="ingestion_runs")
    raw_file = models.FileField(upload_to="raw_uploads/%Y/%m/", null=True, blank=True)
    raw_file_name = models.CharField(max_length=512, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    error_message = models.TextField(blank=True)
    row_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.source_type} run by {self.uploaded_by} at {self.created_at}"


class IngestionError(models.Model):
    run = models.ForeignKey(IngestionRun, on_delete=models.CASCADE, related_name="errors")
    row_index = models.IntegerField(null=True, blank=True)
    raw_content = models.TextField(blank=True)
    error_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["row_index"]


class EmissionRow(models.Model):
    SCOPE_CHOICES = [(1, "Scope 1"), (2, "Scope 2"), (3, "Scope 3")]

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_FLAGGED = "flagged"
    STATUS_LOCKED = "locked"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending Review"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_FLAGGED, "Flagged"),
        (STATUS_LOCKED, "Locked for Audit"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name="emission_rows")
    ingestion_run = models.ForeignKey(IngestionRun, on_delete=models.CASCADE, related_name="emission_rows")

    scope = models.IntegerField(choices=SCOPE_CHOICES)
    category = models.CharField(max_length=255, blank=True)
    emission_type = models.CharField(max_length=100)

    activity_date = models.DateField()
    billing_period_start = models.DateField(null=True, blank=True)
    billing_period_end = models.DateField(null=True, blank=True)

    site_code = models.CharField(max_length=100, blank=True)
    site_name = models.CharField(max_length=255, blank=True)
    country = models.CharField(max_length=100, blank=True)

    quantity_original = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    unit_original = models.CharField(max_length=50, blank=True)

    quantity_kwh = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    quantity_litres = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    quantity_kg = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    quantity_km = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)

    co2e_tonnes = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    emission_factor_source = models.CharField(max_length=255, blank=True)

    vendor_name = models.CharField(max_length=255, blank=True)
    vendor_id = models.CharField(max_length=100, blank=True)

    origin = models.CharField(max_length=10, blank=True)
    destination = models.CharField(max_length=10, blank=True)
    travel_class = models.CharField(max_length=50, blank=True)
    traveller_count = models.IntegerField(default=1)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    is_suspicious = models.BooleanField(default=False)
    suspicious_reason = models.TextField(blank=True)
    analyst_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_rows")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    raw_source_data = models.JSONField(default=dict)
    source_row_index = models.IntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-activity_date", "scope"]
        indexes = [
            models.Index(fields=["organisation", "status"]),
            models.Index(fields=["organisation", "scope"]),
            models.Index(fields=["organisation", "activity_date"]),
            models.Index(fields=["ingestion_run"]),
            models.Index(fields=["is_suspicious"]),
        ]

    def __str__(self):
        return f"[Scope {self.scope}] {self.emission_type} on {self.activity_date}"


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    emission_row = models.ForeignKey(EmissionRow, on_delete=models.CASCADE, related_name="audit_logs")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=50)
    changed_fields = models.JSONField(default=dict)
    note = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.action} by {self.user} at {self.timestamp}"


class SiteLookup(models.Model):
    organisation = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name="site_lookups")
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    country = models.CharField(max_length=100)
    site_type = models.CharField(max_length=50, blank=True)

    class Meta:
        unique_together = [("organisation", "code")]

    def __str__(self):
        return f"{self.code} -> {self.name} ({self.country})"
