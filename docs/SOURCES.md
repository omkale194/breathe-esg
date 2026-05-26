# SOURCES — What I Researched For Each Data Source

---

## 1. SAP — Fuel & Procurement

### What I researched

SAP stores materials-related data across several modules. For a fuel and procurement use case, the relevant transaction is **MM60** (inventory turnover) or a direct BAPI/BW query. I looked at:

- SAP AL11 flat-file export format (tab or comma separated, configurable)
- BAPI_MATERIAL_GETLIST and BAPI_GOODSMVT_GETDETAIL documentation
- Common SAP UoM codes: `L` (litres), `KG`, `M3`, `GAL`, `ST` (Stück/piece)
- SAP date format: BUDAT (Buchungsdatum) is almost always `YYYYMMDD` in flat exports
- German column headers: SAP is a German company and many standard reports ship with German labels (`MENGE` = Menge = quantity, `MEINS` = Mengeneinheit = unit of measure, `WERKS` = Werk = plant, `LIFNR` = Lieferantennummer = vendor number)
- Material number (MATNR) is alphanumeric and client-specific — there is no universal fuel type code

### What I learned

SAP exports are genuinely messy. A real client export might have:
- BOM (Byte Order Mark) at the start of the file (I handle this with `utf-8-sig` decode)
- Trailing spaces in string fields
- Decimal comma (`8.500,00`) in German locale exports (I handle by stripping commas before Decimal parsing)
- Mixed UoMs in the same file (some rows in litres, some in m³)
- Plant codes that are meaningless without a lookup table (hence `SiteLookup` model)
- German material descriptions (`Kraftstoff Diesel`, `Benzin Super`, `Erdgas`)

### Why my sample data looks the way it does

I modelled a German manufacturing company (Acme) with plants in DE (Munich, Frankfurt), GB (London, Manchester), and IN (Pune). SAP client code 100 is the default development client. LIFNR codes follow SAP convention (alphanumeric, up to 10 chars). BUDAT dates are YYYYMMDD. MEINS uses SAP internal codes (`L` not `litres`). German material descriptions appear in DE plant rows.

The sample includes M3 for natural gas (cubic metres is the standard SAP UoM for gas in Germany) and GAL was omitted but the parser handles it.

### What would break in a real deployment

- **MATNR mapping**: The SAP_FUEL_TYPE_MAP I hardcoded would need to be populated per-client. A real client would need to provide their chart of accounts or we'd need an analyst to do a one-time mapping exercise.
- **Movement type (BWART)**: Without filtering to BWART=101 (goods receipt), the export might include returns, transfers, and reversals — all of which would distort emission totals.
- **Decimal locale**: A proper implementation needs locale detection or a client-level setting.
- **Multi-company-code exports**: Large enterprises may consolidate across multiple SAP clients — the MANDT field would be non-trivial.

---

## 2. Utility / Electricity

### What I researched

- E.ON UK Business Portal CSV export format (publicly documented in their help centre)
- EDF Business Portal export format
- Green Button / ESPI XML standard (US NIST/DOE standard for utility data)
- UK smart meter data format (SMETS2 — half-hourly readings, separate from billing data)
- Tariff structures: standing charge + unit rate (most SME contracts), TUoS/DUoS embedded network charges, time-of-use (ToU) for large industrial consumers

### What I learned

E.ON UK's portal exports with headers: `Account Number`, `Site Name`, `Meter Number`, `Start Date`, `End Date`, `kWh`, `Cost (excl VAT)`. EDF uses slightly different names. I unified these under common aliases in the parser.

Billing periods are not calendar months. A January bill typically runs 15th Jan to 14th Feb. This is because meter readers can only read so many meters per day. The `billing_period_start` / `billing_period_end` approach in the model handles this correctly.

Indian utilities (for the Pune factory) report in very large kWh numbers — 420,000 kWh/month for a manufacturing plant is realistic. The grid emission factor for India (0.708 kg CO₂e/kWh) is 3.4× the UK average, which makes India the dominant Scope 2 emitter in the sample even with lower consumption than the Munich plant.

