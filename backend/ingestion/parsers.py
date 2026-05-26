"""
Ingestion parsers for three source types.

SAP: flat-file CSV export (BAPI/AL11 style).
    Chosen over IDoc because IDoc requires a dedicated middleware layer (ALE/EDI)
    that most enterprises won't expose to a third-party SaaS. Flat-file exports
    via SAP transaction AL11 or downloaded from SAP Business Warehouse are the
    realistic path for a new SaaS onboarding an enterprise client.

Utility: CSV portal export.
    Most utility portals (E.ON, EDF, National Grid Electricity Distribution)
    offer a CSV download in their web portal. PDF bills were considered but
    add OCR complexity for marginal gain in a prototype. API access (e.g. Green
    Button / ESPI) exists for US utilities but penetration in enterprise is low
    and format varies by utility. CSV is the highest-coverage choice.

Travel (Navan/Concur): CSV report export.
    Navan (formerly TripActions) and Concur both offer scheduled CSV report
    exports. Their APIs require OAuth flows and per-client credentials that
    aren't realistic to wire up in 4 days. CSV reports from the travel admin
    portal are what finance/sustainability teams actually use.
"""

import csv
import io
import logging
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from dateutil import parser as dateparser

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Emission factors (DEFRA 2024 approximations - for estimation only)
# Auditors apply their own factors; we just give analysts a ballpark.
# ---------------------------------------------------------------------------

EF = {
    # Fuel (kg CO2e per litre)
    "diesel": Decimal("2.6391"),
    "petrol": Decimal("2.3113"),
    "natural_gas_litre": Decimal("2.0428"),
    # Electricity (kg CO2e per kWh) - UK grid average 2024
    "electricity_uk": Decimal("0.2073"),
    "electricity_eu": Decimal("0.2760"),
    "electricity_in": Decimal("0.7080"),   # India grid
    # Travel - kg CO2e per km per passenger
    "flight_economy_short": Decimal("0.2553"),  # <3h
    "flight_economy_long": Decimal("0.1956"),   # >6h
    "flight_business_long": Decimal("0.5868"),
    "hotel_night": Decimal("31.0"),  # kg CO2e per room-night
    "car_rental_km": Decimal("0.1700"),
    "taxi_km": Decimal("0.1490"),
    "train_km": Decimal("0.0410"),
}

# Airport to country mapping (top business travel airports)
AIRPORT_COUNTRY = {
    "LHR": "GB", "LGW": "GB", "MAN": "GB", "EDI": "GB",
    "CDG": "FR", "ORY": "FR",
    "FRA": "DE", "MUC": "DE", "TXL": "DE",
    "AMS": "NL",
    "JFK": "US", "LAX": "US", "ORD": "US", "SFO": "US", "BOS": "US",
    "DXB": "AE", "DOH": "QA",
    "SIN": "SG", "HKG": "HK",
    "BOM": "IN", "DEL": "IN", "BLR": "IN", "HYD": "IN",
    "NRT": "JP", "HND": "JP",
    "SYD": "AU", "MEL": "AU",
}

# Great-circle distances between common airport pairs (km)
# In production this would be a proper geo lookup
AIRPORT_DISTANCES = {
    frozenset(["LHR", "JFK"]): 5540,
    frozenset(["LHR", "CDG"]): 344,
    frozenset(["LHR", "FRA"]): 634,
    frozenset(["LHR", "DXB"]): 5489,
    frozenset(["LHR", "SIN"]): 10841,
    frozenset(["LHR", "BOM"]): 7191,
    frozenset(["LHR", "DEL"]): 6726,
    frozenset(["CDG", "JFK"]): 5831,
    frozenset(["FRA", "JFK"]): 6197,
    frozenset(["JFK", "LAX"]): 3983,
    frozenset(["JFK", "SFO"]): 4142,
    frozenset(["DXB", "BOM"]): 1937,
    frozenset(["SIN", "HKG"]): 2584,
    frozenset(["DEL", "BOM"]): 1148,
    frozenset(["BOM", "BLR"]): 840,
}

def get_flight_distance(origin, dest):
    key = frozenset([origin.upper(), dest.upper()])
    return AIRPORT_DISTANCES.get(key, None)


