import json
from datetime import datetime, timezone
from django.db import transaction
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, JSONParser
from core.models import IngestionRun, IngestionError, EmissionRow, AuditLog, Organisation
from .parsers import parse_sap_csv, parse_utility_csv, parse_travel_csv
from .serializers import IngestionRunSerializer, EmissionRowSerializer, IngestionRunDetailSerializer


class IngestionUploadView(APIView):
    parser_classes = [MultiPartParser, JSONParser]

    def post(self, request):
        source_type = request.data.get("source_type")
        if source_type not in ("sap", "utility", "travel"):
            return Response({"error": "Invalid source_type"}, status=400)

        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"error": "No file uploaded"}, status=400)

        org = request.user.organisation
        if not org:
            return Response({"error": "User has no organisation"}, status=400)

        run = IngestionRun.objects.create(
            organisation=org,
            source_type=source_type,
            uploaded_by=request.user,
            raw_file=file_obj,
            raw_file_name=file_obj.name,
            status=IngestionRun.STATUS_PROCESSING,
        )

        try:
            content = file_obj.read().decode("utf-8-sig")  # strip BOM common in SAP exports

            parsers = {
                "sap": parse_sap_csv,
                "utility": parse_utility_csv,
                "travel": parse_travel_csv,
            }
            parsed_rows, parse_errors = parsers[source_type](content)

            with transaction.atomic():
                created = 0
                for row_data in parsed_rows:
                    EmissionRow.objects.create(
                        organisation=org,
                        ingestion_run=run,
                        **row_data,
                    )
                    created += 1

                for err in parse_errors:
                    IngestionError.objects.create(run=run, error_message=err)

                run.status = IngestionRun.STATUS_DONE
                run.row_count = created
                run.error_count = len(parse_errors)
                run.completed_at = datetime.now(timezone.utc)
                run.save()

        except Exception as e:
            run.status = IngestionRun.STATUS_FAILED
            run.error_message = str(e)
            run.save()
            return Response({"error": str(e), "run_id": str(run.id)}, status=500)

        return Response(IngestionRunSerializer(run).data, status=201)


class IngestionRunListView(generics.ListAPIView):
    serializer_class = IngestionRunSerializer

    def get_queryset(self):
        org = self.request.user.organisation
        qs = IngestionRun.objects.filter(organisation=org).select_related("uploaded_by")
        source = self.request.query_params.get("source_type")
        if source:
            qs = qs.filter(source_type=source)
        return qs


class IngestionRunDetailView(generics.RetrieveAPIView):
    serializer_class = IngestionRunDetailSerializer

    def get_queryset(self):
        return IngestionRun.objects.filter(organisation=self.request.user.organisation)


class EmissionRowListView(generics.ListAPIView):
    serializer_class = EmissionRowSerializer

    def get_queryset(self):
        org = self.request.user.organisation
        qs = EmissionRow.objects.filter(organisation=org).select_related("ingestion_run", "reviewed_by")

        scope = self.request.query_params.get("scope")
        status_filter = self.request.query_params.get("status")
        suspicious = self.request.query_params.get("suspicious")
        run_id = self.request.query_params.get("run_id")
        source = self.request.query_params.get("source_type")

        if scope:
            qs = qs.filter(scope=scope)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if suspicious == "true":
            qs = qs.filter(is_suspicious=True)
        if run_id:
            qs = qs.filter(ingestion_run_id=run_id)
        if source:
            qs = qs.filter(ingestion_run__source_type=source)
        return qs


class EmissionRowReviewView(APIView):
    """Approve, flag, or lock a row. Writes an AuditLog entry."""

    def patch(self, request, pk):
        try:
            row = EmissionRow.objects.get(pk=pk, organisation=request.user.organisation)
        except EmissionRow.DoesNotExist:
            return Response({"error": "Not found"}, status=404)

        if row.status == EmissionRow.STATUS_LOCKED:
            return Response({"error": "Row is locked for audit and cannot be modified"}, status=403)

        new_status = request.data.get("status")
        note = request.data.get("analyst_note", "")
        changed = {}

        if new_status and new_status != row.status:
            allowed = [EmissionRow.STATUS_APPROVED, EmissionRow.STATUS_FLAGGED,
                       EmissionRow.STATUS_PENDING, EmissionRow.STATUS_LOCKED]
            if new_status not in allowed:
                return Response({"error": "Invalid status"}, status=400)
            changed["status"] = [row.status, new_status]
            row.status = new_status
            row.reviewed_by = request.user
            row.reviewed_at = datetime.now(timezone.utc)
            if new_status == EmissionRow.STATUS_LOCKED:
                row.locked_at = datetime.now(timezone.utc)

        if note:
            changed["analyst_note"] = [row.analyst_note, note]
            row.analyst_note = note

        # Allow editing quantity (analyst correction)
        for field in ["quantity_kwh", "quantity_litres", "quantity_kg", "quantity_km", "co2e_tonnes"]:
            val = request.data.get(field)
            if val is not None:
                from decimal import Decimal
                new_val = Decimal(str(val))
                changed[field] = [str(getattr(row, field)), str(new_val)]
                setattr(row, field, new_val)

        row.save()
        AuditLog.objects.create(
            emission_row=row,
            user=request.user,
            action=new_status or "edited",
            changed_fields=changed,
            note=note,
        )
        return Response(EmissionRowSerializer(row).data)


class BulkLockView(APIView):
    """Lock all approved rows for a given ingestion run."""

    def post(self, request):
        run_id = request.data.get("run_id")
        org = request.user.organisation
        qs = EmissionRow.objects.filter(
            organisation=org,
            ingestion_run_id=run_id,
            status=EmissionRow.STATUS_APPROVED,
        )
        now = datetime.now(timezone.utc)
        count = qs.count()
        qs.update(status=EmissionRow.STATUS_LOCKED, locked_at=now)
        return Response({"locked": count})


class DashboardStatsView(APIView):
    def get(self, request):
        org = request.user.organisation
        rows = EmissionRow.objects.filter(organisation=org)

        from django.db.models import Sum, Count

        stats = {
            "total_rows": rows.count(),
            "pending": rows.filter(status="pending").count(),
            "approved": rows.filter(status="approved").count(),
            "flagged": rows.filter(status="flagged").count(),
            "locked": rows.filter(status="locked").count(),
            "suspicious": rows.filter(is_suspicious=True).count(),
            "by_scope": {
                "scope1": {
                    "count": rows.filter(scope=1).count(),
                    "co2e": float(rows.filter(scope=1).aggregate(t=Sum("co2e_tonnes"))["t"] or 0),
                },
                "scope2": {
                    "count": rows.filter(scope=2).count(),
                    "co2e": float(rows.filter(scope=2).aggregate(t=Sum("co2e_tonnes"))["t"] or 0),
                },
                "scope3": {
                    "count": rows.filter(scope=3).count(),
                    "co2e": float(rows.filter(scope=3).aggregate(t=Sum("co2e_tonnes"))["t"] or 0),
                },
            },
            "total_co2e": float(rows.aggregate(t=Sum("co2e_tonnes"))["t"] or 0),
            "recent_runs": IngestionRunSerializer(
                IngestionRun.objects.filter(organisation=org)[:5], many=True
            ).data,
        }
        return Response(stats)
