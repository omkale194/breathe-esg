# DECISIONS — Breathe ESG Prototype

Every ambiguity I resolved, why, and what I'd ask the PM if I could.

---

## SAP: Flat-file CSV over IDoc or OData

**Chose:** SAP flat-file CSV export (AL11 / MM60 style)

**Why:** IDoc requires an ALE/EDI middleware stack (SAP PI/PO or BTP Integration Suite) that a new SaaS client will not expose to a third party. OData (SAP Fiori / Gateway) requires per-client OAuth setup and SAP BASIS involvement. Flat-file exports are what sustainability leads actually have access to — they download from SAP Business Warehouse or ask an SAP admin to schedule an AL11 dump.

**What I handled:** MM60-style procurement/fuel export with WERKS (plant), LIFNR/NAME1 (vendor), BUDAT (posting date in YYYYMMDD), MENGE/MEINS (quantity + SAP UoM), MATNR/TXZ01 (material code + description, sometimes in German).

**What I ignored:** MM purchase orders vs. goods receipts distinction (BWART movement type), cost center splits, partial deliveries. In production, you'd want to filter by BWART = 101 (goods receipt) not 201 (goods issue) to avoid double-counting.

**What I'd ask the PM:** Does the client use SAP ECC or S/4HANA? What movement types are in scope? Do they have a BW report we can clone, or are we building the extract from scratch?

---

## Utility: Portal CSV over PDF or Green Button API

**Chose:** CSV portal export

**Why:** PDF bill parsing requires OCR and layout assumptions that break across every utility's bill format. Green Button / ESPI API has good US penetration but poor enterprise uptake in UK/EU. Every major UK utility (E.ON, EDF, Octopus, British Gas Business) offers a CSV download from their web portal. This is what facilities teams actually use.

**Format I modelled on:** E.ON UK Business Portal export — meter_id, site_name, period_start, period_end, consumption_kwh, tariff, cost.

**What I ignored:** Half-hourly (HH) meter data (which would give 17,520 rows/meter/year — useful for demand analysis but overkill for carbon reporting). Reactive power charges. TUoS/DUoS charges. Embedded generation / export.

**Billing period handling:** Bills don't align with calendar months. I preserve both `billing_period_start/end` and use `period_start` as the canonical `activity_date`. I do not split consumption across months — that's a reporting layer decision, not an ingestion decision.

**What I'd ask the PM:** Are any sites on HH metering? Do we need to handle multiple meters per site (sub-metering)? Is the client in multiple countries (grid emission factors differ significantly — India is 3.4x UK)?

---

## Travel: CSV report over API

**Chose:** Navan/Concur CSV trip report export

**Why:** Navan and Concur both offer OAuth APIs but require per-client credential setup and a callback URL — not viable in 4 days of prototyping. Both platforms let travel admins download CSV trip reports from their admin portals. This is the realistic path for initial onboarding.

**Navan export columns I modelled:** trip_id, traveller_name, traveller_email, trip_date, segment_type (flight/hotel/car/rail/taxi), origin, destination, class_of_service, distance_km.

**Flight distance handling:** Navan sometimes omits distance. I built a lookup table of ~20 common airport pairs and fall back to it when distance_km is missing. If neither is available, co2e_tonnes is null and the row is still created — the analyst sees it needs attention.

**What I ignored:** Rail within Europe (Eurostar etc.) — handled structurally but emission factors not tuned. Ride-hailing (Uber for Business) — treat as taxi. Personal car mileage claims — different input (expense report vs. trip report).

**What I'd ask the PM:** Is Navan or Concur the platform? Do employees book outside the platform (direct with airlines)? Are mileage claims in scope (Scope 3 Category 6 includes employee-owned vehicle use)?

---

## Ingestion mechanism: file upload over API pull

**Chose:** File upload (multipart form)

**Why:** For a 4-day prototype with a new client, file upload is faster to implement, easier for the client to test, and avoids credential management for three different external systems simultaneously. The structure supports adding a scheduled pull later — `IngestionRun` already has `source_type` and could accept a `pull_config` instead of a `raw_file`.

---

## Authentication: JWT over session auth

**Chose:** JWT (djangorestframework-simplejwt)

**Why:** React SPA calling a Django REST API — JWT is the standard choice. Session auth requires CSRF handling across origins which adds friction. Tokens stored in localStorage (acceptable for a prototype; httpOnly cookies would be the production upgrade).

---

## Database: SQLite over Postgres

**Chose:** SQLite for prototype

**Why:** Zero infrastructure to manage locally. Settings already structured for easy swap (one line in DATABASES). For deployment on Render/Railway, I'd swap to Postgres.

---

## What I'd ask the PM (overall)

1. What year are we reporting for? Emission factors change annually.
2. Is this market-based or location-based for Scope 2? (Affects whether we need to track REGOs/RECs)
3. Which reporting standard — GHG Protocol, ISO 14064, TCFD, or a specific national framework?
4. Do procurement rows from SAP count as Scope 3 Category 1? If so, we need spend-based or supplier-specific factors — neither of which is in a standard SAP export.
5. What does "locked for auditors" actually mean in their workflow — do auditors log into this system, or do they receive a data export?
