# DATA MODEL — Breathe ESG Prototype

## Overview

The schema is built around one central question: **where did this number come from, who touched it, and can an auditor verify it?**

## Entity Hierarchy

```
Organisation
  └── User (role: admin | analyst | viewer)
  └── SiteLookup (plant code → name, country)
  └── IngestionRun (one per file upload)
        └── IngestionError (row-level parse failures)
        └── EmissionRow (one normalised record per source row)
              └── AuditLog (append-only change history)
```

## Multi-Tenancy

Every table with business data carries a hard `organisation` FK. Django querysets in all views filter by `request.user.organisation` before anything else. There is no shared data between tenants. UUID primary keys prevent ID enumeration across tenants.

Chose FK-per-table over Postgres RLS because Django ORM naturally enforces it and RLS adds complexity not warranted in a 4-day prototype. RLS is the right upgrade path.

## Source-of-Truth Tracking

`EmissionRow.ingestion_run` → `IngestionRun` gives you:
- Which file produced this row (`raw_file_name`, `raw_file`)
- Who uploaded it (`uploaded_by`)
- When (`created_at`, `completed_at`)

`EmissionRow.raw_source_data` stores the verbatim parsed dict from the CSV row. Even if parser logic changes, the original data is preserved and can be re-parsed.

`EmissionRow.source_row_index` stores the line number in the source file.

## Scope 1/2/3 Assignment

Assignment is deterministic at parse time:

| Source | Scope | Rationale |
|--------|-------|-----------|
| SAP fuel (diesel, petrol, gas) | 1 | Direct combustion in owned/operated assets |
| Utility electricity | 2 | Purchased energy, location-based method |
| Travel (all modes) | 3 | GHG Protocol Scope 3 Category 6 (business travel) |

Analysts can override scope via the review interface.

## Unit Normalisation

Original values are always preserved (`quantity_original`, `unit_original`). Normalised values computed at ingest:

| Field | Used for | Conversions |
|-------|----------|-------------|
| `quantity_kwh` | Electricity | kWh, MWh, GWh → kWh |
| `quantity_litres` | Liquid fuels | L, US gal, UK gal, m³ → litres |
| `quantity_kg` | Mass | kg, tonnes → kg |
| `quantity_km` | Travel distance | km; IATA pair lookup for missing distances |

CO₂e estimated using DEFRA 2024 factors. `emission_factor_source` records which factor set was applied. Auditors apply their own factors — our estimate is a review aid only.

## Review Workflow

```
PENDING → APPROVED → LOCKED (immutable)
PENDING → FLAGGED  → PENDING (analyst resolves)
```

LOCKED rows cannot be modified via the API. This is the audit boundary. Bulk lock via `POST /emissions/bulk-lock/`.

## Audit Trail

`AuditLog` is append-only. Every change creates a new entry with user, action, changed_fields (before/after), note, timestamp. Never updated, only inserted.

## Billing Period Handling

Utility bills don't align with calendar months. We store:
- `activity_date` = billing_period_start (canonical for sorting)
- `billing_period_start` and `billing_period_end` separately

## Indexes

```
(organisation, status)       — Review queue (most common query)
(organisation, scope)        — Scope breakdown
(organisation, activity_date) — Time-range queries
(ingestion_run)              — Per-upload queries
(is_suspicious)              — Suspicious filter
```

## Known Gaps (would fix in production)

- Re-ingestion deduplication: second upload of same file creates duplicates
- Emission factor versioning: factors should be in a versioned table
- Soft delete: CASCADE on EmissionRow would destroy audit logs
- Postgres RLS: replace app-level org filtering with DB policy
