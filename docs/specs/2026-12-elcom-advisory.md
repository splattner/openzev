# ElCom price comparison before issue

- Spec ID: SPEC-2026-12-elcom-advisory
- Status: Completed
- Created: 2026-12-29
- Scope: Minor feature, tariffs API, frontend and guides
- Related: [#690](https://github.com/splattner/openzev/issues/690), [ADR 0056](../adr/0056-generate-api-contract-from-drf.md), [savings](2026-12-participant-savings.md), [VSE preview](2026-09-vse-tariff-import.md#91-elcom-comparison)

## Decision and evidence

Checked 29 December 2026. Separate the operator's annual example, the configured
rates and the applicable agreement. Managers need to spot outliers before
issuing a document. A participant's cost without participation is unknown.

| Evidence | Consequence |
|---|---|
| [EnV Art. 16a–b](https://www.fedlex.admin.ch/eli/cc/2017/763/de#art_16_b), consolidated [1 July 2026](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20260701/de/pdf-a/fedlex-data-admin-ch-eli-cc-2017-763-20260701-de-pdf-a.pdf#page=18) and [1 January 2027](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2017/763/20270101/de/pdf-a/fedlex-data-admin-ch-eli-cc-2017-763-20270101-de-pdf-a.pdf#page=18), pp. 18–19. [AS 2026 761](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/761/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-761-de-pdf-a.pdf) leaves these provisions unchanged. | For landlords charging tenants or lessees in physical and virtual ZEVs. Consider each person's cost B without participation for the same quantity. Flat internal costs including ancillary costs ≤ 0.8B. Actual internal costs N after external sales of internally generated energy are deducted can be charged up to B. If lower, add at most half the saving. A technical percentage or producer-share cap selects neither method. |
| [BFE commentary, 20 Nov 2024](https://pubdb.bfe.admin.ch/de/publication/download/11920#page=18), printed pp. 16–17. [ElCom FAQ, 24 Nov 2026](https://www.elcom.admin.ch/dam/de/sd-web/weRgj22ICsTE/Fragen%2520und%2520Antworten%2520zur%2520Energiestrategie%25202050%2520ab%2520Mantelerlass.pdf#page=14), §2.16. | Grid-operator metering is external, including multiple vZEV points. Art. 16a treats it separately from consumption-based allocation. Where external costs include internal distribution infrastructure, §16a(3) limits those costs too. Internal costs include private measurement, data, billing and the applicable distribution share. No universal instruction to subtract metering from B follows. |
| [EnergieSchweiz guide v3.0, May 2023](https://pubdb.bfe.admin.ch/de/publication/download/9329#page=16), pp. 15–17. [ElCom 2027 declaration](https://www.elcom.admin.ch/dam/de/sd-web/r2cyvoFjFaT1/Wegleitung%20zur%20Tarifdeklaration%20f%C3%BCr%20Tarife%202027%20-%20DE.pdf#page=6), §§7.3, 8.2–8.3. | The guide recommends splitting variable and fixed charges where a base fee applies, or using the corresponding ElCom profile as a simplification. It predates separate metering. Check applicable VAT, load times, standing and demand charges. H3 and H4 both use 4,500 kWh but differ in appliances. Annual fees are CHF, averages are Rp/kWh, with possible rounding differences. |
| [ElCom standard product via LINDAS](https://energy.ld.admin.ch/elcom/electricityprice), [attribution required](https://ld.admin.ch/vocabulary/TermsOfUse/Provide-the-Source). [Münsingen 2027](https://energy.ld.admin.ch/elcom/electricityprice/observation/616-625-H4-standard-2027) and [2026](https://energy.ld.admin.ch/elcom/electricityprice/observation/616-625-H4-standard-2026), [Zürich 2026](https://energy.ld.admin.ch/elcom/electricityprice/observation/261-565-H4-standard-2026) and [2027](https://energy.ld.admin.ch/elcom/electricityprice/observation/261-565-H4-standard-2027). | IWM H4 2027 net 11.800 energy + 13.017 grid + 2.300 federal + 1.500 local + 2.000 meter = 30.617. VSE preview excludes metering (28.617). Excluding CHF 84/year too gives 26.750333333. Use published totals 31.863, 24.758 and 24.632 for the other three. Their sums are 0.001 higher. |
| [VSE schema, tariffType grid](https://tariffconverter.strom.ch/ch-electricity-tariffs-openapi.yml), [IWM JSON](https://www.inframuensingen.ch/download/documents/7a/jm5x79j8nbsz8z1e5i49zf5j96p2a4/tarife_iwm_2027.json) and [2027 tariff sheet, p. 2](https://www.inframuensingen.ch/download/pictures/b9/nnwmgfw3bh162891bw81e0ls1g8fsn/2027_stromtarife.pdf#page=2). | Grid 13.45 = 10.60 + 0.19 + 2.20 + 0.10 + 0.17 + 0.19. Adding the Art. 35 levy again overstates a positive percentage base. An omission lowers it. Do not repair prices or attribute a gap to one component. |

Measurement at [LINDAS](https://lindas.admin.ch/query) on the review date:
select H4, product/standard and gYear 2026 or 2027, require operator, municipality,
total, energy, gridusage, aidfee, charge, meteringrate and fixcosts. One row
per operator and municipality. Absolute difference of 0.001 between total
and the five summed components in 945/2,267 and 594/2,242 respectively.
1,351/2,242 in 2027 had fixcosts over CHF 45 (1 Rp/kWh for H4).

## Options and boundaries

1. A representative contract row misses time bands and additional lines.
   H4 less metering still includes the standing fee.
2. Replaying consumption requires private readings unavailable before first
   issue and still cannot determine the agreed method.
3. **Chosen** — extend the existing offline savings profiles. Contrast a
   dated local rate with annual and variable benchmarks. A variable grid
   difference stays neutral even over 1 Rp/kWh. Removing annual charges
   eliminates the IWM standing-fee gap but different products, tariff
   weighting and rounding prevent diagnosing a missing levy. Keep the
   separate VSE selection checks. No assignments, migration or bill changes.

## Acceptance and risks

- Match the saved ElCom ID, site postcode, exact year and unique municipality.
  Omit conflicting, discounted or unusable profiles. No geographic averages,
  product-name join, fallback year or network access in serving processes.
- Use Decimal, dated VAT, all relevant active per-kWh lines and the same direct
  grid base as the document. Distinguish the first clause row from their sum.
  For changing, restricted, dynamic, missing or nonpositive inputs withhold
  misleading ratios. Test fixed share with and without cap.
- Surface strictly high prices as reasons to review the operator sheet,
  profile, fees and method. Explain a conditional 80% illustration and actual
  costs. Never mark a price compliant. Test equality and rounding.
- Existing tariff read scope including viewer and disabled-community reads,
  no participant-only access. Show guidance before contract issue and
  tariff-overview delivery, independent of PDF availability and immutable reads.
  A failed comparison must leave the document actions usable.

## Offline data and recovery

Run `manage.py fetch_elcom_profiles 2026 2027` with all years to retain.
The existing `SITE_QUERY` resolves the operator and connection postcode
against the territorial graph and all categories for each year before
restricting the observation to `product/standard`. Keep exactly one municipality.
Require total, meteringrate, fixcosts, energyfixcost, gridpowerprice,
energypowerprice, gridusagediscount and energydiscount. Reject malformed site,
observation and price bindings during refresh. Omit discounts and conflicting prices or
observation IDs for a category. Reject a year missing any whole category.
Refresh the VSE H4 fixture separately for the same years. Compare common
observations on municipality, total and metering before release. Different
coverage is expected because the two readers require different fields.

`tariffs/reference/elcom_profiles.csv` contains year, operator_id, postal_code,
municipality_id and triples `<code>_total`, `<code>_meter`, `<code>_annual_chf`
for H1–H8 and C1–C7 in `ANNUAL_KWH` order. Empty triples are unavailable.
The last field sums the four annual energy and grid base and demand charges.
Require positive municipality, finite nonnegative amounts, total below
1,000 Rp/kWh and positive variable portion. Compute variable net as published
total minus metering minus 100 × annual CHF / annual kWh, Decimal half up to
nine places as in savings. The 29 December refresh retained 3,472 site rows
for 2026 and 3,414 for 2027. All 93,099 variable prices matched the previous
fixture. A missing or unreadable fixture, duplicate site key, missing year,
or operator ID without a unique directory record gives no advisory.
The cache lasts for the process. Deploy or revert the fixture and reader
together and restart the serving processes. No database change or backfill.

## Read API and comparisons

`ElcomAdvisoryView` serves `GET /api/v1/tariffs/elcom-advisory/` with
`zev_id` (required UUID) and `as_of` (optional ISO date, default
`timezone.localdate`). `IsAuthenticated` and `HasZevAccess` are followed by
`zev.access.can_view`. Admins, managers and viewers may read, including for
disabled communities. Anonymous and participant-only accounts receive 401
and 403 respectively. Missing or inaccessible communities return 404 for
otherwise authorised accounts, invalid query fields 400. No participant,
meter, invoice, contract or method input. Use the tariff error schema and
the checked OpenAPI response, exposed as `ElcomAdvisory` in TypeScript.

- Return `as_of`, nullable numeric `operator_id`, `operator_name` (empty on
  failure), nullable numeric `municipality_id`, `vat_mode`, nullable
  `vat_percent`, `status`, `prices` and `profiles`. All monetary values and
  percentages are decimal strings. Prices are in Rp/kWh unless marked CHF.
  An unavailable site returns 200 with `status=unavailable`, null prices and
  an empty profile list.
- `prices` gives ordered `grid_names`, `local_names`, booleans `fixed_share` and `local_reviewable`,
  nullable `cap_percent` and nullable prices. `grid_base_rp` uses the
  document's `display_grid_base_summary` for a constant direct grid base.
  `grid_rp` is its final price if constant over the day. Exclude grid
  percentage add-ons. Sum every active local per-kWh line. `local_base_rp`
  is the sum before VAT treatment with constant inputs. `local_rp` and
  `local_high_rp` are the minimum and maximum final local price. Exclude
  subscriptions and separate fees. The standard contract takes the first
  rendered row for its summary and rule. Its representative bands, display
  rounding and input VAT treatment can differ from this calculation.
- Resolve the complete Swiss civil day with `published_series` and
  `resolved_slots` using stored points, time bands, applicable feed-in reference
  lines and the configured producer share and optional cap. Use both repeated
  autumn hours. A missing interval suppresses that component's daily price.
  `not_registered` leaves entered prices final, `inclusive` folds in applicable
  input VAT, `registered` adds output VAT. Always add the dated VAT rate to
  the ElCom net amounts for the final-price examples.
- For a site with reference profiles and an active local supply and demand
  tariff, report `requires_allocation` before trying to quote the day. Keep
  the component names and reference profiles. No local rate or comparison
  can be derived without the community's measured quarter hours.
- Require a unique dated VAT record (`vat` otherwise, net reference only).
  A dated local review requires complete local energy, a positive daily
  minimum and only positive, unrestricted static flat bands, excluding
  per-kWh metering. Fixed shares need no bands of their own. For percentages
  and fixed shares apply the same checks to the direct grid and applicable
  feed-in dependencies. Independent local rates can warn even if grid rates
  cannot be assessed. `prices.local_reviewable` distinguishes this from
  cases with no automatic assessment.
- Annual ratios and grid differences also require valid, complete direct
  grid energy. Report missing coverage (`missing`), nonpositive rates
  (`nonpositive`), restricted or dynamic inputs (`varying`) or metering
  (`metering`). Require all relevant tariff versions and a single VAT row
  to cover January through December (`changing` otherwise). Only `ready`
  permits ratios and differences. A midyear flat price can still warn for
  the selected date. No full year of participation is assumed.
- Each profile has `code`, integer `annual_kwh`, `total_net_rp`, `meter_net_rp`,
  `annual_net_chf`, `variable_net_rp`, and when VAT is known `variable_rp`,
  `total_rp`, `example_rp` (80% of the latter). `local_percent` is 100 ×
  local / variable rounded half up to one decimal. `grid_difference_rp` is
  the signed difference of displayed grid and variable amounts, always
  neutral. Classify `review` using prices rounded half up to 0.001 Rp/kWh,
  never the ratio. First strict exceedance wins in order of `total`,
  `example`, `variable`, otherwise null. With IWM H4 2027 and synthetic zero
  VAT, 24.494 equals the displayed illustration, 24.495 prompts a conditional
  flat-rate review, 30.618 prompts a full-price review. Fees can put the
  variable amount below 80%, so a smaller excess may still merit a product
  check. No positive verdict, endorsement or automated correction.

## User flow and verification

- `ElcomComparison` hides when both site fields are absent. With one field,
  direct a writer to settings or a viewer to management. With both fields,
  show dated results and disclose the source, VAT, fees and agreement limits.
  Start at H4 and open the picker for an unavailable selection. Persist only
  the profile code in session storage per account, role and community, with
  an in-memory fallback. A preview override expires with that dialog.
- Key reads by community, account, role, revision and day. Cancel even
  pending initial reads before invalidating after a write. Never await an
  advisory to complete a save. Keep the picker during refresh, withholding
  prices and warnings until a successful current read. Explain offline
  pauses and allow retry after errors.
- `ContractPreview` uses the Swiss business date before a writable,
  non-anonymised contract POST. A re-download may reuse an older snapshot.
  Never infer the first printed tariff from active names. Cancel and scope
  switches issue nothing. Direct archived, history and viewer reads skip it.
- `OverviewDateDialog` and the tariff-overview option of `IssueReportsDialog`
  use their own chosen date for comparison and document, including after
  midnight. Choosing **All versions** downloads directly. No profile enters the saved
  note, recipients, issue payload, snapshot or PDF. No advisory gates issue.
- Backend ElCom suites cover matching, source consistency, VAT, permissions,
  snapshots, fixed shares, day-only warnings, gaps and clock rollback.
  Frontend coverage includes `elcom-invalidation`, `participant-write-scope`
  and `tariff-elcom-advisory` for stale reads, scope, keyboard and document
  actions. Existing invoice and document suites cover actual generation.
