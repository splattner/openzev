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

From 1 January 2027, the Swiss statutory fallback for renewable electricity uses the Swiss day-ahead spot price at export. Eligible plants below 150 kW earn an additional *Minimalvergütungsprämie* when their technology's quarterly reference market price (RMP) falls below their minimum. A producer's realised rate can stay negative. openZEV's existing `max(price, minimum)` floor remains available for agreements and the transitional rule (§4.3).

A manager can apply one `spot + premium(quarter)` tariff to compatible exports when the grid operator (DSO) pays the ZEV by agreement and the producers agree to the internal allocation (§8). The calculation uses BFE's quarterly publication of both series. Final billing awaits §5.3.

## 2. Scope

### In scope

- PV or hydropower below 150 kW under Art. 15 EnG and Arts. 12, 12a, 13 and 80c EnV.
- One common technology, minimum, entitlement and remuneration rule for every credited export during the tariff's validity. The manager confirms the settlement arrangement on the premium tariff (§6.1).
- Existing personal and shared production credits, with the BFE market price and quarterly RMP as separate evidence.

### Out of scope

- Direct DSO payments to individual producers, incompatible plant entitlements or allocation methods, mixed technologies and LEG settlement. A common connection alone cannot justify a ZEV-wide tariff.
- Fossil CHP, statutory premiums for plants at or above 150 kW, and annual flat-rate compensation under Art. 12(3) EnV.
- Interim spot payments, operator live feeds for final premium billing, independent EUR/CHF conversion and an EPEX adapter.
- Calculating conditional guarantees of origin (HKN), deciding producer-side VAT or changing local electricity pricing. See §6.4 and §12.1.

## 3. Sources

Reviewed 29 November–7 December 2026. Rechecked settlement evidence on 12 December and the definitive ordinance and publication sources on 27 December. Operator examples depend on their dates and terms.