# ---------------------------------------------------------------------------
# Unit normalisation helpers
# ---------------------------------------------------------------------------

LITRE_CONVERSIONS = {
    "l": Decimal("1"),
    "ltr": Decimal("1"),
    "litre": Decimal("1"),
    "litres": Decimal("1"),
    "liter": Decimal("1"),
    "liters": Decimal("1"),
    "gal": Decimal("3.78541"),    # US gallon
    "gallon": Decimal("3.78541"),
    "uk_gal": Decimal("4.54609"), # Imperial gallon
    "m3": Decimal("1000"),
    "cbm": Decimal("1000"),
}

KWH_CONVERSIONS = {
    "kwh": Decimal("1"),
    "kw/h": Decimal("1"),
    "mwh": Decimal("1000"),
    "gwh": Decimal("1000000"),
    "kwh/month": Decimal("1"),  # treat as kwh, billing period tracked separately
}

def normalise_to_litres(quantity, unit):
    u = unit.lower().strip()
    factor = LITRE_CONVERSIONS.get(u)
    if factor is None:
        return None
    return quantity * factor

def normalise_to_kwh(quantity, unit):
    u = unit.lower().strip()
    factor = KWH_CONVERSIONS.get(u)
    if factor is None:
        return None
    return quantity * factor

def parse_decimal(value):
    if value is None:
        return None
    s = str(value).strip().replace(",", "").replace(" ", "")
    if not s or s in ("-", "N/A", "n/a", ""):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None

