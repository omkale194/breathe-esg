# TRADEOFFS — Three Things I Deliberately Did Not Build

---

## 1. Re-ingestion deduplication

**What it is:** Detecting when a user uploads the same file (or overlapping data) twice and preventing duplicate rows from entering the review queue.

**Why I skipped it:** Deduplication requires a definition of "same row" that is non-trivial. For SAP data, is it the same posting date + plant + material + quantity? What if the client re-exports with a corrected quantity? For utility data, is it the same meter + billing period? What if the utility reissues a bill? These are business rules that belong in a conversation with the PM and client, not in a first prototype.

**What happens instead:** A second upload creates a new `IngestionRun` with new `EmissionRow` records. The analyst can see this in the Ingestion Runs tab — duplicate runs on the same date with the same filename are visible. They can then flag or delete rows manually.

**How I'd build it:** Hash the canonical fields per source type (e.g. for SAP: `WERKS + BUDAT + MATNR + MENGE`). On ingest, check for existing rows with the same hash in the same org. Surface conflicts to the analyst rather than silently dropping or replacing.

---

## 2. Spend-based Scope 3 Category 1 (purchased goods & services)

**What it is:** SAP procurement data includes vendor invoices for non-fuel purchases — raw materials, services, equipment. Under GHG Protocol Scope 3, Category 1, these should be converted to emissions using either spend-based factors (e.g. DEFRA's spend-based emission factors by sector) or supplier-specific data.

**Why I skipped it:** The parser currently handles SAP fuel rows only (MATNR matching known fuel codes). Non-fuel procurement rows are not ingested. Spend-based emission factors require knowing the economic sector of the spend, which isn't directly in SAP — you'd need a mapping from GL account or cost element to SIC/NACE code, then to an emission factor. This is a significant data modelling problem on its own.

**What happens instead:** Non-fuel SAP rows are silently skipped (parser returns None for unknown material types). A real deployment would surface these as `IngestionError` records flagged as "unknown material — manual categorisation required."

**How I'd build it:** Add a `MaterialCategoryMapping` table (org-specific MATNR → emission category), a spend-based factor table keyed by NACE code + year, and a separate ingestion path for procurement vs. fuel.

---

## 3. Auditor export / reporting output

**What it is:** A structured export (CSV, Excel, or PDF) of locked rows that auditors can import into their own systems, or a read-only auditor login with a filtered view.

**Why I skipped it:** The assignment says "approve rows before they're locked for audit" — the question is what happens after locking. I built the locking mechanism and audit trail, but not the downstream hand-off. Building a good auditor report requires knowing which standard they're auditing against (GHG Protocol, ISO 14064, CDP, etc.), which determines column names, units, and groupings.

**What happens instead:** Locked rows are queryable via the API with `?status=locked`. An auditor with API access could pull them directly, or an admin could download via Django admin.

**How I'd build it:** A `POST /reports/generate/` endpoint that accepts a date range and scope filter, runs the aggregation, and returns a pre-formatted Excel file with separate sheets for Scope 1, 2, 3 — locked rows only, with full audit trail per row. This is straightforward with openpyxl but needs stakeholder input on the output format first.
