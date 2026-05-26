from rest_framework import serializers
from core.models import IngestionRun, IngestionError, EmissionRow, AuditLog


class IngestionErrorSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionError
        fields = ["id", "row_index", "raw_content", "error_message", "created_at"]


class IngestionRunSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.SerializerMethodField()
    source_type_display = serializers.CharField(source="get_source_type_display", read_only=True)

    class Meta:
        model = IngestionRun
        fields = ["id", "source_type", "source_type_display", "status", "error_message",
                  "row_count", "error_count", "uploaded_by_name", "raw_file_name",
                  "created_at", "completed_at"]

    def get_uploaded_by_name(self, obj):
        if obj.uploaded_by:
            return obj.uploaded_by.get_full_name() or obj.uploaded_by.username
        return None


class IngestionRunDetailSerializer(IngestionRunSerializer):
    errors = IngestionErrorSerializer(many=True, read_only=True)

    class Meta(IngestionRunSerializer.Meta):
        fields = IngestionRunSerializer.Meta.fields + ["errors"]


class AuditLogSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "action", "changed_fields", "note", "user_name", "timestamp"]

    def get_user_name(self, obj):
        if obj.user:
            return obj.user.get_full_name() or obj.user.username
        return "system"


class EmissionRowSerializer(serializers.ModelSerializer):
    scope_display = serializers.CharField(source="get_scope_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    source_type = serializers.CharField(source="ingestion_run.source_type", read_only=True)
    run_created_at = serializers.DateTimeField(source="ingestion_run.created_at", read_only=True)
    audit_logs = AuditLogSerializer(many=True, read_only=True)

    class Meta:
        model = EmissionRow
        fields = [
            "id", "scope", "scope_display", "category", "emission_type",
            "activity_date", "billing_period_start", "billing_period_end",
            "site_code", "site_name", "country",
            "quantity_original", "unit_original",
            "quantity_kwh", "quantity_litres", "quantity_kg", "quantity_km",
            "co2e_tonnes", "emission_factor_source",
            "vendor_name", "vendor_id",
            "origin", "destination", "travel_class", "traveller_count",
            "status", "status_display", "is_suspicious", "suspicious_reason",
            "analyst_note", "reviewed_by", "reviewed_at", "locked_at",
            "source_type", "run_created_at", "ingestion_run",
            "source_row_index", "raw_source_data",
            "created_at", "updated_at",
            "audit_logs",
        ]