def parse_date(value):
    if not value:
        return None
    s = str(value).strip()
    # SAP commonly exports dates as YYYYMMDD or DD.MM.YYYY
    for fmt in ("%Y%m%d", "%d.%m.%Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    try:
        return dateparser.parse(s).date()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Suspicion heuristics
# ---------------------------------------------------------------------------

def check_suspicious(row_data, source_type):
    """Returns (is_suspicious, reason)."""
    reasons = []

    qty = row_data.get("quantity_original")
    if qty is not None:
        if qty <= 0:
            reasons.append("Non-positive quantity")
        if source_type == "utility" and qty > 500000:
            reasons.append("Electricity reading >500,000 kWh (possible unit mismatch)")
        if source_type == "sap" and qty > 100000:
            reasons.append("Fuel quantity >100,000 units (verify unit)")

    dt = row_data.get("activity_date")
    if dt:
        if isinstance(dt, date):
            future = dt > date.today()
            if future:
                reasons.append("Activity date is in the future")
            if dt.year < 2000:
                reasons.append("Activity date before year 2000")

    return bool(reasons), "; ".join(reasons)


# ---------------------------------------------------------------------------
# SAP Parser
# ---------------------------------------------------------------------------

SAP_FUEL_TYPE_MAP = {
    # SAP material/cost-element codes we'd expect from a fuel & procurement export
    # These would be in the client's chart of accounts; these are illustrative
    "B0001": "diesel",
    "B0002": "petrol",
    "B0003": "natural_gas",
    "B0010": "diesel",   # some orgs use different numbering
    "B0011": "petrol",
    "KRAF":  "diesel",   # German: Kraftstoff Diesel
    "BENZ":  "petrol",   # German: Benzin
    "ERDG":  "natural_gas",
    "HEL":   "heating_oil",
}

def parse_sap_row(row: dict, row_idx: int):
    """
    Parse one row from a SAP flat-file export.

    Expected columns (based on SAP MM60 / BAPI_MATERIAL_GETLIST exports
    and common AL11 flat-file formats):
      MANDT  - client (SAP mandant, irrelevant, we skip)
      WERKS  - plant code (maps to our site_code)
      LIFNR  - vendor number
      NAME1  - vendor name (sometimes in a joined export)
      BUDAT  - posting date (YYYYMMDD)
      MENGE  - quantity
      MEINS  - unit of measure (SAP internal UoM: L, KG, GAL, M3 ...)
      MATNR  - material number (maps to fuel type)
      BRTWR  - gross value (currency, for cost tracking, not emission calc)
      WAERS  - currency
      TXZ01  - material description (human-readable, may be in German)

    We also accept a simplified English export with column aliases.
    """
    errors = []

    # --- Date ---
    date_raw = row.get("BUDAT") or row.get("posting_date") or row.get("date")
    activity_date = parse_date(date_raw)
    if not activity_date:
        errors.append(f"Row {row_idx}: unparseable date '{date_raw}'")
        return None, errors

    # --- Site ---
    site_code = str(row.get("WERKS") or row.get("plant") or "").strip()

    # --- Vendor ---
    vendor_id = str(row.get("LIFNR") or row.get("vendor_id") or "").strip()
    vendor_name = str(row.get("NAME1") or row.get("vendor_name") or "").strip()

    # --- Quantity & unit ---
    qty_raw = parse_decimal(row.get("MENGE") or row.get("quantity"))
    unit_raw = str(row.get("MEINS") or row.get("unit") or "").strip()

    if qty_raw is None:
        errors.append(f"Row {row_idx}: missing quantity")
        return None, errors

    # --- Material / fuel type ---
    matnr = str(row.get("MATNR") or row.get("material") or "").strip().upper()
    desc = str(row.get("TXZ01") or row.get("description") or "").strip().lower()
    fuel_type = SAP_FUEL_TYPE_MAP.get(matnr)
    if not fuel_type:
        # Fallback: try to infer from German/English description
        if any(x in desc for x in ["diesel", "kraftstoff"]):
            fuel_type = "diesel"
        elif any(x in desc for x in ["benzin", "petrol", "gasoline"]):
            fuel_type = "petrol"
        elif any(x in desc for x in ["erdgas", "natural gas"]):
            fuel_type = "natural_gas"
        else:
            fuel_type = "unknown"

    # --- Normalise to litres ---
    quantity_litres = normalise_to_litres(qty_raw, unit_raw)

    # --- CO2e estimate ---
    co2e = None
    ef_source = ""
    if quantity_litres and fuel_type in EF:
        co2e = quantity_litres * EF[fuel_type] / Decimal("1000")  # kg -> tonnes
        ef_source = "DEFRA 2024 (estimate)"

    parsed = {
        "scope": 1,
        "category": "fuel combustion",
        "emission_type": f"fuel:{fuel_type}",
        "activity_date": activity_date,
        "site_code": site_code,
        "vendor_id": vendor_id,
        "vendor_name": vendor_name,
        "quantity_original": qty_raw,
        "unit_original": unit_raw,
        "quantity_litres": quantity_litres,
        "co2e_tonnes": co2e,
        "emission_factor_source": ef_source,
        "raw_source_data": row,
        "source_row_index": row_idx,
    }

    susp, reason = check_suspicious(parsed, "sap")
    parsed["is_suspicious"] = susp
    parsed["suspicious_reason"] = reason

    return parsed, errors


def parse_sap_csv(file_content: str):
    """Parse a full SAP CSV export. Returns (rows, errors)."""
    results = []
    all_errors = []
    reader = csv.DictReader(io.StringIO(file_content))
    for i, row in enumerate(reader, start=1):
        parsed, errs = parse_sap_row(dict(row), i)
        all_errors.extend(errs)
        if parsed:
            results.append(parsed)
    return results, all_errors


# ---------------------------------------------------------------------------
# Utility / Electricity Parser
# ---------------------------------------------------------------------------

def parse_utility_row(row: dict, row_idx: int):
    """
    Parse one row from a utility portal CSV export.

    Based on typical exports from:
    - E.ON (UK) portal: meter_id, period_start, period_end, kwh, tariff, cost
    - EDF Business Portal: account_no, site, start_date, end_date, consumption_kwh
    - Green Button ESPI (US): not handled here - different format
    
    We normalise billing periods: a bill from Jan 15 to Feb 12 gets recorded
    with activity_date = period_start, billing_period_start/end preserved.
    """
    errors = []

    # --- Meter / site ---
    meter_id = str(row.get("meter_id") or row.get("meter_number") or row.get("account_no") or "").strip()
    site_name = str(row.get("site_name") or row.get("site") or row.get("location") or "").strip()
    country = str(row.get("country") or "GB").strip()

    # --- Billing period ---
    start_raw = row.get("period_start") or row.get("start_date") or row.get("from_date")
    end_raw = row.get("period_end") or row.get("end_date") or row.get("to_date")
    period_start = parse_date(start_raw)
    period_end = parse_date(end_raw)

    if not period_start:
        errors.append(f"Row {row_idx}: unparseable period_start '{start_raw}'")
        return None, errors

    activity_date = period_start  # canonical date = billing start

    # --- Consumption ---
    qty_raw = parse_decimal(row.get("consumption_kwh") or row.get("kwh") or row.get("usage") or row.get("quantity"))
    unit_raw = str(row.get("unit") or "kWh").strip()

    if qty_raw is None:
        errors.append(f"Row {row_idx}: missing consumption value")
        return None, errors

    # Normalise to kWh
    quantity_kwh = normalise_to_kwh(qty_raw, unit_raw)
    if quantity_kwh is None:
        # Try treating raw value as kWh if unit is unrecognised
        quantity_kwh = qty_raw
        errors.append(f"Row {row_idx}: unrecognised unit '{unit_raw}', assuming kWh")

    # --- CO2e ---
    country_upper = country.upper()
    if country_upper in ("IN", "IND"):
        ef = EF["electricity_in"]
    elif country_upper in ("US", "USA", "CA"):
        ef = EF["electricity_eu"]
    else:
        ef = EF["electricity_uk"]

    co2e = quantity_kwh * ef / Decimal("1000")
    ef_source = f"DEFRA 2024 grid average ({country})"

    parsed = {
        "scope": 2,
        "category": "purchased electricity",
        "emission_type": "electricity:grid",
        "activity_date": activity_date,
        "billing_period_start": period_start,
        "billing_period_end": period_end,
        "site_code": meter_id,
        "site_name": site_name,
        "country": country,
        "quantity_original": qty_raw,
        "unit_original": unit_raw,
        "quantity_kwh": quantity_kwh,
        "co2e_tonnes": co2e,
        "emission_factor_source": ef_source,
        "raw_source_data": row,
        "source_row_index": row_idx,
    }

    susp, reason = check_suspicious(parsed, "utility")
    parsed["is_suspicious"] = susp
    parsed["suspicious_reason"] = reason

    return parsed, errors


def parse_utility_csv(file_content: str):
    results = []
    all_errors = []
    reader = csv.DictReader(io.StringIO(file_content))
    for i, row in enumerate(reader, start=1):
        parsed, errs = parse_utility_row(dict(row), i)
        all_errors.extend(errs)
        if parsed:
            results.append(parsed)
    return results, all_errors


# ---------------------------------------------------------------------------
# Corporate Travel Parser
# ---------------------------------------------------------------------------

TRAVEL_CATEGORY_MAP = {
    "air": "travel:air",
    "flight": "travel:air",
    "hotel": "travel:hotel",
    "accommodation": "travel:hotel",
    "car": "travel:car",
    "car_rental": "travel:car",
    "taxi": "travel:taxi",
    "ground": "travel:ground",
    "rail": "travel:rail",
    "train": "travel:rail",
}

def parse_travel_row(row: dict, row_idx: int):
    """
    Parse one row from a Navan/Concur travel expense report CSV.

    Navan's admin export (Settings > Reports > Trip Report) includes:
      trip_id, traveller_name, traveller_email, trip_date, segment_type,
      origin, destination, class_of_service, distance_km, total_cost, currency

    Concur's Expense Report CSV includes similar columns but uses different names:
      TransactionDate, ExpenseType, Description, VendorName, Amount, Currency,
      plus custom fields for travel details.

    We handle both by checking multiple column aliases.
    """
    errors = []

    # --- Date ---
    date_raw = (row.get("trip_date") or row.get("TransactionDate")
                or row.get("travel_date") or row.get("date"))
    activity_date = parse_date(date_raw)
    if not activity_date:
        errors.append(f"Row {row_idx}: unparseable date '{date_raw}'")
        return None, errors

    # --- Segment type ---
    seg_raw = str(row.get("segment_type") or row.get("ExpenseType") or row.get("category") or "").strip().lower()
    category_key = None
    for key in TRAVEL_CATEGORY_MAP:
        if key in seg_raw:
            category_key = key
            break
    if not category_key:
        category_key = "air"  # default if unrecognisable

    emission_type = TRAVEL_CATEGORY_MAP[category_key]

    # --- Origin / Destination (flights) ---
    origin = str(row.get("origin") or row.get("Origin") or "").strip().upper()
    destination = str(row.get("destination") or row.get("Destination") or "").strip().upper()

    # --- Class of service ---
    travel_class = str(row.get("class_of_service") or row.get("class") or "economy").strip().lower()

    # --- Travellers ---
    traveller_count = int(parse_decimal(row.get("traveller_count") or row.get("pax") or "1") or 1)

    # --- Distance ---
    dist_raw = parse_decimal(row.get("distance_km") or row.get("distance") or row.get("Distance"))
    quantity_km = None

    if emission_type == "travel:air":
        if dist_raw:
            quantity_km = dist_raw
        elif origin and destination:
            quantity_km = get_flight_distance(origin, destination)
            if quantity_km:
                quantity_km = Decimal(str(quantity_km))
            else:
                errors.append(f"Row {row_idx}: no distance for {origin}-{destination}, CO2e will be null")

    # --- Hotel nights ---
    quantity_original = None
    unit_original = ""
    if emission_type == "travel:hotel":
        nights_raw = parse_decimal(row.get("nights") or row.get("quantity") or "1")
        quantity_original = nights_raw or Decimal("1")
        unit_original = "nights"
    elif dist_raw:
        quantity_original = dist_raw
        unit_original = "km"
    else:
        quantity_original = Decimal("1")
        unit_original = "trip"

    # --- CO2e ---
    co2e = None
    ef_source = ""
    if emission_type == "travel:air" and quantity_km:
        is_long = quantity_km > 3700  # ICAO short-haul threshold
        if "business" in travel_class or "first" in travel_class:
            ef = EF["flight_business_long"] if is_long else EF["flight_economy_short"] * Decimal("3")
        else:
            ef = EF["flight_economy_long"] if is_long else EF["flight_economy_short"]
        co2e = quantity_km * ef * traveller_count / Decimal("1000")
        ef_source = "DEFRA 2024 aviation"

    elif emission_type == "travel:hotel":
        nights = quantity_original or Decimal("1")
        co2e = nights * EF["hotel_night"] / Decimal("1000")
        ef_source = "DEFRA 2024 hotels"

    elif emission_type == "travel:car" and quantity_km:
        co2e = quantity_km * EF["car_rental_km"] / Decimal("1000")
        ef_source = "DEFRA 2024 car hire"

    elif emission_type == "travel:taxi" and quantity_km:
        co2e = quantity_km * EF["taxi_km"] / Decimal("1000")
        ef_source = "DEFRA 2024 taxi"

    elif emission_type == "travel:rail" and quantity_km:
        co2e = quantity_km * EF["train_km"] / Decimal("1000")
        ef_source = "DEFRA 2024 rail"

    parsed = {
        "scope": 3,
        "category": "business travel",
        "emission_type": emission_type,
        "activity_date": activity_date,
        "origin": origin,
        "destination": destination,
        "travel_class": travel_class,
        "traveller_count": traveller_count,
        "quantity_original": quantity_original,
        "unit_original": unit_original,
        "quantity_km": quantity_km,
        "co2e_tonnes": co2e,
        "emission_factor_source": ef_source,
        "raw_source_data": row,
        "source_row_index": row_idx,
    }

    susp, reason = check_suspicious(parsed, "travel")
    parsed["is_suspicious"] = susp
    parsed["suspicious_reason"] = reason

    return parsed, errors


def parse_travel_csv(file_content: str):
    results = []
    all_errors = []
    reader = csv.DictReader(io.StringIO(file_content))
    for i, row in enumerate(reader, start=1):
        parsed, errs = parse_travel_row(dict(row), i)
        all_errors.extend(errs)
        if parsed:
            results.append(parsed)
    return results, all_errors