| # | Source | URL |
|---|---|---|
| S1 | EnG (SR 730.0), version of 2027-01-01 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/762/20270101/de/html/fedlex-data-admin-ch-eli-cc-2017-762-20270101-de-html.html) |
| S2 | AS 2026 298, EnV amendment of 27 May 2026 | [Fedlex PDF](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/298/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-298-de-pdf-a.pdf) |
| S3 | EnV (SR 730.01), version of 2027-01-01 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20270101/de/html/fedlex-data-admin-ch-eli-cc-2017-763-20270101-de-html-1.html) |
| S4 | EnV, version of 2026-01-01 (referenced by Art. 80c) | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20260101/de/html/fedlex-data-admin-ch-eli-cc-2017-763-20260101-de-html.html) |
| S5 | EnFV (SR 730.03), version of 2026-07-01, Art. 15 | [Fedlex](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/766/20260701/de/html/fedlex-data-admin-ch-eli-cc-2017-766-20260701-de-html.html) |
| S6 | BFE pubdb 12628, *Erläuternder Bericht zur Revision vom Mai 2026 der EnV* | [BFE](https://pubdb.bfe.admin.ch/de/publication/download/12628) |
| S7 | BFE RMP, quarterly CSV (BFE-DS-0020) | [BFE OGD](https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv) |
| S8 | BKW Dynamic Tariffs API, OpenAPI | [Swagger](https://api.bkw.ch/api/dyntariffs/swagger/v1/swagger.json) |
| S9 | BKW dynamic tariff endpoint, checked 12 December 2026 | [API](https://api.bkw.ch/api/dyntariffs/v1/tariffs) |
| S10 | BKW *Abnahmevergütung* page and FAQ | [BKW](https://strom.bkw.com/de/priv/solar-und-eigenstrom/strom-verkaufen/abnahmeverguetung) |
| S11 | BKW product sheet *Abnahmevergütung der BKW* (2026 terms, B3) | [PDF](https://www.bkw.ch/fileadmin/user_upload/02_Gebaeude/02_02_Eigenen_Strom_produzieren/Abnahmeverguetung/Abnahmeverguetung_2026_DE.pdf) |
| S12 | BKW press release, 28 May 2026 | [PDF](https://www.bkw.ch/fileadmin/bt3_news/MyConvento/2026/05/27/7047147/260528_Abnahmeverguetung_DE.pdf) |
| S13 | EKZ *Rückliefertarife 2027* | [PDF](https://www.ekz.ch/dam/ekz/angebote/strom/tarife/tarife-2027/ekz-rueckliefertarife-2027.pdf) |
| S14 | EKZ feed-in page and FAQ | [EKZ](https://www.ekz.ch/rueckliefertarife) |
| S15 | EKZ *Elektrizitätstarife 2027*, section *Eigenverbrauchsregelung* | [PDF](https://www.ekz.ch/dam/ekz/angebote/strom/tarife/tarife-2027/ekz-tarifsammlung-2027.pdf) |
| S16 | VSE news, *Dynamische Abnahmevergütung für Strom aus Solaranlagen ab 2027* | [VSE](https://www.strom.ch/de/news-und-medien/dynamische-abnahmeverguetung-fuer-strom-aus-solaranlagen-ab-2027) |
| S17 | BKW Group, *Dynamische Tarife* (insights, 12 Nov 2026) | [BKW](https://www.bkw.com/de/insights/dynamische-tarife) |
| S18 | AS 2026 761, EnV amendment of 25 November 2026, in force 1 January 2027 | [Fedlex PDF](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/761/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-761-de-pdf-a.pdf) |
| S19 | BFE pubdb 12909, UVEK, *Erläuterungen zur Revision vom November 2026 der EnV* | [BFE](https://pubdb.bfe.admin.ch/de/publication/download/12909) |
| S20 | BFE media release, 25 Nov 2026, *Bundesrat erhöht Solarsubventionen und setzt Energieverordnungen in Kraft* | [BFE](https://www.bfe.admin.ch/de/newnsb/5aKhPwpNDa3M) |
| S21 | BFE market price, reference prices and publication policy | [BFE](https://www.bfe.admin.ch/de/referenz-marktpreise) |
| S22 | ElCom secretariat, *Fragen und Antworten zur Energiestrategie 2050*, 24 November 2026, §§1.1–1.9 and 2.22 | [Capacity and allocation](https://www.elcom.admin.ch/dam/de/sd-web/weRgj22ICsTE/053-00004_20261124_AN_FAQ%20ES2050%20ab%20Mantelerlass_DE.pdf#page=3), [payee](https://www.elcom.admin.ch/dam/de/sd-web/weRgj22ICsTE/053-00004_20261124_AN_FAQ%20ES2050%20ab%20Mantelerlass_DE.pdf#page=17) |
| S23 | Pronovo certification guide, December 2026, §3.10.5, pp. 19–24 | [PDF](https://pronovo.ch/?wpdmdl=7339&ind=0#page=19) |
| S24 | VSE, *Q&A Dynamische Abnahmevergütung*, pp. 1–3 | [PDF](https://www.strom.ch/system/files/media/documents/20261120-fd-q-a-dynamische-abnahmeverguetung.pdf#page=2) |
| S25 | VSE on BFE publication, EPEX licences and UABV CH 2026, 29 September 2026. Full handbook available to members or for purchase, not reviewed | [VSE](https://www.strom.ch/de/news-und-medien/abnahmeverguetung-2027-mehr-klarheit-ueber-die-bereitstellung-der-massgebenden-marktpreise) |
| S26 | Groupe E, 2027 price and credit-note FAQ | [Groupe E](https://www.groupe-e.ch/de/solarstrom/ruecknahmepreise/faq) |
| S27 | Aarwangen feed-in tariff effective 1 January 2027 | [PDF](https://www.aarwangen.ch/_docn/7357867/Aarwangen_Tarifblatt_Einspeiseverguetung_2027.pdf) |
| S28 | BKW HKN conditions from 1 April 2026 | [BKW](https://schweiz.bkw.com/de/priv/solar-und-eigenstrom/herkunftsnachweise) |
| S29 | ESTV VAT industry guidance 17, published 26 May 2026 | [§8.4.2](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/MBI/17/8-8.4-8.4.2), [§8.4.3 example 3](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/MBI/17/8-8.4-8.4.3) |
| S30 | BFE datasets on I14Y, checked 27 December 2026 | [Publisher catalogue](https://api.i14y.admin.ch/api/public/v1/datasets?publisherIdentifier=CH_BFE&pageSize=100), [BFE-DS-0020](https://api.i14y.admin.ch/api/public/v1/datasets?datasetIdentifier=BFE-DS-0020), [BFE-DS-0087](https://api.i14y.admin.ch/api/public/v1/datasets?datasetIdentifier=BFE-DS-0087) and [daily baseload CSV](https://www.bfe-ogd.ch/ogd106_preise_strom_boerse.csv) |
| S31 | BFE methodology for market and reference prices, updated 2 December 2026, §§2–4 | [BFE PDF](https://pubdb.bfe.admin.ch/de/publication/download/11467) |

## 4. Legal contract

### 4.1 Statutory rule

Art. 15(1) EnG (S1) makes the harmonised price a fallback when producer and DSO cannot agree on remuneration. ElCom staff explain that acceptance of a published tariff can be tacit (S22 §1.2). Verify the applicable product and dates separately from the explicit choice of payee (§8). Art. 15(2) limits the obligation to plants of at most 3 MW **or** annual production less self-consumption of at most 5,000 MWh. Art. 15(4) excludes producers while participating in the Art. 19 feed-in scheme or receiving Art. 33a operating contributions.

Under Art. 15(1bis) the producer receives the market price at export and, where eligible, the difference if the RMP is below the minimum. No exception for negative prices appears in the provisions reviewed. Art. 12(2) EnV specifies the quarterly technology-specific reference under Art. 15 EnFV (S2, S3, S5).

The definitive Art. 12(1) EnV (S3, S18) requires quarterly publication of Swiss day-ahead exchange prices by BFE together with the RMP from 1 January 2027. It supersedes the May SNB wording (S2) still reflected in EKZ’s August tariff sheet (S13).

### 4.2 Statutory minimum values (Art. 12a EnV)

AS 2026 298 moves the existing minimums unchanged into Art. 12a (S2, S6).

| Plant (< 150 kW) | Art. 12a | Minimum (CHF/kWh) |
|---|---|---|
| PV < 30 kW | lit. a | `0.06000` |
| PV ≥ 30 kW with self-consumption (typical ZEV/vZEV) | lit. b | `0.06 × 30 / P` = `1.80 / P` (e.g., 50 kW → `0.03600`) |
| PV ≥ 30 kW without self-consumption | lit. c | `0.06200` |
| Hydro | lit. d | `0.12000` |
| Other technologies, or ≥ 150 kW | — | None (no premium) |

For PV, `P` is the installed generator's **standardised front-side DC peak power in kWp** (Art. 13(1) EnV, S3, S22 §1.1). Inverter AC ratings and export limits serve other purposes. Hydro uses mean gross mechanical power (Art. 13(2)). At exactly 30 kWp the self-consumption threshold is 6 Rp./kWh and the full-export threshold is 6.2 Rp./kWh. Exactly 150 kW earns no premium. Apply these thresholds per recognised plant (§8). openZEV takes a configured minimum and cannot infer plant identity or capacity from a list of meters.

### 4.3 Eligibility, transition, and quarter timing

- The statutory change takes effect on 1 January 2027 (S1, S2, S18–S20). For an existing plant without an intelligent meter, Art. 80c preserves the 2026 quarterly RMP with a floor until installation, at the latest through 31 December 2027 (S3, S4, S6). Confirm the DSO’s changeover date and that the meter can transmit quarter-hourly readings. Some older devices cannot (S14, S24).
- With self-consumption, Art. 11 EnV covers export after local use. Full-sale plants supply net production after auxiliaries. Deduct separately sold balancing energy where applicable. Confirm the export stream and agreement before configuring the tariff (S3 Arts. 10–11).
- **O1 resolved.** Use the RMP of the export quarter. VSE explicitly applies the difference calculated after quarter-end to all kWh exported **in that quarter** (S24 p. 2, also S12, S14 and S26). This clarifies the reference to the preceding quarter in the May explanatory report (S6).

## 5. Price data

### 5.1 BFE market prices for billing

BFE uses Swiss quarter-hour EPEX day-ahead prices and publishes net prices in CHF. From Q1 2027 BFE uses the previous day’s ECB rate, falling back to the last available rate on non-publication days (S19, S31). openZEV performs no FX conversion. VSE and Groupe E expect CHF/MWh (S25, S26). Confirm the published unit and precision before activation.

BFE names I14Y for XML and CSV and aims for noon by the tenth working day after quarter-end, subject to data quality (S21, S31). On 27 December, S21 listed dates only through Q4 2026. BFE-DS-0020 contains monthly and quarterly technology averages and BFE-DS-0087 daily EUR/MWh baseload (S30). Keep both `bfe_rmp` feeds separate. Never bill forecasts, substitute feeds or interpolated prices. The official interval distribution and schema remain open (O2).

### 5.2 DSO example and BKW-specific questions

The [legacy URL](https://api.bkw.ch/api/dyntariffs/v1/Tariffs/energyreturn) returned a permanent redirect to S9 on 12 December 2026. Earlier current-day-only observations describe the former endpoint. S8 now documents `tariff_type=feed_in`, offset-aware `start_timestamp` and `end_timestamp` requests up to 31 days, and a default day switching to tomorrow from 17:00 Zurich time. The retention period remains unspecified.

The VSE v1 response carries `feed_in` entries in `CHF_kWh` with UTC interval bounds. Historical queries returned 96 quarter-hours for 11 September and [30 November](https://api.bkw.ch/api/dyntariffs/v1/tariffs?tariff_type=feed_in&start_timestamp=2026-11-29T23:00:00Z&end_timestamp=2026-11-30T23:00:00Z), and 100 on [25 October](https://api.bkw.ch/api/dyntariffs/v1/tariffs?tariff_type=feed_in&start_timestamp=2026-10-24T22:00:00Z&end_timestamp=2026-10-25T23:00:00Z). Values now exceed five decimal places. S8 limits feed-in data to personal informational use and requires authorisation for commercial reuse, reproduction or disclosure. Use synthetic feed-in fixtures. Keep this feed out of statutory billing. Any third-party distribution requires separate permission.

- **B1.** On 30 November the inferred rate was 0.915900 CHF/EUR for all 93 matching [Energy-Charts](https://api.energy-charts.info/price?bzn=CH&start=2026-11-30&end=2026-11-30) timestamps available on recheck. S11 calls portal prices indicative. The credit-note FX source and date remain unverified.
- **B2.** S10 describes hourly billing alongside quarter-hourly publication. S17 describes quarter-hourly remuneration. Confirm BKW's invoiced resolution before using a BKW sample.
- **B3.** S10 announces new PV from January 2027, voluntary quarter-start switches for existing installations with suitable metering and general rollout in 2028. S11 and the separate voluntary HKN offer (S28) describe 2026 terms. Check the 2027 agreement for the specific ZEV, meter and HKN arrangements.

### 5.3 Release gate

1. Verify the official BFE distribution and sample (O2). Build the decoder against that contract. Confirm usage, retention and redistribution rights separately from the reference feeds.
2. Validate the first actual publication in staging, including exact unit conversion, precision, timezone and DST. Reconcile a qualifying DSO settlement to the centime using its interval file and credit note (§8, O4–O5). Resolve any mismatch in rates, rounding, payee or VAT treatment before sign-off.
3. Provision the production `bfe_market_price` source and release billing only after sign-off. Each ZEV must separately confirm its own arrangement (§6.1).

Every imported quarter must cover the exact half-open Zurich calendar quarter with contiguous, unique 15-minute intervals. Reject gaps, duplicates, overlaps, off-grid timestamps, hourly data and unsupported precision before storing the affected quarter. Include 92 intervals on spring transition days and 100 in autumn. A revision affecting frozen evidence must preserve billed prices (ADR 0019).

## 6. Settlement contract

### 6.1 Applicable rule and base-remuneration guard

| Situation | Rule | openZEV |
|---|---|---|
| Eligible plant under the 2027 fallback with suitable metering and agreed ZEV settlement | Spot + premium (§6.2) | `statutory_premium` with explicit confirmation |
| Existing plant still covered by Art. 80c | Quarterly RMP, at least the minimum | `bfe_rmp` + floor (#720) |
| Contractual fixed price or greater-of agreement | Agreed terms | Static bands or series + floor |
| Eligible for the spot fallback without a statutory minimum | Spot only | Plain dynamic `feed_in` on the BFE market-price source after Phase C |
| Direct payment to a producer or incompatible entitlements | Verify each producer's terms | Leave that export outside ZEV-wide premium billing |

**Confirmation.** Whenever managers create, edit, schedule or duplicate a premium tariff, they must confirm that the DSO pays the ZEV by agreement, all covered plants share the premium terms, and the agreed allocation pays each producer once (§8). The API requires `feed_in_settlement_confirmed = true` and reports `premium_settlement_required` if missing or false. Other pricing modes clear it. Recheck the declaration when the agreement, plant composition, metering or allocation changes. This records the operator's declaration. openZEV cannot verify the contracts or detect payments outside the application.

**One base remuneration per day.** The billing engine credits direct and percentage feed-in tariffs. Even a 0% band or a tariff without bands counts for overlap checks. A premium tariff is always the `base`. While it is active, no other `base` may overlap it in the ZEV. End the previous base before switching and mark any compatible supplement such as HKN as `add_on`. Existing tariffs default to `base`. A [fixed-share local tariff](2026-12-fixed-share-local.md) also requires a unique base on its active days. Other export stacking remains unchanged.

`Tariff.clean()` enforces this from both sides: saving a premium tariff checks every other `base` feed-in tariff of the ZEV billed by `energy` or `percentage_of_energy`, and saving or extending a `base` feed-in tariff checks every premium tariff. The refusal is a `valid_from` field error with code `premium_base_overlap` and parameters `name` (the other tariff) and `date` (the first shared day). It applies on the tariff API, the `new-version` and `duplicate` actions and archive import alike.

Preflight and generation reject saved overlaps inside the billing period
with [HTTP 409 `premium_base_overlap`](2026-09-dynamic-tariffs.md#92-the-refusal).
Readiness flags the conflicting days.

On PostgreSQL, concurrent tariff and price-band API writes serialize per community before instance-dependent validation. See the [billing spec §3.1](2026-03-tariffs-and-billing-engine.md) for lock ordering, moves and invoice numbering.

### 6.2 Formula

*i* is a quarter-hour interval of BFE's market-price series starting at `ts(i)` (S21), and `q` is the calendar quarter of `ts(i)` in **Europe/Zurich**. `spot_CHF(i)` is BFE's CHF market price for that interval.

```text
premium(q)   = max(0, minimum − RMP_tech(q))   # only when tariff is in statutory_premium mode
rate(i)      = spot_CHF(i) + premium(q)
credit(i)    = kWh_export(i) × rate(i)
credit_total = Σ credit(i), rounded once per line group (§6.3)
```

- `RMP_tech(q)` is the **quarterly** BFE RMP (EnV Art. 12 Abs. 2), not the monthly series.
- The premium applies to every exported kWh in the quarter, including negative-spot intervals (S12, S14, S16, S24).
- `rate(i)` is not floored at zero: the premium can lift a negative spot above zero, or the sum can stay negative.
- **Spot-only tariffs (no minimum):** Do not use `statutory_premium` mode, require no RMP source, and never wait for an RMP.

### 6.3 Units, precision, and rounding

| Quantity | Unit | Precision |
|---|---|---|
| `kWh_export(i)` | kWh | 4 dp (`MeterReading.energy_kwh`) |
| `spot_CHF(i)` | CHF/kWh, net | 5 dp stored (`DynamicPricePoint`), BFE precision pending O2 |
| `RMP_tech(q)` | CHF/kWh | 5 dp exact (`bfe_rmp.PRICE_QUANTUM`) |
| `minimum`, `premium(q)`, `rate(i)` | CHF/kWh | 5 dp (`1.80 / P` may need rounding, O4) |
| `credit(i)` | CHF | Unrounded |
| `credit_total` | CHF | `0.01`, `ROUND_HALF_UP` |

Money is rounded once per **line group**, identified by `(tariff_id, bucket)` in `invoices.pricing`. A producer with personal and community production under one feed-in tariff therefore gets two groups (`default` and `shared` buckets), each rounded once. §10 is a single group.

These are openZEV precision choices. For 70 kWp with self-consumption, `1.80 / 70` is a repeating decimal. At RMP CHF 0.02000/kWh and 10,000 exported kWh, rounding the minimum to CHF 0.02571/kWh yields CHF 57.10 of premium. Keeping the exact quotient until the premium total gives CHF 57.14. Verify the agreed minimum and the DSO's rounding stage before sign-off (O4). A printed average may already be rounded. For example, S10 shows 4,000 kWh at 6.48 Rp./kWh plus CHF 4.40. Those figures give CHF 263.60, while the example prints CHF 263.56. The discrepancy cannot establish a rounding rule.

### 6.4 HKN and VAT

HKN stays outside `rate(i)`. An `add_on` credits the same exported kWh separately. Use it only when its actual scope and pricing can be represented. EKZ suspends HKN at negative **spot** prices, applies seasonal limits and excludes some plants (S13, S14). Aarwangen's agreed HKN rate continues during negative intervals (S27). A constant supplement would over-credit the EKZ case even when the premium makes the final energy price positive.

BFE and the cited tariffs quote net prices (S11, S13, S21, S27).

In `registered` mode, openZEV excludes the signed, rounded totals of local producer credits and all feed-in lines from the participant VAT base. Personal and shared exports enter the subtotal as credits at positive rates and charges at negative rates.

In `inclusive` mode, openZEV adds no input VAT to per-kWh or percentage feed-in lines in any tariff category, even when a negative rate produces a charge. Percentage feed-in uses the gross grid base.

ESTV distinguishes the energy-law ZEV from the taxable entity. A taxable community's domestic electricity sale to the DSO is taxable at the standard rate. Example 3 describes a producer's supply to the community and separate supplies between the community and the DSO (S29). Check who contracts, sells and receives each credit and each party's VAT status. The example does not decide every agency or pass-through arrangement. Producer-side VAT remains unmodelled. The settlement confirmation cannot establish tax treatment.

openZEV applies the same `registered` calculation whether the ZEV buys and resells electricity or collects payment on the producer's behalf. **Release of this VAT treatment remains on hold** pending written confirmation from an external accountant for both arrangements. [Billing spec §4.8](2026-03-tariffs-and-billing-engine.md#48-vat-resolution) defines the calculation and the scope of that confirmation.

## 7. Integration points

### 7.1 Tariff fields and API

| `Tariff` field | Storage and default | JSON field value |
|---|---|---|
| `dynamic_source` | Existing protected, nullable FK to `DynamicTariffSource`. Supplies the BFE market-price series in premium mode | Source UUID string or `null` |
| `feed_in_pricing_mode` | New choice field, `floor` (default) or `statutory_premium` | Choice string |
| `minimum_price_chf_per_kwh` | Existing nullable decimal (`max_digits=8`, `decimal_places=5`). Supplies the floor or statutory minimum according to the mode | Decimal string or `null` |
| `rmp_source` | New protected, nullable FK to `DynamicTariffSource`, default `null`. Supplies the BFE reference series | Source UUID string or `null` |
| `feed_in_settlement_confirmed` | Boolean, default `false` (migration 0024). Per-version declaration described in §6.1. | Boolean |
| `feed_in_role` | New choice field, `base` (default) or `add_on` (§6.1) | Choice string |

`statutory_premium` requires energy billing, `energy_type = feed_in`, a `bfe_market_price` source in `dynamic_source`, a positive minimum, a quarterly reference in `rmp_source` and an explicit settlement confirmation. `floor` requires `rmp_source = null`. `add_on` is available for feed-in energy tariffs (`billing_mode = energy`, `energy_type = feed_in`), except premium tariffs: a premium tariff is the base remuneration by definition. Otherwise `feed_in_role` is refused with `add_on_feed_in_only` or `premium_add_on`. Percentage feed-in tariffs always have the `base` role. The mode, minimum, source links and role are per-version values.

**Market-price source.** The reserved `bfe_market_price` protocol requires `tariff_type = feed_in`. Manual creation and discovery reject the protocol with `bfe_market_price_unavailable`. Phase C will restrict the source to BFE’s official publication URL once BFE documents the format (O2). Examples and tests use synthetic series.

New market-price links require an enabled feed-in source (`market_source_disabled` on `dynamic_source`). This covers creation, relinking, switching into premium mode, moving communities, restoring a tariff and inheriting a source on a new version or duplicate. A correction in the same community may keep its existing link after refresh stops. Disabling refresh preserves historical prices and invoice evidence. The billing release gate still applies.

**Quarterly source.** Validate `rmp_source` by its existing source identity `(url, api_version, tariff_type, tariff_name)`. Require the quarterly publication URL from S7, `api_version = bfe_rmp`, `tariff_type = feed_in` and the configured technology (`pv` or `wasserkraft`) in `tariff_name`. The technology is the plant's, chosen when the tariff is configured; openZEV does not derive it from metering points. At billing time, the RMP point must span the full Zurich calendar quarter containing the reading. A missing point or one with different bounds triggers `quarterly_rmp_missing`.

`TariffSerializer` exposes the fields above for reading and writing through the existing ZEV-scoped `/api/v1/tariffs/tariffs/` collection and detail endpoints.

- `POST` defaults to floor pricing. Premium writes require the declaration in §6.1, including a notes-only `PATCH`. Changing the quarterly reference, including the first switch into premium, also requires an explicit `minimum_price_chf_per_kwh` (`premium_minimum_required`). The old floor or another technology’s minimum cannot supply this value.
- Otherwise `PATCH` uses the stored values for omitted fields. It never changes the mode, reference source or role on its own: an edit that takes a premium tariff out of feed-in pricing sends `feed_in_pricing_mode = floor` and `rmp_source = null`, and one that takes an `add_on` tariff out of feed-in energy sends `feed_in_role = base`, or it fails with the field errors below. A switch to `floor` keeps the stored minimum as the floor unless the request changes it.
- Invalid premium configuration returns HTTP 400 with field-level errors, including a monthly source on `rmp_source` and a source other than `bfe_market_price` on `dynamic_source`.
- The existing `new-version` and `duplicate` actions carry the mode, RMP source, minimum and role from the source tariff, in both modes. They accept explicit overrides for these values. Premium copies may also supply a new `dynamic_source`. Floor copies inherit the original source and reject a different value (`floor_source_inherited`). A static predecessor keeps its bands, the new dynamic version has none and a failed save leaves the old validity dates intact.
- A confirmed new version can close an unconfirmed predecessor. Billing the earlier period still requires separate confirmation.

### 7.2 Billing, frontend, and background jobs

| Where | Change for #804 |
|---|---|
| `tariffs/pricing.py:price_at` | Adds `premium(quarter)` in `statutory_premium` mode and applies the existing floor behaviour in `floor` mode |
| `tariffs/pricing.py:DynamicSeries` | Also serves the quarterly RMP lookup (a BFE point spans a quarter) |
| `invoices/engine.py:TariffResolver.price_at` | `quarterly_rmp_missing` for a missing quarterly RMP and `dynamic_price_gap` for a missing market price |
| `invoices/engine.py:InvoiceGenerationContext.dynamic_series` | Caches the second (BFE) source |
| `invoices/engine.py:preflight_invoice_generation`, `invoices/readiness.py` | Check both sources, the operator declaration and the resolution of all community readings contributing during premium validity. Readiness preserves the date ranges and reports `detail_data.price_issues` ([dynamic tariff spec](2026-09-dynamic-tariffs.md) §9.3). An HKN add-on cannot hide a gap. |
| `tariffs/dynamic/evidence.py:record_invoice_evidence` | Write one row per source: `dynamic_source` and, in premium mode, `rmp_source` |
| `tariffs/views.py:DynamicTariffSourceViewSet` | Count links through either field for tariff usage, distinct community usage and deletion checks. View access to a linked ZEV permits reading history for both sources. |
| `invoices/models.py:InvoiceDynamicSourceEvidence` | Widen `unique_invoice_dynamic_tariff_evidence` from `(invoice, tariff_id_snapshot)` to `(invoice, tariff_id_snapshot, source)`, with a migration. Existing rows already satisfy it; the transfer archive already carries one entry per row with its source |
| `tariffs/dynamic/services.py:tariff_has_dynamic_billing_evidence` and its callers in `TariffSerializer` and `TariffViewSet.perform_destroy` | Also check `rmp_source`, so a billed premium tariff refuses a change of `rmp_source` (`billed_source_change`) and deletion |
| `tariffs/dynamic/pricing.py:PERIOD_PUBLISHED_API_VERSIONS` | Include `bfe_market_price`, so displays anchor on the last covered day as for `bfe_rmp` (BFE spec §9) |
| `metering/models.py:MeterReading.resolution` | `15min` required in premium mode |
| ZEV transfer archive | `TARIFF_FIELDS` includes `feed_in_pricing_mode` (format 12), `feed_in_role` (13) and `feed_in_settlement_confirmed` (14). Both sources travel by natural key. A missing declaration defaults to false and prevents importing an unconfirmed premium. |
| `frontend/src/types/api.ts`, `TariffForm`, `TariffVersionForm` | Extend `Tariff`, `TariffInput` and `TariffVersionInput` with the §7.1 fields; the forms are described below. The displays are Phase D |
| `frontend/src/features/tariffs/errors.ts` (`tariffErrorKeys`) | Translate the §6.1 and §7.1 codes including `premium_settlement_required`, `premium_feed_in_only`, `premium_market_source`, `premium_minimum_required`, `premium_quarterly_source`, `rmp_source_mode`, `premium_base_overlap` (`name`, `date`), `premium_add_on`, `add_on_feed_in_only`, and `bfe_market_price_unavailable` on a source |
| `frontend/src/features/invoices/invoiceTariffProblem.ts` | Single generation, batch generation and the correction preview direct `premium_reading_resolution` to imports. `premium_settlement_required`, `dynamic_price_gap` and `quarterly_rmp_missing` lead to tariffs. Price errors identify the missing time and the relevant source. |
| `tariffs/tasks.py` | Scheduled refresh skips `bfe_market_price`, even if restored as enabled. `bfe_rmp` refresh continues unchanged. |

Personal and community feed-in credits and the informational `local_sale_feed_in_chf` get the premium through `TariffResolver.feed_in_rates`, which looks up prices through `price_at`. Signed totals already work.

**Forms.** New tariffs offer premium pricing once a `bfe_market_price` source exists (Phase C). Such a source's API version reads *BFE market price* / *BFE-Marktpreis* (`pages.dynamicSources.versions`). Labels (en / de):

| Field | Shown | Behaviour |
|---|---|---|
| **Pricing model** / *Vergütungsmodell*: *Fetched price, optional minimum* (`floor`) or *Market price plus statutory premium* (`statutory_premium`) | `TariffForm`: a new feed-in energy tariff or an existing one without price bands, with an eligible source or a saved or draft premium; placed before the source picker it filters. `TariffVersionForm`: the same rule for any feed-in energy version, so a new version or duplicate can replace static bands or an operator series | Switching to premium clears the contractual floor and a `dynamic_source` that is not a market-price source, and sends `base`. Returning to floor clears `rmp_source` and restores the previous role. `TariffVersionForm` then also restores the original price source or bands, and keeps the floor only if the same market series stays selected |
| **Market price source** / *Marktpreisquelle* | Premium mode in both forms | Required. Lists eligible sources (§7.1). A correction warns if its retained source no longer refreshes. A stale choice requires explicit replacement. Without an eligible source, the form keeps the draft and explains why saving is blocked. A version switching from static bands or an operator series selects it explicitly and sends `dynamic_source`, omitting `periods` |
| **BFE reference market price (quarterly)** / *BFE-Referenzmarktpreis (vierteljährlich)* | Premium mode | Required. Lists §7.1 references by technology and warns when automatic refresh is disabled. Replacing or clearing a selected reference clears the minimum. *Add quarterly reference* opens the inline editor. In both forms the inline section fixes the source to quarterly BFE prices and asks for a display label and technology (PV or hydropower). Saving selects the returned reference after the list refreshes and keeps the market price source |
| **PV capacity (DC kWp)** / *PV-Spitzenleistung (DC, kWp)* or **Average gross mechanical power (kW)** / *Mittlere mechanische Bruttoleistung (kW)* | Premium mode, after choosing the quarterly reference | Optional calculator for one installation (`MinimumCalculator`). For PV from 30 to below 150 kWp it also asks a yes/no self-consumption question |
| **Statutory minimum** / *Minimalvergütung* (the existing minimum field) | Premium mode | Required and above zero; in floor mode the field keeps its *Minimum price* label |
| **Settlement confirmation** | Premium mode | Initially unchecked (§6.1). Submitting without confirmation shows a translated inline error until checked. Changing the pricing mode, either source, the energy type or the minimum clears it |
| **Remuneration type** / *Vergütungsanteil*: *Base remuneration* or *Add-on, e.g. guarantees of origin (HKN)* | Any feed-in energy tariff outside premium mode, even without an eligible market source | A premium tariff always sends `base` |

`MinimumCalculator` accepts a positive decimal capacity with a point or comma, applies §4.2 with scaled integers for the thresholds and rounds the suggestion half up to five CHF/kWh decimals. An invalid capacity, or one of 150 or more, clears the suggestion and blocks submission. Clearing the capacity allows entering a verified minimum directly. Only the amount goes into the tariff.

Energy type precedes the pricing model on creation. Leaving feed-in clears the incompatible source, reference, role and premium mode. Both forms explain how to add a separate supplement. The guide shows the conversion from Rp/kWh to CHF/kWh. Both forms wait for the initial source list before saving feed-in pricing. Initial failure offers retry. A failed refresh retains cached choices with a warning. Only a successful empty reference lookup prompts setup. While the inline editor is open, the parent fields and submit action are disabled. Cancel asks before discarding a changed source draft.

`TariffForm` sends the mode, `rmp_source`, role and `feed_in_settlement_confirmed` on every save: `rmp_source` only in premium mode, `add_on` only for a feed-in energy tariff outside it, so an edit that leaves feed-in pricing also leaves the premium. A premium version or duplicate also sends `dynamic_source` and `base`. `TariffVersionForm` sends them only where the fields are shown and otherwise lets the new version or duplicate copy them (§7.1).

### 7.3 Phase C quarter import

The internal `quarter_points` boundary takes a year (2027–9998), quarter
(1–4) and decoded `MarketInterval(valid_from, valid_to, price, unit)` rows.
The decoder must disambiguate timestamps to `datetime.UTC` and preserve
the published Decimal and unit. Validate §5.3 against the requested quarter
independently of row order. Return UTC-ordered `PricePoint` values.

The [offline rehearsal](../../backend/tariffs/dynamic/testdata/README.md#synthetic)
assumes CHF/MWh. Divide by 1,000 exactly, preserving zero and negative prices.
A nonzero digit beyond two decimal places in CHF/MWh cannot fit the current
CHF/kWh field (8 digits, 5 decimals). Revisit storage if BFE needs more.
Report interval failures as `bfe_market_coverage` and unit or price failures
as `bfe_market_price_invalid`. Include at most a row or UTC instant in details.

`store_market_quarter(source, *, year, quarter, intervals)` validates before
locking the source. Verify the locked feed-in protocol and existing interval
boundaries. Apply ADR 0019 to each invoice window. A conflict rolls back
the whole quarter and its coverage. Return the number of changed points
(zero on replay). Generic writes to this protocol fail.

**Billing gate.** `BFE_MARKET_BILLING_RELEASED` is false even for restored
sources. Reject spot-only and premium preflight, preview and generation.
Approval also checks the frozen evidence of the locked draft. Both guards
use `bfe_market_billing_unavailable`. Only calculation tests override the gate.

**Remaining integration.** Pin the official URL and permitted redirects,
download through `tariffs.importers.remote`, decode strictly and submit
quarters individually. Integrate provisioning, refresh status, recovery,
audit and Celery leases and retries. Keep arbitrary URLs and uploads disabled.
Use confirmed joint release times for [readiness](2026-09-dynamic-tariffs.md#93-readiness-coverage)
and complete §5.3 before activation.

## 8. Meter quantities and reconciliation

### 8.1 Payee and plant identity

ElCom staff distinguish common electricity purchases from producer entitlements. By default, Art. 15 EnG applies to each producer even in a physical or virtual ZEV. Payment to the ZEV requires an explicit agreement (S22 §2.22, which addresses VSE HER-CH 2025 §4.3(2)). A common measurement point for billing (e.g. S15) alone establishes neither the payee nor a uniform premium.

Assess each genuine plant using the relevant separate measurements and objective grounds such as different ownership or separate self-consumption. Multiple module fields and inverters may form one plant. Avoid artificial splitting for higher remuneration (S5 annex 1.2 §1, S22 §§1.3, 1.5, 1.9). For example, two separately recognised self-consuming PV plants of 20 and 60 kWp have minima of 6 and 3 Rp./kWh. At an RMP of 4 Rp./kWh their premiums are 2 and 0 Rp./kWh. Applying 180/80 = 2.25 Rp./kWh to both would lose the first premium. Such a ZEV cannot confirm common terms (§6.1).

### 8.2 Allocation

The law does not prescribe a single split for multiple plants behind one connection. ElCom staff suggest Pronovo's HKN methods by analogy (S22 §1.5). S23 §3.10.5 describes simultaneous internal surpluses, agreed DC capacity shares for eligible PV-only installations without EVS, GMP or HEIV participation, and simultaneous measured net generation. In the last example, 40, 35 and 25 kWh of net production share 20 kWh of measured export as 8, 7 and 5 kWh.

openZEV derives export from the physical pool of all ZEV meters. `split_production` allocates local sales proportionally to production and the remainder to export. Both are zero at zero production. Community production uses the existing allocation weights. Unassigned production feeds the pool but receives no invoice credit. Check assignments and that this split fits the agreement. A different DSO allocation or a separate export register can produce different quantities.

### 8.3 Sample settlement for release

Use a redacted 2027 credit, its interval file and the applicable contract. Groupe E describes a quarterly download of quarter-hour remuneration details after the RMP is published. Its credit shows total export and an average that can include HKN (S26). The printed average alone cannot verify settlement.

1. Confirm the payee, plant identity, capacity, meter, product, effective dates and whether any producer has already been paid.
2. Match Zurich quarter boundaries and compare interval export, then each allocation and unassigned share. Explain register netting, losses or gaps before comparing money.
3. Recompute spot value from BFE prices and the premium from eligible kWh and the same quarter's RMP. Reconcile HKN, VAT, rate precision and line rounding separately. Compare the realised export-weighted average with the credit. The duration-weighted tariff preview serves a different purpose.
4. Record any discrepancy and its cause. Treat a different price basis as a discrepancy in its own right. Block release on unexplained differences (§5.3). Routine automated DSO reconciliation remains Phase E.

## 9. Edge cases

1. **Negative spot.** A premium can turn −1 Rp./kWh into +2.5 Rp./kWh with a 3.5 Rp./kWh premium (S26). A more negative spot can still produce a charge (§10).
2. **Quarter boundaries.** `2027-03-31T22:00Z` starts 1 April in Zurich. The first Q2 reading uses Q2's premium even in a cross-quarter invoice.
3. **Unpublished quarter.** Refuse billing with `dynamic_price_gap` for a missing market price or `quarterly_rmp_missing` for a missing quarterly reference. Monthly invoices wait for both publications. No interim spot-only payment or assumed zero premium.
4. **Zero premium.** Where `RMP ≥ minimum`, the confirmed premium tariff still requires a quarterly reference. A separate spot-only tariff has no reference dependency.
5. **Reading coverage.** Check all relevant consumption imports and production exports, including unassigned meters in the community totals (ADR 0013). Require `15min` readings in premium periods. Each billed reading must fit a single market interval.
6. **DST and interval identity.** Price each reading at its own instant. Keep repeated local times distinct and use the exact Zurich quarter bounds (§5.3).
7. **Agreements change.** End the previous tariff before a new one starts. A mid-quarter change still uses the full quarter's RMP for eligible exports within the new validity period.

## 10. Worked example (Synthetic)

Synthetic inputs for one group of invoice lines, pending reconciliation with an actual 2027 credit note (§8.3). For PV below 30 kWp the minimum is CHF 0.06000/kWh. `spot` is BFE’s market price in CHF/kWh. The Q1 PV reference of 0.04210 yields a premium of 0.01790. The Q2 reference of 0.06350 yields zero.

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

**Status.** Calculation, safeguards and displays are implemented. The forms
require an eligible BFE market-price source (§7.1). Tests use synthetic
series. Final invoices require the Phase C importer and release checks (§5.3).

- **A. Calculation:** The tariff fields, validation, API and form changes in §7.1–§7.2, including the `bfe_market_price` protocol value. Update `pricing.price_at`. Test with two stored series (market price and RMP) covering negative rates, the quarter boundary and a zero premium (§10, §13).
- **B. Safeguards:** Both sources covered in single generation, `preflight_invoice_generation` and readiness; distinct codes for missing RMP and missing market price; `15min` resolution check; frozen evidence for both sources; `TARIFF_FIELDS`; base-remuneration guard (§6.1).
- **C. BFE market-price import.** The decoded quarter, atomic writer and synthetic rehearsal are implemented (§7.3). The official adapter, source provisioning, scheduled import and staging settlement remain open (O2, §5.3).
- **D. Displays:** The Tariffs page and tariff overview PDF show the formula and the minimum. A displayed rate combines the market price and RMP of the same quarter; while the current quarter is pending, show the last published quarter's rate labelled with that quarter. Invoices show the realised rate including the premium. As implemented:
  - **Display window.** `dynamic_price_summary` (`tariffs/dynamic/pricing.py`) anchors a premium tariff on the earlier of both sources' last fully covered days (`bfe_market_price` is in `PERIOD_PUBLISHED_API_VERSIONS`), and never later than the reference date. Its window is the Zurich quarter of that anchor, from the quarter's first day up to the anchor, clipped to the tariff's validity; the 30-day window does not apply. Every interval gets `max(0, minimum − RMP)` of that quarter, never a floor. While both series are complete this is the latest quarter both have stored. A quarter missing inside either series is not skipped for an older one, as billing refuses it: without a reference point spanning exactly that quarter, or without any market price in the window, the display shows `unavailable` (no average, no premium); with only some market prices missing, `partial`. The other displays link here rather than restate this rule.
  - **API fields.** The summary adds `quarter` (`"2027-Q1"`, `null` in floor mode and when no window lies within validity) and `premium_chf_per_kwh` (five-decimal string, `null` in floor mode and whenever there is no average).
  - The tariff progression adds each day's quarter premium per stored price and reports a quarter without its reference price as missing prices.
  - The tariff overview PDF prints the quarter in the dates and `Marktpreis + max(0, 6.00 Rp./kWh − Referenzmarktpreis des Quartals)` instead of "mindestens", with its own complete, partial and unavailable footnotes in all four languages.
  - The Tariffs page row reads "Market price + premium CHF 0.0179/kWh, average Q1 2027 (…)", the pane summary adds the formula with the minimum, an unavailable premium rate has its own tooltip, and the price history shows market prices before the premium with a note giving the formula.
  - The participation contract lists only local energy tariffs and the grid base, and invoices bill through `price_at`, so neither needed a change.
- **E. Reconciliation (follow-up):** Report comparing openZEV feed-in credits against the DSO credit note (§8).

**Historical meter readings.** [#1419](https://github.com/splattner/openzev/pull/1419) addresses interval labels on import. Before enabling premium pricing, compare older CSV and spreadsheet imports with the original profile headers and delivery records. An hourly profile mislabelled as quarter-hourly can pass a resolution check. After the importer fix, re-import affected profiles with the original interval and review affected invoices. Obtain actual 15-minute data for any premium period. Dividing an hourly value by four cannot recover the settlement quantities. Sparse intervals alone do not prove an hourly profile.

## 12. Verification and remaining work

| ID | Finding | Release consequence |
|---|---|---|
| O1 | Resolved. Use the RMP of the export quarter (S24 p. 2, S14, S26). | Keep the Q1/Q2 boundary case in §10. |
| O2 | I14Y XML/CSV announced (S31). Verify the interval URL, wire schema, time convention, units, precision, retained history, missing periods and revisions against an official sample. | Live import and final billing await evidence and §5.3. |
| O3 | Resolved on 27 December 2026. AS 2026 761 is definitive (S3, S18). | Use the BFE publication without local FX. |
| O4 | Capacity basis and plant identity clarified (§§4.2, 8). No verified general rounding rule for `1.80 / P`. | Use the agreed, representable minimum and verify rounding in the sample. |
| O5 | Groupe E and Aarwangen describe quarterly settlement (S26, S27). Actual credit-note rounding and VAT remain to be verified. | Reconcile a qualifying credit and its intervals before release (§8.3). |

BKW-specific questions B1–B3 (§5.2) matter for a BKW comparison. Other DSOs can supply the qualifying sample.

### 12.1 Related proposals and acceptance examples

The [fixed-share implementation](2026-12-fixed-share-local.md) uses the full base price subject to §5.3. The remaining proposals do not expand the premium release.

| Proposal | Example to verify |
|---|---|
| [#1317](https://github.com/splattner/openzev/issues/1317) fixed-share local price | Use the eligible feed-in base including premium and the applicable grid sum on a consistent VAT basis. HKN stays separate by default. If enabled, add all active supplements after computing the premium and before sharing the gap. For feed-in 8 and grid 27.6 Rp./kWh, `feed_in + 0.5 × (grid − feed_in)` gives 17.8. Wait for both publications. Decide how differing buyer prices fund one producer credit and handle inverted or negative spreads. |
| [#1317](https://github.com/splattner/openzev/issues/1317) supply and demand, [#939](https://github.com/splattner/openzev/issues/939) simulation | With 1 kWh consumption and 3 kWh production the proposed weight is 1/4, yielding 12.9 Rp./kWh on those prices. No shared energy requires no weight. Specify evidence, explanations and an ADR before implementation. A simulation must leave invoices unchanged. |
| [#690](https://github.com/splattner/openzev/issues/690) internal cost limits | Under Art. 16b EnV (S3), for tenants and lessees with comparable non-participation costs of CHF 100 the flat-rate cap is CHF 80. Under actual costs, CHF 90 costs less CHF 20 external sale proceeds leaves CHF 70, plus at most half of the CHF 30 difference, or CHF 85 total. A midpoint alone cannot prove compliance. |
| [#1023](https://github.com/splattner/openzev/issues/1023) price feed | For an unpublished quarter report the final rate as unavailable. Never silently substitute the last quarter, a zero premium or restricted live data. Enforce scope and redistribution rights before exposing any indicative series. |
| [#727](https://github.com/splattner/openzev/issues/727) tariff audience | A participant opting into an internal certificate charge in April pays nothing for March. Keep that choice separate from the DSO's export HKN contract and any common grid product. |
| [#969](https://github.com/splattner/openzev/issues/969) registered VAT (implemented) | With only a CHF 20.00 local producer credit and a CHF 10.00 feed-in credit (personal or shared), the subtotal and total are −CHF 30.00. The participant VAT base and VAT at 8.1% are both CHF 0.00 (§6.4). |
| [#515](https://github.com/splattner/openzev/issues/515) and [LEG draft](2026-06-leg-billing-model.md) | A participant whose grid operator settles import and export directly must receive no duplicate grid charges or feed-in credits from the community. Verify the producer's applicable VAT status for the supply period before issuing any producer document. |

## 13. Test plan

Encode §10 as fixtures with exact figures:

| Test | Asserts |
|---|---|
| Premium added | #1, #4: `rate = spot + premium`; `local_sale_feed_in_chf` uses the same rate |
| Premium lifts negative spot | #2: `rate = 0.00590` |
| Negative final rate | #3 alone yields a CHF 0.07 charge at `rate = −0.02085`. Even under `levies` in `inclusive` mode, embedded VAT is zero. |
| Quarter boundary | #4 carries the Q1 premium; #5: `rate = 0.08870` (Q2) |
| Zero premium | #6, #7: `rate = spot` |
| Invoice across Q1→Q2 | One line group, total `0.19` (unrounded `0.194118000`) |
| Floor mode unchanged | Same inputs in default mode → `1.11` |
| Spot-only tariff | No minimum, no RMP source: bills spot, never waits for an RMP |
| Premium source validation | Accept a `bfe_market_price` source and the S7 quarterly source; reject a VSE feed-in source on `dynamic_source` and a monthly `bfe_rmp` source of the same technology on `rmp_source`, each with a field error |
| Quarterly RMP coverage | A price point that covers the reading timestamp but spans only one month triggers `quarterly_rmp_missing` |
| Market-price links | Reject disabled links on create, relink, restore and copy. Retain a disabled link on correction and bill from stored prices. Reject conflicting floor overrides (§7.1) |
| Reference source usage | Floor and premium versions in one ZEV count as two tariffs and one ZEV. A viewer can read history through a reference link. An unrelated manager gets 403. A reference link alone blocks deletion with `source_in_use`. |
| Official market-price source | Creation, reuse, probes and manual downloads fail before any request. Scheduled refresh skips the reserved protocol. URL pinning awaits O2. |
| Restored sources and drafts | Stored prices cannot enable billing. Single and batch approval refuse drafts with frozen market evidence even after tariff edits. |
| Quarter coverage on import (`test_bfe_market_price.py`, `test_bfe_market_import.py`) | All four 2027 quarters, both DST changes, signed exact conversion and invalid price or interval refusals. Incomplete input leaves coverage intact. Replays, unbilled corrections and a mixed billed/unbilled revision exercise atomicity. The reserved protocol refuses network access. Live file and fetch tests await O2. |
| Displayed rate period | A displayed rate pairs market price and RMP of the same quarter; a pending quarter shows the previous quarter's rate labelled with that quarter |
| Missing RMP vs. missing market price | Each refused with its own code |
| Settlement declaration | Refuse missing or false confirmation at save, on import, in readiness, preflight and generation. Copies require renewed confirmation. Switching to floor clears it. |
| Unconfirmed premium predecessor | A confirmed successor closes the predecessor without confirming it. Rejected successors leave it unchanged. |
| Coarse reading | Only readings contributing to community totals in the premium window cause `premium_reading_resolution`. Include unassigned meters. The recovery link opens meter imports. |
| Publication and coverage | Readiness distinguishes pending, overdue against an announced target, failed imports and single-source gaps. Without a confirmed target, show both gaps from Zurich quarter close. Missing input always prevents pricing (§7.2). |
| Partial market-price coverage | A market-price point covering only the first five minutes of a reading triggers `dynamic_price_gap` |
| Base overlap | Reject conflicting energy and percentage base payments, allow supplements and verify PostgreSQL serialization alongside invoice numbering (§6.1) |
| Dual-source evidence | A premium invoice stores one evidence row per source; changing a billed tariff's `rmp_source` is refused with `billed_source_change` |
| Billed RMP revision | Changing the RMP of an already billed quarter is rejected (`BilledPriceChanged`); the invoice keeps its frozen evidence for both sources |
| Premium forms (`frontend/tests/tariff-feed-in-premium-form.test.ts`, `tariff-form-mapping.test.ts`, `dynamic-sources.test.ts`) | Source loading and retry, disabled or stale sources, guarded reference creation, mode and role transitions, positive minimum and payload inheritance (§7.2) |
| User guide (`frontend/screenshots/capture.spec.ts`) | `07h-tariff-feed-in-premium` captures a solar tariff with a market price, quarterly PV reference and statutory minimum. The browser supplies both source options for this capture only, then enters 24 kWp and expects CHF 0.06000/kWh without saving the tariff. |
| Changing the pricing model (`tariff-feed-in-premium-form.test.ts`) | A new version or duplicate from static bands or an operator series requires an explicit BFE market source and omits bands in premium mode; a reference from another technology cannot carry the previous minimum over |
| Calculator and declaration (`feed-in-pricing.test.ts`, `tariff-feed-in-premium-form.test.ts`) | Exact PV thresholds, decimal comma, half-up rounding (including 64 kWp → 0.02813), self-consumption, hydro, manual override and translated confirmation errors in both forms |
| Frontend codes (`tariff-errors.test.ts`, `invoice-actions-hook.test.ts`, `invoice-data-review-actions.test.ts`, `invoice-data-review.test.ts`) | Readiness keeps the day count and lists multiple causes. Every §6.1/§7.1 code is translated in four languages, `premium_base_overlap` with the tariff name and a formatted date (its advice: change the dates, or mark the tariff without the premium as an add-on); `quarterly_rmp_missing` shows its own message with the tariffs action in single and bulk generation and the correction preview |

### Acceptance criteria

- [ ] The ZEV receives the payment by agreement. Operators confirm a common premium and an agreed allocation that pays each producer once.
- [ ] Premium-mode feed-in tariff credits `spot + premium(quarter)` per interval from BFE's market prices and RMP, and reproduces §10 to the centime.
- [ ] Existing floor tariffs bill unchanged.
- [ ] A missing price for a billable interval blocks generation and batch preflight. Readiness names the missing input or reports both prices missing during an open quarter.
- [ ] Readings coarser than `15min` are refused in premium mode.
- [ ] Where a premium-mode tariff is active, at most one `base` feed-in tariff applies per day; `add_on` tariffs still credit.
- [ ] Final premium invoices run only after the release gate (§5.3): first import and sample settlement signed off in staging, then the production source created.
- [ ] Every market-price import covers each published Zurich quarter completely, or stores nothing for it.
- [ ] Invoices freeze evidence for both sources, and both travel in the transfer archive.
- [ ] The Tariffs page and tariff overview PDF show the formula, minimum and quarter of the paired inputs. Invoices show the realised rate. The ordinary participation contract covers consumption only. Any future producer settlement document must state the producer terms separately.
