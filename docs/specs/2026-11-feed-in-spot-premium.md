# Feature Spec: Feed-in remuneration — spot price plus Minimalvergütungsprämie

- Spec ID: SPEC-2026-feed-in-spot-premium
- Status: Draft
- Scope: Major
- Type: Change
- Owners: Sebastian Plattner
- Created: 2026-11-29
- Target Release: calculation code before the first 2027 quarter close; BFE market-price import once BFE documents its publication (O2); first final premium invoice once BFE publishes the 2027-Q1 market prices and RMP (about mid-April 2027) and the release gate (§5.3) is met
- Related Issues: [#804](https://github.com/splattner/openzev/issues/804)
- Related ADRs: [0018](../adr/0018-dynamic-tariff-price-series.md), [0019](../adr/0019-frozen-dynamic-price-evidence.md)
- Related Specs: [2026-09-dynamic-tariffs](2026-09-dynamic-tariffs.md), [2026-09-bfe-reference-market-price](2026-09-bfe-reference-market-price.md)
- Impacted Areas: backend, frontend, async jobs, docs

---

This spec defines the settlement contract for the statutory 2027 Swiss feed-in remuneration: the two price inputs, the per-interval formula, the billed quantities, and a worked example for test fixtures. Final billing uses BFE's quarterly publication of CHF market prices and reference market prices; BKW's live feed is documented as a DSO example.

## 1. Problem and outcome

From 2027-01-01, unless producer and grid operator agree otherwise, statutory feed-in remuneration (*Abnahmevergütung*, Art. 15 EnG) is the **day-ahead spot price at the time of feed-in**. Plants below 150 kW also receive a **Minimalvergütungsprämie** for every kWh fed in during a quarter whose BFE reference market price (RMP) was below the statutory minimum. The premium is added to the spot price; it is not a floor, and the final rate can remain negative.

OpenZEV prices a feed-in tariff from a fetched series and, since #720, can floor it: `max(price, minimum)`. Against the statutory rule that credits too little in quarters with a premium, too much when the spot price is low or negative, and removes the negative prices the law passes through (§10).

**Outcome:** A ZEV manager can configure a feed-in tariff that credits `spot + premium(quarter)` per interval from BFE's quarterly CHF market prices and RMP, with the same refusal, evidence, and display guarantees as existing dynamic tariffs. Existing floor tariffs bill unchanged.

## 2. Scope

### In scope

- Settlement rule of EnG Art. 15 Abs. 1bis and EnV Art. 12, 12a, 80c (AS 2026 298, Art. 12 Abs. 1 as amended in November 2026) for PV and hydro below 150 kW.
- Price inputs for final billing: BFE's CHF market prices per interval and its quarterly RMP (§5.1).
- BKW's live feed as a documented DSO example (§5.2).
- Mapping from DSO connection-point export to OpenZEV per-producer credits.

### Out of scope

- HKN remuneration inside the formula (§6.4). A ZEV can still bill HKN as an add-on feed-in tariff (§6.1).
- OpenZEV's own EUR/CHF conversion or EPEX adapter: BFE publishes CHF prices (S19).
- A DSO live feed, such as BKW's, as the spot series for final premium invoices (§5.2).
- Interim invoices that pay spot now and the premium later (§9 item 3).
- Fossil CHP (Art. 15 Abs. 1ter EnG) and plants ≥ 150 kW beyond "no premium".
- A ZEV with both PV and hydro plants: one premium tariff prices all of the ZEV's export with one technology's RMP.

## 3. Sources

Accessed 2026-11-29 (S17 and the ECB rate in §5.2: 2026-11-30; S18–S20: 2026-12-01; S21: 2026-12-07) via plain GET without login. Sources that were not accessible are listed with the open item they leave open (§12).

| # | Source | URL |
|---|---|---|
| S1 | EnG (SR 730.0), version of 2027-01-01 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/762/20270101/de/html/fedlex-data-admin-ch-eli-cc-2017-762-20270101-de-html.html) |
| S2 | AS 2026 298, EnV amendment of 27 May 2026 | [Fedlex PDF](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/298/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-298-de-pdf-a.pdf) |
| S3 | EnV (SR 730.01), version of 2027-01-01 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20270101/de/html/fedlex-data-admin-ch-eli-cc-2017-763-20270101-de-html.html) |
| S4 | EnV, version of 2026-01-01 (referenced by Art. 80c) | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20260101/de/html/fedlex-data-admin-ch-eli-cc-2017-763-20260101-de-html.html) |
| S5 | EnFV (SR 730.03), version of 2026-07-01, Art. 15 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/766/20260701/de/html/fedlex-data-admin-ch-eli-cc-2017-766-20260701-de-html.html) |
| S6 | BFE pubdb 12628, *Erläuternder Bericht zur Revision vom Mai 2026 der EnV* | [BFE](https://pubdb.bfe.admin.ch/de/publication/download/12628) |
| S7 | BFE RMP, quarterly CSV (BFE-DS-0020) | [BFE OGD](https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv) |
| S8 | BKW Dynamic Tariffs API, OpenAPI | [Swagger](https://api.bkw.ch/api/dyntariffs/swagger/v1/swagger.json) |
| S9 | BKW feed-in endpoint | [API](https://api.bkw.ch/api/dyntariffs/v1/Tariffs/energyreturn) |
| S10 | BKW *Abnahmevergütung* page and FAQ | [BKW](https://strom.bkw.com/de/priv/solar-und-eigenstrom/strom-verkaufen/abnahmeverguetung) |
| S11 | BKW product sheet *Abnahmevergütung der BKW* (2026 terms; the 2027 sheet returned 404, B3) | [PDF](https://www.bkw.ch/fileadmin/user_upload/02_Gebaeude/02_02_Eigenen_Strom_produzieren/Abnahmeverguetung/Abnahmeverguetung_2026_DE.pdf) |
| S12 | BKW press release, 28 May 2026 | [PDF](https://www.bkw.ch/fileadmin/bt3_news/MyConvento/2026/05/27/7047147/260528_Abnahmeverguetung_DE.pdf) |
| S13 | EKZ *Rückliefertarife 2027* | [PDF](https://www.ekz.ch/dam/ekz/angebote/strom/tarife/tarife-2027/ekz-rueckliefertarife-2027.pdf) |
| S14 | EKZ feed-in page and FAQ | [EKZ](https://www.ekz.ch/rueckliefertarife) |
| S15 | EKZ *Elektrizitätstarife 2027*, section *Eigenverbrauchsregelung* | [PDF](https://www.ekz.ch/dam/ekz/angebote/strom/tarife/tarife-2027/ekz-tarifsammlung-2027.pdf) |
| S16 | VSE news, *Dynamische Abnahmevergütung für Strom aus Solaranlagen ab 2027* | [VSE](https://www.strom.ch/de/nachrichten/dynamische-abnahmeverguetung-fuer-strom-aus-solaranlagen-ab-2027) |
| S17 | BKW Group, *Dynamische Tarife* (insights, 12 Nov 2026) | [BKW](https://www.bkw.com/de/insights/dynamische-tarife) |
| S18 | BFE pubdb 12908, EnV amendment adopted on 25 November 2026 (S20), provisional text ("Änderung vom …"; definitive text on Fedlex, O3) | [BFE](https://pubdb.bfe.admin.ch/de/publication/download/12908) |
| S19 | BFE pubdb 12909, UVEK, *Erläuterungen zur Revision vom November 2026 der EnV* | [BFE](https://pubdb.bfe.admin.ch/de/publication/download/12909) |
| S20 | BFE media release, 25 Nov 2026, *Bundesrat erhöht Solarsubventionen und setzt Energieverordnungen in Kraft* | [BFE](https://www.bfe.admin.ch/de/newnsb/5aKhPwpNDa3M) |
| S21 | BFE, *Marktpreis und Referenz-Marktpreise*: "Seit dem 1. Januar 2027 entspricht der viertelstündliche Marktpreis dem schweizweit harmonisierten Preis nach Art. 15 EnG"; lists only RMP datasets for download | [BFE](https://www.bfe.admin.ch/de/referenz-marktpreise) |

## 4. Legal contract

### 4.1 Statutory rule

EnG Art. 15 Abs. 1bis (S1), applying when producer and DSO do not agree otherwise (Abs. 1):

> Die Vergütung für Elektrizität aus erneuerbaren Energien richtet sich nach dem Marktpreis zum Zeitpunkt der Einspeisung. Der Bundesrat legt für Anlagen mit einer Leistung von weniger als 150 kW Minimalvergütungen fest. […] Liegt der Referenz-Marktpreis nach Artikel 23 unter den Minimalvergütungen, hat die Produzentin oder der Produzent Anspruch auf den Differenzbetrag. Für Zeiten mit negativen Marktpreisen kann der Bundesrat abweichende Regelungen vorsehen.

EnV Art. 12 Abs. 1, as amended by the Federal Council on 25 November 2026 (S20; text S18, provisional, O3), replaces the SNB exchange-rate clause of AS 2026 298 (S2):

> ¹ Der Marktpreis für die Vergütung für Elektrizität entspricht den Preisen, die an der Strombörse jeweils für den Folgetag für das Marktgebiet Schweiz festgesetzt werden. Das BFE veröffentlicht die Marktpreise zusammen mit dem Referenz-Marktpreis nach Artikel 15 der Energieförderungsverordnung vom 1. November 2017 vierteljährlich.

The explanation (S19) states why: the SNB is not obliged to publish exchange rates, so "veröffentlicht das BFE die in Schweizer Franken umgerechneten Marktpreise vierteljährlich zusammen mit dem Referenz-Marktpreis gemäss Artikel 15 EnFV". Art. 12 Abs. 2 (S2, S3) is unchanged: the premium uses the quarterly technology-specific RMP under EnFV Art. 15 (S5), published by BFE (`Price_pv_CHF_MWh` in S7). No negative-price exception is enacted, so the final rate is not floored at zero.

### 4.2 Statutory minimum values (Art. 12a EnV)

AS 2026 298 moves the existing minimums unchanged into Art. 12a (S2, S6):

| Plant (< 150 kW) | Art. 12a | Minimum (CHF/kWh) |
|---|---|---|
| PV < 30 kW | lit. a | `0.06000` |
| PV ≥ 30 kW with self-consumption (typical ZEV/vZEV) | lit. b | `0.06 × 30 / P` = `1.80 / P` (e.g., 50 kW → `0.03600`) |
| PV ≥ 30 kW without self-consumption | lit. c | `0.06200` |
| Hydro | lit. d | `0.12000` |
| Other technologies, or ≥ 150 kW | — | None (no premium) |

Because DSOs vary on whether `P` is AC kW or DC kWp and how multi-plant connections aggregate (O4), OpenZEV takes the minimum as a **configured value per tariff** and never derives it from the ZEV's meter inventory.

### 4.3 Eligibility, transition, and quarter timing

- **In force:** Art. 12, 12a and 80c EnV take effect on 2027-01-01 (S2, Ziff. II Abs. 2), and so does the amendment of Art. 12 Abs. 1 adopted on 2026-11-25 (S18, Ziff. II; S20).
- **Transition (Art. 80c EnV, S2):** Existing plants without an intelligent metering system stay on the 2026 rule (S4: quarterly RMP, at least the minimum—already modelled by OpenZEV's #720 floor) until at latest **2027-12-31**. Smart meters are mandatory from 2028-01-01 (S6).
- **Quarter timing:** Energy fed in during quarter `q` uses `RMP(q)`, published after `q` ends and paid "nach der Periode" (S6). Both BKW (S10) and EKZ (S14) apply it this way (O1). BFE publishes the quarter's market prices together with it (S18).

## 5. Price data

### 5.1 BFE market prices: the billing source

| Property | Status |
|---|---|
| Legal basis | EnV Art. 12 Abs. 1 as amended on 2026-11-25 (S18, S20; definitive wording O3), from 2027-01-01 |
| Content | Swiss day-ahead market prices converted to CHF by BFE (S19). OpenZEV performs no FX conversion |
| Cadence | Quarterly, together with the RMP (S18). A quarter's base rates are known only after BFE publishes it |
| Granularity | One price per quarter hour (S21); each exported kWh earns the price of its quarter hour |
| Format, endpoint, units, timestamps, precision, history | Not yet published. BFE's open-data entry for BFE-DS-0020 lists only the RMP files ([i14y](https://api.i14y.admin.ch/api/public/v1/datasets?datasetIdentifier=BFE-DS-0020), checked 2026-12-01). O2 |

Both inputs come from BFE on the same quarterly cadence, so statutory billing needs no daily capture and no DSO feed.

### 5.2 DSO example: BKW's live feed

Probed on 2026-11-29: **BKW** is the only probed operator that returned feed-in prices (96 quarter-hour values, S9), and one capture closely tracks CHF-converted day-ahead spot. EKZ (`api.tariffs.ekz.ch/v1/tariffs`) and Groupe E (`api.tariffs.groupe-e.ch/v2/tariffs`) return empty feed-in answers; EBS (`api.tariffs.ebs.swiss/v1/strom/`) and Primeo (`tarife.primeo-energie.ch/api/v1/tariffs`) expose no feed-in type.

| Property | BKW behaviour |
|---|---|
| Endpoint & shape | `GET` S9 (no query params; any param → `400`). VSE v1 shape: `prices[]` of `{start_timestamp, end_timestamp, feed_in: [{unit: "CHF_kWh", value}]}`. `vse_v1.parse_tariff_response` reads it (`backend/tariffs/dynamic/testdata/bkw_energyreturn_quarter_hourly_day.json`) |
| API interval | 15 minutes, UTC timestamps (`Z`), 96 intervals on a normal day. BKW offers the API as "API-Link für Ihr EMS" (S10), i.e. for energy management |
| Values & VAT | 3 decimals, excl. VAT (S11, 2026 terms). Schema allows negatives (S8); BKW confirms negative remuneration is possible (S10) |
| Publication & history | BKW publishes the next day's prices by 18:00 (S12). The API, as observed, serves only the current local day: **no history**, so a missed day cannot be backfilled |
| Raw-spot check | On the capture (2026-11-30), all 96 values equal [Energy-Charts CH day-ahead](https://api.energy-charts.info/price?bzn=CH&start=2026-11-30T00:00%2B01:00&end=2026-11-30T23:59%2B01:00) × one factor in `0.91589–0.91592 CHF/EUR`, rounded to 0.001, across 187–309 EUR/MWh. That is close to (about 0.02 % from) the [ECB](https://data-api.ecb.europa.eu/service/data/EXR/D.CHF.EUR.SP00.A?startPeriod=2026-11-20&endPeriod=2026-11-30&format=csvdata) rate of Fri 2026-11-27, `0.9157`, and consistent with spot × one daily rate with no additive premium, HKN or fee. It is an inference from one day |
| 2027 scope | New PV from 2027-01-01; existing plants opt-in (quarter start) or mandatory from 2028 (S10) |

**Open for BKW-specific use only.** These matter if a ZEV wants its producer credits to follow BKW's own settlement or its live feed; they do not gate statutory billing from BFE's prices:

- **B1:** the EUR/CHF rate and date on BKW credit notes, which BKW sets "zum Abrechnungszeitpunkt" and calls portal prices "indikativ" (S11). SNB daily rates were not found; the ECB rate stood in.
- **B2:** BKW's billing interval. The product page bills "pro Stunde" and requires "stündliche Messung" (S10), and the 2026 sheet says the market price "verändert sich stündlich" (S11); the insights page says the remuneration "verändert sich … viertelstündlich" (S17).
- **B3:** BKW's 2027 terms for HKN, ZEVs and existing smart-meter plants (the 2027 product sheet returned 404).

### 5.3 Release gate

Final premium invoices require, in this order:

1. BFE documents its market-price publication or publishes a sample (O2), and the importer (§11 C) is built against it.
2. In staging, the first import passes the coverage check below, with units, timestamps and DST days verified, and one sample settlement is reconciled against a DSO credit note (§8, O5).
3. After sign-off, the `bfe_market_price` source is created in production.

This needs no feature flag: `statutory_premium` accepts only a `bfe_market_price` source with BFE's official publication URL as spot (§7.1), and production has none before step 3. Calculation code can merge earlier; its tests use stored series.

**Every import**, not only the first, must cover every interval of each published Zurich quarter, DST days included. A quarter with a gap is not stored and the fetch fails, so no invoice bills against a partly covered quarter.

## 6. Settlement contract

### 6.1 Applicable rule and base-remuneration guard

| Situation | Rule | OpenZEV |
|---|---|---|
| Smart meter, statutory default from 2027-01-01 | Spot + premium (§6.2) | Planned `statutory_premium` mode (Phase A) |
| Existing plant without smart meter (2027) | Art. 80c: quarterly RMP, at least minimum | Existing `bfe_rmp` + floor (#720) |
| Contractual DSO agreement (fixed or "greater of") | Agreement (Art. 15 Abs. 1 EnG) | Static bands or series + floor |
| ≥ 150 kW, or technology without minimum | Spot only | Plain dynamic `feed_in` tariff on the BFE market-price source |

**One base remuneration per day.** Active feed-in tariffs add up by design: the engine credits every one (`tariffs.energy(EnergyType.FEED_IN, day)`), which is how HKN is billed as a second line over the same kWh (`backend/mcp_server/tests/test_tools.py:test_producer_invoice_counts_feed_in_once_and_keeps_local_sale_apart`). The invariant is therefore one *base* remuneration — the tariff that pays for the energy itself, however it is priced (static bands, floor, spot or premium) — per export stream and day. Feed-in tariffs get an explicit role, `base` (the default for existing tariffs) or `add_on` (HKN and other supplements). Wherever a premium-mode tariff is active, no other `base` feed-in tariff may overlap it; a ZEV that switches marks its HKN tariff `add_on` and ends its old base tariff. ZEVs without a premium-mode tariff are not affected.

`Tariff.clean()` enforces this from both sides: saving a premium tariff checks every other `base` feed-in energy tariff of the ZEV, and saving or extending a `base` feed-in tariff checks every premium tariff. The refusal is a `valid_from` field error with code `premium_base_overlap` and parameters `name` (the other tariff) and `date` (the first shared day). It applies on the tariff API, the `new-version` and `duplicate` actions and archive import alike.

On PostgreSQL, `Tariff.save()` takes a ZEV key-share lock for restore safety and a transaction advisory lock keyed by `tariffs:<ZEV UUID>` before validation. Concurrent saves for the same ZEV check against the committed result. Scheduling and duplication acquire these locks before reloading the source and planning any window. Invoice generation can still lock dynamic sources and allocate a number while a tariff insert awaits foreign-key checks ([ADR 0038](../adr/0038-invoice-generation-lock-order.md)). SQLite has no equivalent row or advisory lock.

### 6.2 Formula

*i* is a quarter-hour interval of BFE's market-price series starting at `ts(i)` (S21), and `q` is the calendar quarter of `ts(i)` in **Europe/Zurich**. `spot_CHF(i)` is BFE's CHF market price for that interval.

```text
premium(q)   = max(0, minimum − RMP_tech(q))   # only when tariff is in statutory_premium mode
rate(i)      = spot_CHF(i) + premium(q)
credit(i)    = kWh_export(i) × rate(i)
credit_total = Σ credit(i), rounded once per line group (§6.3)
```

- `RMP_tech(q)` is the **quarterly** BFE RMP (EnV Art. 12 Abs. 2), not the monthly series.
- The premium applies to every exported kWh in the quarter, including negative-spot intervals (S12, S14).
- `rate(i)` is not floored at zero: the premium can lift a negative spot above zero, or the sum can stay negative.
- **Spot-only tariffs (no minimum):** Do not use `statutory_premium` mode, require no RMP source, and never wait for an RMP.

### 6.3 Units, precision, and rounding

| Quantity | Unit | Precision |
|---|---|---|
| `kWh_export(i)` | kWh | 4 dp (`MeterReading.energy_kwh`) |
| `spot_CHF(i)` | CHF/kWh, net | 5 dp stored (`DynamicPricePoint`); BFE's published precision: O2 |
| `RMP_tech(q)` | CHF/kWh | 5 dp exact (`bfe_rmp.PRICE_QUANTUM`) |
| `minimum`, `premium(q)`, `rate(i)` | CHF/kWh | 5 dp (`1.80 / P` may need rounding, O4) |
| `credit(i)` | CHF | Unrounded |
| `credit_total` | CHF | `0.01`, `ROUND_HALF_UP` |

Money is rounded once per **line group**: one tariff in one bucket (`group_key = "{tariff.id}:{bucket}"`, rounded in `_build_item_payloads` in `backend/invoices/engine.py`). A producer with personal and community production under one feed-in tariff therefore gets two groups (`default` and `shared` buckets), each rounded once. §10 is a single group.

### 6.4 HKN and VAT

HKN is a separate product (EKZ: opt-in, suspended at negative prices, capped, S13; BKW: B3) and stays out of `rate(i)`. DSO prices are net of VAT (S11, S13), matching OpenZEV's net feed-in pricing (`bears_input_vat` returns `False`).

## 7. Integration points

### 7.1 Tariff fields and API

| `Tariff` field | Storage and default | JSON field value |
|---|---|---|
| `dynamic_source` | Existing protected, nullable FK to `DynamicTariffSource`. Supplies the BFE market-price series in premium mode | Source UUID string or `null` |
| `feed_in_pricing_mode` | New choice field, `floor` (default) or `statutory_premium` | Choice string |
| `minimum_price_chf_per_kwh` | Existing nullable decimal (`max_digits=8`, `decimal_places=5`). Supplies the floor or statutory minimum according to the mode | Decimal string or `null` |
| `rmp_source` | New protected, nullable FK to `DynamicTariffSource`, default `null`. Supplies the BFE reference series | Source UUID string or `null` |
| `feed_in_role` | New choice field, `base` (default) or `add_on` (§6.1) | Choice string |

`statutory_premium` requires energy billing, `energy_type = feed_in`, a `bfe_market_price` source in `dynamic_source`, a positive minimum and a quarterly reference in `rmp_source`. `floor` requires `rmp_source = null`. `add_on` is available for feed-in energy tariffs (`billing_mode = energy`, `energy_type = feed_in`), except premium tariffs: a premium tariff is the base remuneration by definition. Otherwise `feed_in_role` is refused with `add_on_feed_in_only` or `premium_add_on`. The mode, minimum, source links and role are per-version values.

**Market-price source.** Phase A adds `bfe_market_price` to `DynamicApiVersion`, with `tariff_type = feed_in`. Like `rmp_source`, `dynamic_source` is validated by its source identity: only BFE's official publication URL is accepted. That URL, the parser and the creation path follow BFE's documented format in Phase C (O2).

**Quarterly source.** Validate `rmp_source` by its existing source identity `(url, api_version, tariff_type, tariff_name)`. Require the quarterly publication URL from S7, `api_version = bfe_rmp`, `tariff_type = feed_in` and the configured technology (`pv` or `wasserkraft`) in `tariff_name`. The technology is the plant's, chosen when the tariff is configured; OpenZEV does not derive it from metering points. At billing time, the RMP point must span the full Zurich calendar quarter containing the reading. A missing point or one with different bounds triggers `quarterly_rmp_missing`.

`TariffSerializer` exposes the fields above for reading and writing through the existing ZEV-scoped `/api/v1/tariffs/tariffs/` collection and detail endpoints.

- `POST` can omit the new fields and receive their defaults.
- `PATCH` validates the resulting tariff using the stored values for omitted fields. It never changes the mode, reference source or role on its own: an edit that takes a premium tariff out of feed-in pricing sends `feed_in_pricing_mode = floor` and `rmp_source = null`, and one that takes an `add_on` tariff out of feed-in energy sends `feed_in_role = base`, or it fails with the field errors below. A switch to `floor` keeps the stored minimum as the floor unless the request changes it.
- Invalid premium configuration returns HTTP 400 with field-level errors, including a monthly source on `rmp_source` and a source other than `bfe_market_price` on `dynamic_source`.
- The existing `new-version` and `duplicate` actions carry the mode, RMP source, minimum and role from the source tariff, in both modes. They accept explicit overrides for these values and validate the resulting tariff before saving.

### 7.2 Billing, frontend, and background jobs

| Where | Change for #804 |
|---|---|
| `tariffs/pricing.py:price_at` | Adds `premium(quarter)` in `statutory_premium` mode and applies the existing floor behaviour in `floor` mode |
| `tariffs/pricing.py:DynamicSeries` | Also serves the quarterly RMP lookup (a BFE point spans a quarter) |
| `invoices/engine.py:TariffResolver.price_at` | `quarterly_rmp_missing` for a missing quarterly RMP and `dynamic_price_gap` for a missing market price |
| `invoices/engine.py:InvoiceGenerationContext.dynamic_series` | Caches the second (BFE) source |
| `invoices/engine.py:preflight_invoice_generation`, `invoices/readiness.py` | Cover both price sources. In readiness a premium tariff is priced on a day when the market-price series has no gap and `rmp_source` has a point spanning the day's Zurich quarter (`tariffs/pricing.py:quarterly_reference_price`, shared with billing). A priced HKN add-on cannot satisfy premium tariff coverage. Generation and batch preflight also enforce the `15min` reading requirement. |
| `tariffs/dynamic/evidence.py:record_invoice_evidence` | Write one row per source: `dynamic_source` and, in premium mode, `rmp_source` |
| `invoices/models.py:InvoiceDynamicSourceEvidence` | Widen `unique_invoice_dynamic_tariff_evidence` from `(invoice, tariff_id_snapshot)` to `(invoice, tariff_id_snapshot, source)`, with a migration. Existing rows already satisfy it; the transfer archive already carries one entry per row with its source |
| `tariffs/dynamic/services.py:tariff_has_dynamic_billing_evidence` and its callers in `TariffSerializer` and `TariffViewSet.perform_destroy` | Also check `rmp_source`, so a billed premium tariff refuses a change of `rmp_source` (`billed_source_change`) and deletion |
| `tariffs/dynamic/pricing.py:PERIOD_PUBLISHED_API_VERSIONS` | Include `bfe_market_price`, so displays anchor on the last covered day as for `bfe_rmp` (BFE spec §9) |
| `metering/models.py:MeterReading.resolution` | `15min` required in premium mode |
| ZEV transfer archive | Add `feed_in_pricing_mode` (format 12) and `feed_in_role` (format 13) to `TARIFF_FIELDS`. Transfer `rmp_source` by its natural key, as for `dynamic_source`. Older archives use the defaults in §7.1 |
| `frontend/src/types/api.ts`, `TariffForm`, `TariffVersionForm` | Extend `Tariff`, `TariffInput` and `TariffVersionInput` with the §7.1 fields; the forms are described below. The displays are Phase D |
| `frontend/src/features/tariffs/errors.ts` (`tariffErrorKeys`) | Translate the §6.1 and §7.1 codes: `premium_feed_in_only`, `premium_market_source`, `premium_minimum_required`, `premium_quarterly_source`, `rmp_source_mode`, `premium_base_overlap` (`name`, `date`), `premium_add_on`, `add_on_feed_in_only`, and `bfe_market_price_unavailable` on a source |
| `frontend/src/features/invoices/invoiceTariffProblem.ts` | `quarterly_rmp_missing` (`tariff_name`, `missing_at`, as `dynamic_price_gap`) gets its own message in single and batch generation and in the correction preview: no BFE reference market price yet for the quarter that includes the reading; generate after BFE publishes it. Its recovery action opens the tariffs, as for `dynamic_price_gap` |
| `tariffs/tasks.py` | Fetch both BFE sources through `refresh_dynamic_tariff_sources` and `fetch_dynamic_prices`, as the period-published `bfe_rmp` source is fetched today (BFE spec §6). Store a market-price quarter only when it covers every interval of the Zurich quarter (§5.3) |

Both feed-in credit loops in `generate_invoice` and `_feed_in_value` read prices through `price_at`, so personal, community and the informational `local_sale_feed_in_chf` pick up the premium. Signed totals already work.

**Forms.** New tariffs offer premium pricing once a `bfe_market_price` source exists (Phase C). Such a source's API version reads *BFE market price* / *BFE-Marktpreis* (`pages.dynamicSources.versions`). Labels (en / de):

| Field | Shown | Behaviour |
|---|---|---|
| **Pricing model** / *Vergütungsmodell*: *Fetched price, optional minimum* (`floor`) or *Market price plus statutory premium* (`statutory_premium`) | `TariffForm`: a new feed-in energy tariff or an existing one without price bands, once a `bfe_market_price` source exists or the tariff is already in premium mode; placed before the source picker it filters. `TariffVersionForm`: a version whose `dynamic_source` is a `bfe_market_price` source, or one in premium mode, since a new version or duplicate keeps its source | Switching to premium clears a `dynamic_source` that is not a market-price source and sends `base`. Returning to floor clears `rmp_source` and restores the previous role |
| **Market price source** / *Marktpreisquelle* (the existing source picker) | Premium mode in `TariffForm` | Lists only `bfe_market_price` sources; required |
| **BFE reference market price (quarterly)** / *BFE-Referenzmarktpreis (vierteljährlich)* | Premium mode | Lists eligible §7.1 references by technology. Required. *Add quarterly reference* opens the inline editor. In both forms the inline section fixes the source to quarterly BFE prices and asks for a display label and technology (PV or hydropower). Saving selects the returned reference after the list refreshes and keeps the market price source |
| **Statutory minimum** / *Minimalvergütung* (the existing minimum field) | Premium mode | Required and above zero; in floor mode the field keeps its *Minimum price* label |
| **Remuneration type** / *Vergütungsanteil*: *Base remuneration* or *Add-on, e.g. guarantees of origin (HKN)* | A feed-in energy tariff outside premium mode, once a `bfe_market_price` source exists or the tariff is already an add-on | A premium tariff always sends `base` |

Energy type precedes the pricing model on creation. In premium mode both forms explain how to create a separate per-kWh add-on and convert 2 Rp/kWh to CHF 0.02/kWh. Both forms wait for the initial source list before saving feed-in pricing. Initial failure offers retry. A failed refresh retains cached choices with a warning. Only a successful empty reference lookup prompts setup. While the inline editor is open, the parent fields and submit action are disabled. Cancel asks before discarding a changed source draft.

`TariffForm` sends the mode, `rmp_source` and role on every save: `rmp_source` only in premium mode, `add_on` only for a feed-in energy tariff outside it, so an edit that leaves feed-in pricing also leaves the premium. `TariffVersionForm` sends them only where the fields are shown and otherwise lets the new version or duplicate copy them (§7.1).

## 8. Meter quantities and reconciliation

The DSO settles the ZEV's connection-point export (S16; EKZ: "einen einzigen Messpunkt", S15). OpenZEV credits each producer's share of the physical ZEV export as today: `split_production` (`backend/allocation/split.py`) splits each reading into local and exported energy, both 0 when the ZEV produces nothing, and community production is shared by allocation weight. Export from production meters that no assignment covers is credited to nobody. Producer invoices use this internal allocation; a difference to the DSO's figures is reconciliation information, not a billing hold.

Reconcile **quantities first** (OpenZEV's ZEV export vs. the DSO's connection-point export), then money. Compare over the same coverage and at the DSO's settlement interval (for BKW: B2). Differences can come from interval netting (separate import and export registers versus OpenZEV's netting of production against consumption), meter calibration and losses, rounding (O5), HKN/VAT, and invoice coverage. Whether a DSO credits at BFE's published prices is checked once in the release-gate sample settlement (§5.3); a different price basis is not absorbed as a tolerance.

## 9. Edge cases

1. **Negative final rate:** `spot + premium` can remain negative, turning a credit into a charge. Only `premium` is floored at zero.
2. **Quarter boundary in one invoice:** `2027-03-31T22:00Z` is `2027-04-01 00:00 +02:00` (Q2). BFE's local quarter bounds handle this automatically.
3. **Unpublished quarter:** BFE publishes the quarter's market prices with the RMP (S18), so far the RMP by the 10th working day after quarter end. Refuse billing with `dynamic_price_gap` for a missing market price and `quarterly_rmp_missing` for a missing RMP—never assume a zero premium. A quarter's invoices, monthly ones included, can therefore be finalised only after BFE publishes; interim invoices are not supported, as with today's BFE floor (BFE spec §8).
4. **Zero premium:** When `RMP ≥ minimum`, `rate = spot`. Spot-only tariffs (no minimum) never require an RMP.
5. **Reading coverage:** Refuse non-`15min` readings in the community totals during a premium tariff’s validity: consumption-meter imports and production-meter exports of every ZEV meter, assigned or not (ADR 0013). Each billed reading must fit entirely within one market-price interval.
6. **DST and interval identity** follow dynamic-tariffs spec §9.2: readings are priced at their own timestamps.
7. **Hourly market prices:** BFE states a quarter-hourly price (S21). Should its files still carry hourly values (O2), `DynamicSeries.price_at` applies each hourly rate to the 15-minute readings it covers.

## 10. Worked example (Synthetic)

Synthetic inputs, one line group, for PV < 30 kW (`minimum = 0.06000`); `spot` stands for BFE's CHF market price, and no public per-interval settlement example exists. `RMP_pv(2027-Q1) = 0.04210` → `premium = 0.01790`; `RMP_pv(2027-Q2) = 0.06350` → `premium = 0`.

| # | Local start | UTC start | Q | kWh | spot | premium | rate | credit(i) | floor-mode credit |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2027-03-31 12:00 +02:00 | 03-31 10:00Z | Q1 | 3.2500 | 0.02350 | 0.01790 | 0.04140 | 0.134550000 | 0.195000000 |
| 2 | 2027-03-31 12:15 +02:00 | 03-31 10:15Z | Q1 | 3.4100 | −0.01200 | 0.01790 | 0.00590 | 0.020119000 | 0.204600000 |
| 3 | 2027-03-31 12:30 +02:00 | 03-31 10:30Z | Q1 | 3.3800 | −0.03875 | 0.01790 | −0.02085 | −0.070473000 | 0.202800000 |
| 4 | 2027-03-31 23:45 +02:00 | 03-31 21:45Z | Q1 | 0.4000 | 0.09120 | 0.01790 | 0.10910 | 0.043640000 | 0.036480000 |
| 5 | 2027-04-01 00:00 +02:00 | 03-31 22:00Z | Q2 | 0.3500 | 0.08870 | 0 | 0.08870 | 0.031045000 | 0.031045000 |
| 6 | 2027-04-01 12:00 +02:00 | 04-01 10:00Z | Q2 | 3.6200 | 0.01510 | 0 | 0.01510 | 0.054662000 | 0.217200000 |
| 7 | 2027-04-01 12:15 +02:00 | 04-01 10:15Z | Q2 | 3.7000 | −0.00525 | 0 | −0.00525 | −0.019425000 | 0.222000000 |

- **Totals (18.1100 kWh):** Spot + premium = `0.194118000` → **CHF 0.19** (`ROUND_HALF_UP`). Floor mode (`max(spot, 0.06000)`) = `1.109125000` → **CHF 1.11**.
- **Key checks:** #2 premium lifts negative spot above zero; #3 final rate stays negative; #4 floor under-credits; #4/#5 the two sides of the Zurich quarter boundary (#5 resolves to Q2: `0.08870`, not `0.10660`); #6–#7 zero-premium quarter.

## 11. Implementation plan

**Status:** The backend calculation slice and its safeguards are implemented:
tariff fields and validation, pricing, batch preflight, the quarter-hour
reading check, evidence for both sources, `feed_in_role` with its
base-overlap guard (§6.1), readiness for both sources (§7.2) and transfer
archive format 13. The Phase D displays are implemented for the tariff price
summary, tariff progression, tariff overview PDF, Tariffs page and price history.
The tariff forms and the frontend error messages (§7.2) are implemented and
stay hidden until a `bfe_market_price` source exists. The feature stays
disabled until the Phase C importer can create one.

Phases A and B can merge before BFE documents its publication; their tests use stored series. Final premium invoices need Phase C and the release gate (§5.3). If either is open in April 2027, the first final premium invoices wait.

- **A. Calculation:** The tariff fields, validation, API and form changes in §7.1–§7.2, including the `bfe_market_price` protocol value. Update `pricing.price_at`. Test with two stored series (market price and RMP) covering negative rates, the quarter boundary and a zero premium (§10, §13).
- **B. Safeguards:** Both sources covered in single generation, `preflight_invoice_generation` and readiness; distinct codes for missing RMP and missing market price; `15min` resolution check; frozen evidence for both sources; `TARIFF_FIELDS`; base-remuneration guard (§6.1).
- **C. BFE market-price import:** Once BFE documents the format or publishes a sample (O2): parser, official URL, creation path and quarterly fetch for `bfe_market_price`, following the `bfe_rmp` protocol (BFE spec §5–§7), with the coverage check on every import. Run the first import and the sample settlement in staging; create the production source after sign-off (§5.3).
- **D. Displays:** Tariffs page, tariff overview PDF and participation contract show the formula and the minimum. A displayed rate combines the market price and RMP of the same quarter; while the current quarter is pending, show the last published quarter's rate labelled with that quarter. Invoices show the realised rate including the premium. As implemented:
  - **Display window.** `dynamic_price_summary` (`tariffs/dynamic/pricing.py`) anchors a premium tariff on the earlier of both sources' last fully covered days (`bfe_market_price` is in `PERIOD_PUBLISHED_API_VERSIONS`), and never later than the reference date. Its window is the Zurich quarter of that anchor, from the quarter's first day up to the anchor, clipped to the tariff's validity; the 30-day window does not apply. Every interval gets `max(0, minimum − RMP)` of that quarter, never a floor. While both series are complete this is the latest quarter both have stored. A quarter missing inside either series is not skipped for an older one, as billing refuses it: without a reference point spanning exactly that quarter, or without any market price in the window, the display shows `unavailable` (no average, no premium); with only some market prices missing, `partial`. The other displays link here rather than restate this rule.
  - **API fields.** The summary adds `quarter` (`"2027-Q1"`, `null` in floor mode and when no window lies within validity) and `premium_chf_per_kwh` (five-decimal string, `null` in floor mode and whenever there is no average).
  - The tariff progression adds each day's quarter premium per stored price and reports a quarter without its reference price as missing prices.
  - The tariff overview PDF prints the quarter in the dates and `Marktpreis + max(0, 6.00 Rp./kWh − Referenzmarktpreis des Quartals)` instead of "mindestens", with its own complete, partial and unavailable footnotes in all four languages.
  - The Tariffs page row reads "Market price + premium CHF 0.0179/kWh, average Q1 2027 (…)", the pane summary adds the formula with the minimum, an unavailable premium rate has its own tooltip, and the price history shows market prices before the premium with a note giving the formula.
  - The participation contract lists only local energy tariffs and the grid base, and invoices bill through `price_at`, so neither needed a change.
- **E. Reconciliation (follow-up):** Report comparing OpenZEV feed-in credits against the DSO credit note (§8).

## 12. Open verification

| ID | Question | Missing evidence | Status / Blocks |
|---|---|---|---|
| O1 | `RMP(q)` vs. `RMP(q−1)` (§4.3) | VSE handbook (HTTP 403) | Non-blocking: BKW (S10) and EKZ (S14) apply `RMP(q)` |
| O2 | BFE market-price publication: format, endpoint, units, timestamps, precision, publication date and history (the quarter-hour interval is stated, S21) | No sample or documentation; BFE-DS-0020 and S21 list only RMP files (§5.1) | Phase C and the release gate (§5.3) |
| O3 | Definitive wording of Art. 12 Abs. 1 as adopted on 2026-11-25 (S20) | Fedlex publication (S18 is provisional) | Recheck §4.1 before release |
| O4 | Capacity basis (AC/kWp, aggregation) and rounding of `1.80 / P` (e.g., 70 kW → `0.0257142…`) | DSO practice, VSE handbook (HTTP 403) | Non-blocking: the minimum is entered |
| O5 | DSO credit cadence, rounding stage, VAT on the credit note | A real credit note (private) | Release-gate sample settlement (§5.3), Phase E |

BKW-specific questions B1–B3 are listed in §5.2.

## 13. Test plan

Encode §10 as fixtures with exact figures:

| Test | Asserts |
|---|---|
| Premium added | #1, #4: `rate = spot + premium`; `local_sale_feed_in_chf` uses the same rate |
| Premium lifts negative spot | #2: `rate = 0.00590` |
| Negative final rate | #3: `rate = −0.02085`, invoice line is a charge |
| Quarter boundary | #4 carries the Q1 premium; #5: `rate = 0.08870` (Q2) |
| Zero premium | #6, #7: `rate = spot` |
| Invoice across Q1→Q2 | One line group, total `0.19` (unrounded `0.194118000`) |
| Floor mode unchanged | Same inputs in default mode → `1.11` |
| Spot-only tariff | No minimum, no RMP source: bills spot, never waits for an RMP |
| Premium source validation | Accept a `bfe_market_price` source and the S7 quarterly source; reject a VSE feed-in source on `dynamic_source` and a monthly `bfe_rmp` source of the same technology on `rmp_source`, each with a field error |
| Quarterly RMP coverage | A price point that covers the reading timestamp but spans only one month triggers `quarterly_rmp_missing` |
| Official market-price source | A `bfe_market_price` source whose URL is not BFE's publication is rejected on `dynamic_source` |
| Quarter coverage on import | A market-price file missing one interval of a quarter stores nothing for that quarter and fails the fetch; a complete quarter with a DST change is stored |
| Displayed rate period | A displayed rate pairs market price and RMP of the same quarter; a pending quarter shows the previous quarter's rate labelled with that quarter |
| Missing RMP vs. missing market price | Each refused with its own code |
| Coarse reading | `hourly` reading in premium mode is refused |
| Partial market-price coverage | A market-price point covering only the first five minutes of a reading triggers `dynamic_price_gap` |
| Base overlap | Reject conflicting base payments, allow supplements and verify PostgreSQL serialization alongside invoice numbering (§6.1) |
| Dual-source evidence | A premium invoice stores one evidence row per source; changing a billed tariff's `rmp_source` is refused with `billed_source_change` |
| Billed RMP revision | Changing the RMP of an already billed quarter is rejected (`BilledPriceChanged`); the invoice keeps its frozen evidence for both sources |
| Premium forms (`frontend/tests/tariff-feed-in-premium-form.test.ts`, `tariff-form-mapping.test.ts`, `dynamic-sources.test.ts`) | Source loading and retry, guarded reference creation, mode and role transitions, positive minimum and payload inheritance (§7.2) |
| User guide (`frontend/screenshots/capture.spec.ts`) | `07h-tariff-feed-in-premium` captures a solar tariff with a market price, quarterly PV reference and statutory minimum. The browser supplies both source options for this capture only. |
| Frontend codes (`tariff-errors.test.ts`, `invoice-actions-hook.test.ts`, `invoice-data-review-actions.test.ts`) | Every §6.1/§7.1 code is translated in four languages, `premium_base_overlap` with the tariff name and a formatted date (its advice: change the dates, or mark the tariff without the premium as an add-on); `quarterly_rmp_missing` shows its own message with the tariffs action in single and bulk generation and the correction preview |

### Acceptance criteria

- [ ] Premium-mode feed-in tariff credits `spot + premium(quarter)` per interval from BFE's market prices and RMP, and reproduces §10 to the centime.
- [ ] Existing floor tariffs bill unchanged.
- [ ] Missing RMP or market price refuses billing in single generation, batch preflight, and readiness, with distinct codes.
- [ ] Readings coarser than `15min` are refused in premium mode.
- [ ] Where a premium-mode tariff is active, at most one `base` feed-in tariff applies per day; `add_on` tariffs still credit.
- [ ] Final premium invoices run only after the release gate (§5.3): first import and sample settlement signed off in staging, then the production source created.
- [ ] Every market-price import covers each published Zurich quarter completely, or stores nothing for it.
- [ ] Invoices freeze evidence for both sources, and both travel in the transfer archive.
- [ ] Tariffs page, tariff PDF and contract show the formula and minimum, and any displayed rate pairs both inputs of one quarter, dated while the current quarter is pending; invoices show the realised rate.
