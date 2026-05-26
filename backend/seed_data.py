"""
Seed script: creates demo org, users, and realistic sample data for all 3 source types.
Run: python seed_data.py
"""
import os
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

import csv, io
from decimal import Decimal
from datetime import date, timedelta
from core.models import Organisation, User, SiteLookup
from ingestion.parsers import parse_sap_csv, parse_utility_csv, parse_travel_csv
from core.models import IngestionRun, EmissionRow, IngestionError
from django.utils import timezone

# --- Org & Users ---
org, _ = Organisation.objects.get_or_create(name="Acme Manufacturing Ltd", slug="acme")

admin_user, _ = User.objects.get_or_create(username="admin", defaults={
    "email": "admin@acme.com", "first_name": "Admin", "last_name": "User",
    "organisation": org, "role": "admin", "is_staff": True, "is_superuser": True,
})
admin_user.set_password("admin123")
admin_user.save()

analyst, _ = User.objects.get_or_create(username="analyst", defaults={
    "email": "analyst@acme.com", "first_name": "Sarah", "last_name": "Chen",
    "organisation": org, "role": "analyst",
})
analyst.set_password("analyst123")
analyst.save()

# --- Site Lookup ---
sites = [
    ("DE01", "Munich Plant", "DE", "factory"),
    ("DE02", "Frankfurt Warehouse", "DE", "warehouse"),
    ("GB01", "London HQ", "GB", "office"),
    ("GB02", "Manchester Depot", "GB", "warehouse"),
    ("IN01", "Pune Factory", "IN", "factory"),
]
for code, name, country, stype in sites:
    SiteLookup.objects.get_or_create(organisation=org, code=code,
        defaults={"name": name, "country": country, "site_type": stype})

print("Org, users, and sites created.")

# --- SAP Sample Data ---
# Realistic: SAP MM60 flat-file export. German headers, YYYYMMDD dates,
# SAP internal UoM codes (L = litres, M3 = cubic metres, GAL = US gallons).
# Plant codes match our SiteLookup. MATNR from client's chart of accounts.
SAP_CSV = """MANDT,WERKS,LIFNR,NAME1,BUDAT,MENGE,MEINS,MATNR,TXZ01,BRTWR,WAERS
100,DE01,LIEFDE001,Shell Deutschland GmbH,20240115,8500.000,L,B0001,Kraftstoff Diesel,12750.00,EUR
100,DE01,LIEFDE001,Shell Deutschland GmbH,20240215,9200.000,L,B0001,Kraftstoff Diesel,13800.00,EUR
100,DE02,LIEFDE002,Aral AG,20240115,3200.000,L,B0002,Benzin Super,5120.00,EUR
100,DE02,LIEFDE002,Aral AG,20240215,2900.000,L,B0002,Benzin Super,4640.00,EUR
100,GB01,LIEFGB001,BP UK Ltd,20240110,1200.000,L,B0001,Diesel Fuel,2040.00,GBP
100,GB01,LIEFGB001,BP UK Ltd,20240210,980.000,L,B0001,Diesel Fuel,1666.00,GBP
100,IN01,LIEFIN001,Indian Oil Corporation,20240120,15000.000,L,B0001,HSD Diesel,1125000.00,INR
100,DE01,LIEFDE003,E.ON Erdgas GmbH,20240131,4200.000,M3,B0003,Erdgas,3360.00,EUR
100,DE01,LIEFDE001,Shell Deutschland GmbH,20240315,11000.000,L,B0001,Kraftstoff Diesel,16500.00,EUR
100,GB02,LIEFGB002,Esso UK Ltd,20240305,2100.000,L,B0001,Diesel,3570.00,GBP
100,DE01,LIEFDE001,Shell Deutschland GmbH,20240415,8800.000,L,B0001,Kraftstoff Diesel,13200.00,EUR
100,IN01,LIEFIN001,Indian Oil Corporation,20240315,18000.000,L,B0001,HSD Diesel,1350000.00,INR
"""

run_sap = IngestionRun.objects.create(
    organisation=org, source_type="sap", uploaded_by=admin_user,
    raw_file_name="SAP_MM60_Export_Q1_2024.csv", status="processing"
)
rows, errs = parse_sap_csv(SAP_CSV)
for r in rows:
    EmissionRow.objects.create(organisation=org, ingestion_run=run_sap, **r)
for e in errs:
    IngestionError.objects.create(run=run_sap, error_message=e)
run_sap.status = "done"
run_sap.row_count = len(rows)
run_sap.error_count = len(errs)
run_sap.completed_at = timezone.now()
run_sap.save()
print(f"SAP: {len(rows)} rows, {len(errs)} errors")