### Why my sample data looks the way it does

E.ON-style headers, billing periods that start mid-month, three countries (DE, GB, IN) with different emission factors. The Pune factory has the largest absolute kWh because Indian manufacturing facilities are energy-intensive and less likely to have efficiency measures than European equivalents.

### What would break in a real deployment

- **Half-hourly metering**: Large sites (>100kW) in the UK are on HH metering. 17,520 rows per meter per year. Our parser handles it but the volume would require pagination in the review UI.
- **Embedded generation**: If the client has solar on their roof, net consumption ≠ grid consumption. The portal export may show net, gross, or both. We'd need to track generation separately.
- **Multiple tariffs on one meter**: Some industrial contracts have separate peak/off-peak rates in the same bill. The CSV often has two rows per billing period.
- **Currency and VAT**: We don't process cost fields, but if we did, VAT treatment differs by country and sector.

---

## 3. Corporate Travel — Navan / Concur

### What I researched

- Navan (formerly TripActions) Admin Report documentation — "Trip Report" export from Settings > Reports
- Concur Travel & Expense report export format — standard SAE report
- IATA airport code conventions
- ICAO carbon calculator methodology (used by airlines for reporting)
- DEFRA 2024 passenger transport emission factors (Table 8)
- GHG Protocol Scope 3 Category 6 guidance (business travel)

### What I learned

Navan's trip report includes: segment-level detail (each flight, hotel, car rental is a separate row), `segment_type` field, IATA origin/destination for flights, `class_of_service`. Distance is often missing — Navan calculates it sometimes but not always, depending on whether the booking was made through their platform or imported from a credit card feed.

Concur's export is more expense-report oriented — you get `TransactionDate`, `ExpenseType`, and an `Amount` but less structured travel detail. Travel-specific fields (route, class) are in custom columns that vary per client configuration.

The key insight on flights: IATA codes are not enough to compute distance without a lookup table or geo API. I built a 20-pair lookup for common business routes. In production, you'd call a great-circle distance API (e.g. aviation-edge.com) or maintain a full airport coordinates table.

Radiative forcing: I did NOT apply a radiative forcing index (RFI) multiplier to aviation. DEFRA's published factors do not include RFI by default, and it's a contested number (1.7x to 4x depending on the study). The `emission_factor_source` field makes this transparent.

Hotel emission factors (31 kg CO₂e/room-night) are from DEFRA 2024 Table 11 — UK average. They vary significantly by country and star rating but per-property data isn't available without hotel-specific reporting.

### Why my sample data looks the way it does

I included all four Navan segment types (flight, hotel, car_rental, rail, taxi). Two rows have no `distance_km` to test the IATA lookup fallback. Business class appears on the Mumbai-London route (realistic for senior staff travelling intercontinental). Rail appears for Manchester (realistic — London to Manchester is a common rail business journey). One row (BLR-DEL) has no airport pair in the lookup table, generating a parse warning and null co2e — this tests the suspicious flagging path.

### What would break in a real deployment

- **Outside-platform bookings**: Employees who book directly with airlines don't appear in Navan/Concur. You'd need credit card feed integration or a self-reporting mechanism.
- **Unknown airport pairs**: My lookup table covers ~20 pairs. A large enterprise will have routes I haven't covered. Production needs a proper geodesic distance lookup.
- **Hotel chains vs. boutique**: 31 kg/room-night is a blunt average. Some hotel chains (IHG, Hilton) publish per-property factors through Hotel Carbon Measurement Initiative (HCMI). Worth connecting to for accuracy.
- **Personal car mileage claims**: These come through expense reports, not trip reports. Completely separate data pipeline.
- **Rail outside UK**: European rail factors (Eurostar, Deutsche Bahn) are different from UK National Rail and much lower than air. Not correctly distinguished in the current parser.