# --- Utility Sample Data ---
# Realistic: E.ON UK Business Portal CSV export format.
# Billing periods don't align with calendar months (common).
# kWh values reflect typical manufacturing/office consumption.
UTILITY_CSV = """meter_id,site_name,country,period_start,period_end,consumption_kwh,unit,tariff,cost_gbp
GB_DE01_METER_001,Munich Plant Main,DE,2024-01-05,2024-02-04,285000,kWh,industrial,28500.00
GB_DE01_METER_001,Munich Plant Main,DE,2024-02-05,2024-03-06,312000,kWh,industrial,31200.00
GB_DE01_METER_002,Munich Plant Annex,DE,2024-01-10,2024-02-09,45000,kWh,sme,4500.00
GB_DE01_METER_002,Munich Plant Annex,DE,2024-02-10,2024-03-11,48000,kWh,sme,4800.00
GB_GB01_METER_001,London HQ Floors 1-5,GB,2024-01-15,2024-02-14,38000,kWh,business,7220.00
GB_GB01_METER_001,London HQ Floors 1-5,GB,2024-02-15,2024-03-14,35500,kWh,business,6745.00
GB_GB02_METER_001,Manchester Depot,GB,2024-01-08,2024-02-07,22000,kWh,sme,4180.00
GB_GB02_METER_001,Manchester Depot,GB,2024-02-08,2024-03-07,19500,kWh,sme,3705.00
IN01_METER_001,Pune Factory Block A,IN,2024-01-01,2024-01-31,420000,kWh,industrial,2100000.00
IN01_METER_001,Pune Factory Block A,IN,2024-02-01,2024-02-29,395000,kWh,industrial,1975000.00
IN01_METER_002,Pune Factory Block B,IN,2024-01-01,2024-01-31,180000,kWh,industrial,900000.00
"""

run_util = IngestionRun.objects.create(
    organisation=org, source_type="utility", uploaded_by=analyst,
    raw_file_name="EON_Portal_Export_Jan_Mar_2024.csv", status="processing"
)
rows, errs = parse_utility_csv(UTILITY_CSV)
for r in rows:
    EmissionRow.objects.create(organisation=org, ingestion_run=run_util, **r)
for e in errs:
    IngestionError.objects.create(run=run_util, error_message=e)
run_util.status = "done"
run_util.row_count = len(rows)
run_util.error_count = len(errs)
run_util.completed_at = timezone.now()
run_util.save()
print(f"Utility: {len(rows)} rows, {len(errs)} errors")

# --- Travel Sample Data ---
# Realistic: Navan Trip Report CSV (Settings > Reports > Trip Report).
# Includes flights (with IATA codes), hotels, car rental, and rail.
# Some rows have no distance (Navan doesn't always calculate) to test our fallback.
TRAVEL_CSV = """trip_id,traveller_name,traveller_email,trip_date,segment_type,origin,destination,class_of_service,distance_km,nights,traveller_count,total_cost,currency
T2401001,James Wright,j.wright@acme.com,2024-01-22,flight,LHR,JFK,economy,,1,5540,USD
T2401001,James Wright,j.wright@acme.com,2024-01-25,flight,JFK,LHR,economy,,1,5540,USD
T2401002,Priya Sharma,p.sharma@acme.com,2024-01-15,flight,BOM,LHR,business,,1,7191,GBP
T2401002,Priya Sharma,p.sharma@acme.com,2024-01-22,flight,LHR,BOM,business,,1,7191,GBP
T2401003,Chen Wei,c.wei@acme.com,2024-02-05,flight,LHR,CDG,economy,344,1,420,EUR
T2401003,Chen Wei,c.wei@acme.com,2024-02-05,hotel,CDG,CDG,economy,,2,1,580,EUR
T2401003,Chen Wei,c.wei@acme.com,2024-02-07,flight,CDG,LHR,economy,344,1,410,EUR
T2401004,Ananya Iyer,a.iyer@acme.com,2024-01-10,flight,DEL,BOM,economy,1148,1,8500,INR
T2401004,Ananya Iyer,a.iyer@acme.com,2024-01-10,hotel,BOM,BOM,economy,,1,1,7200,INR
T2401005,Mark Thompson,m.thompson@acme.com,2024-02-12,flight,LHR,FRA,economy,634,1,380,EUR
T2401005,Mark Thompson,m.thompson@acme.com,2024-02-12,hotel,FRA,FRA,economy,,1,1,145,EUR
T2401005,Mark Thompson,m.thompson@acme.com,2024-02-14,car_rental,FRA,FRA,economy,250,1,210,EUR
T2401005,Mark Thompson,m.thompson@acme.com,2024-02-14,flight,FRA,LHR,economy,634,1,290,EUR
T2401006,Sarah Chen,s.chen@acme.com,2024-03-01,rail,LHR,MAN,economy,310,1,185,GBP
T2401007,Dev Patel,d.patel@acme.com,2024-03-15,flight,BLR,DEL,economy,,1,9200,INR
T2401007,Dev Patel,d.patel@acme.com,2024-03-15,taxi,DEL,DEL,economy,45,1,800,INR
"""

run_travel = IngestionRun.objects.create(
    organisation=org, source_type="travel", uploaded_by=analyst,
    raw_file_name="Navan_Trip_Report_Q1_2024.csv", status="processing"
)
rows, errs = parse_travel_csv(TRAVEL_CSV)
for r in rows:
    EmissionRow.objects.create(organisation=org, ingestion_run=run_travel, **r)
for e in errs:
    IngestionError.objects.create(run=run_travel, error_message=e)
run_travel.status = "done"
run_travel.row_count = len(rows)
run_travel.error_count = len(errs)
run_travel.completed_at = timezone.now()
run_travel.save()
print(f"Travel: {len(rows)} rows, {len(errs)} errors")

print("\nSeed complete.")
print("Login: admin / admin123 (admin role)")
print("Login: analyst / analyst123 (analyst role)")
