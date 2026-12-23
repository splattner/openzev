# Feature Spec: LEG (Lokale Elektrizitätsgemeinschaft) Billing Model

- Spec ID: SPEC-2026-06-leg-billing-model
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-06-09
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515) (tracking issue)
- Related ADRs: 0001, 0006 as amended by 0037, 0011, 0013, 0016, 0018–0019, 0023, 0026–0030, 0038, 0041–0042, 0045–0046, 0049, 0056–0058. A new ADR is pending (G2).
- Impacted Areas: backend | frontend | async jobs | docs

**Decision requested.** Review the standalone [kWh pilot](#pilot-after-implementation) and direct sales proposal. Before each later billing phase, complete its field, serializer, client and test contracts.

## What changed since the October draft

| Decision | Previous draft | Proposed direction and reason |
|---|---|---|
| Seller | The community bought and resold electricity. | Producers sell directly (A). Defer resale (B) pending clarification for basic-supply customers. |
| Debt and documents | Buyers owed the community, which owed producers. | An agent invoices for named producers. Each retains its claim and default risk and receives a collection statement. |
| Money and corrections | Central settlement, no paid-bill corrections in v1. | Allocate receipts, VAT and credits by seller. Correct paid bills and track producer adjustments and recoveries separately. |
| Tax and contract review | External sign-off required. | [27 December decision](https://github.com/splattner/openzev/pull/1536#issuecomment-8120240358) for direct sales. The project checks mixed VAT documents and mandates. External sign-off is optional. |
| Reach | Excluded collective billing, (v)ZEV members and VAT-registered producers. | Support multiple sellers, prices and VAT treatments from launch. Qualify each profile separately. Add linked communities and automation in stages. |

[#515](https://github.com/splattner/openzev/issues/515) tracks the work. The VNB (network operator) supplies quarter-hour shares and a permanent community ID. The issue's `exchange_pool` and registration-number requirements are obsolete.

## Outcome and implementation order

<a id="43-settlement-data-new"></a>

**Settlement data** → [Phase 1 · Receive and reconcile VNB shares](2026-12-leg-settlement-import.md#3-settlement-data)

| Phase and lead | Deliverable and boundary |
|---|---|
| 0 · Product, [supply and tax](2026-12-leg-supply-decision.md) | Verify direct sales and agency terms alongside the pilot. |
| 1 · Metering, [settlement import](2026-12-leg-settlement-import.md) | One authorised upload route, one LEG, one Swiss month, manual approval and read-only kWh. |
| 2 · Billing, [pricing and preview](2026-12-leg-pricing-preview.md) | Price the entire community. Reserve periods before generation. |
| 3 · Billing, [invoices and settlements](2026-12-leg-invoices-and-settlements.md) | Consolidated consumer invoices, producer statements, separate collection and payment histories. ADR 0037's historical §4.5.2 maps to [changes and correction](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction). |
| 4 · Operations, [delivery and recovery](2026-12-leg-delivery-and-recovery.md) | Verify billing, handoff and recovery before live issue. Apply locking, access, audit, backup and restore safeguards from first persistence. |

### Ownership and interfaces

- `zev` owns communities, parties, grants, points, assignments and links. `metering` owns C40 intake, immutable sources and approved months. Keep [ordinary imports](2026-12-leg-settlement-import.md#1-first-implementation-slice) separate.
- Keep VNB allocations out of `MeterReading`, live series and the ZEV pool. Only the linked ZEV uses `allocation` for its own energy before distributing its LEG share.
- `tariffs` supplies prices. `invoices` handles matching, obligations, documents and [payments](2026-10-payments-and-credits.md). `inbox` holds addressed copies. `audit`, Celery, `zev.transfer` and `backups` support history and recovery.
- Bank reconciliation, payment orders and negotiated deductions for operator services are separate projects. No implicit administrator share.

## Open project decisions

Maintainers document these [release decisions](../ROADMAP.md) outside openZEV.

| Milestone | Required evidence |
|---|---|
| G1 · Before financial release of A | Maintainers complete the [internal comparison](2026-12-leg-supply-decision.md#financial-release-check) against ESTV and ElCom guidance, document uncertainties and verify mixed VAT, blocking, notice and [opt-in](2026-12-leg-delivery-and-recovery.md#invoicing-activation). Evidence pending. |
| G2 · Before phase 1 implementation | Engineering obtains an accepted ADR covering intake, storage, uniqueness, lock order, invalidation, retention and restore. Address ADR 0030 and retain ADR 0013 for ZEV own energy. |
| G2 · Before each extension | Extend the ADR for shared reception, linked communities and financial processing as applicable. Cover cross-community locks, matching, seller claims, credits and recovery. |
| G3 · Before restricted material or live data | Data protection and metering leads verify mandates, routes, sender/recipient access, permitted use, retention, archiving and onward processing. Check publication rights separately. |
| G4 · Before approving any real month | Metering verifies [each route and edition](2026-12-leg-settlement-import.md#monthly-approval-rule) against real data, including schemas, monthly purpose, splits, E31, timing, cutover, holidays, allocation level and precision. Publish tested rounding limits. |
| G5 · Before production or participant access to real results | Operations compares two or more independent authorised deliveries from different VNBs or independently verified routes with sender series, applicable aggregates and settlement statements. Document gaps and verify real replacements for **every enabled route and edition**. |

<a id="pilot-after-implementation"></a>

**Pilot after implementation.** Start with synthetic files covering clean, faulty, corrected and rounded months. They cannot satisfy G4 or G5. The pilot permits no document issue, publication or collection.

1. Agree G3 with a partner. Product records the LEG, VNB, responsible manager, metering lead, month, route and target date.
2. Compare an authorised delivery offline against the VNB roster and totals, without application records. Resolve G4.
3. After G4, import that month in isolation, approve its kWh manually and compare with the VNB.
4. Run pricing and document previews alongside the partner's billing. Explain every difference.
5. Complete G5 with independent and replacement deliveries. Financial release also requires G1, the financial G2 decision and phase 4 acceptance.

**Pilot risk.** Real data may change parsing, monthly evidence, rounding or storage. Version these rules centrally and resolve discrepancies before enabling a profile.

**G3 publication rights.** Check PDF use, schema licences and XML redistribution separately, including [existing test material](#conformance-material). Restrict official examples and customer files to controlled access outside Git. Ship only self-authored examples.

## Shared contracts

### Access and history

Today `zev.models.ZevType` supports `zev|vzev`. Apply `zev.access` per community (ADRs 0027–0028, [0058](../adr/0058-team-access.md)). Admins have platform scope. Managers and viewers derive access directly or through current teams. Active issuers and representatives can manage via party account, linked participation or team. Land ownership alone grants nothing.

Recheck team membership without revoking independent access. Log the actor and applicable `via_teams`. Receiving SDAT or collecting money requires separate authority.

- **R** requires `IsAuthenticated` and `can_view`. **W** requires `IsAuthenticated` and `can_manage`. Recheck actor and disabled state under lock. Resolve parents and nested IDs with `ZevScopedQuerySetMixin` and `BaseZevScopedPermission`. Check scope before counts, filters and creation. `HasZevAccess` alone is insufficient. Managers and viewers can read disabled communities. Preserve protective revocation, including [switch-off](2026-12-leg-delivery-and-recovery.md#invoicing-activation). Mandates and financial safeguards apply to admins too.
- Central reception uses a dedicated route identity. Expose only authorised derivatives. Exclude originals, credentials and cross-tenant metadata from tenant projections, tenant jobs, audit, exports, analytics, MCP and errors.
- Participants see only their permitted quantities and addressed copies (ADR 0045). Preserve inbox history including cancelled bills for linked former members and disabled communities. Exclude live invoices, credits, findings, other members' points and community totals.

Use UUIDs and scoped parents, including a private route for central intake. Convert inclusive Swiss dates (null end open) to half-open UTC intervals (ADR 0026). Transmit exact decimals as strings. Append revisions with predecessor, effective and recorded times, durable actor reference and nullable user FK. Protect referenced evidence. Recheck old and new windows together under [lock](2026-12-leg-delivery-and-recovery.md#lock-order).

API paths are relative to `/api/v1/`. New community lists require `zev_id` and return `{count,next,previous,results}`. GET is read-only.

- Decisions and retriable writes require UUIDs `operation_id` and `expected_revision` (current `revision_id`, null on creation). Identify other replaced objects separately.
- Reauthorise identical retries and return the recorded outcome. Atomically reject stale revisions and ID reuse with changed action or payload (409 `leg_revision_conflict`). Files and cash retain independent identities.
- The server assigns actor, timestamps, computed values, state, `revision_id` and `allowed_actions`.

### Errors and findings

Follow [ADR 0057](../adr/0057-api-error-codes.md) and the [API error contract](2026-12-api-error-codes.md). `ApiErrorSerializer` returns `{code,detail,params?}` with safe English fallback. Preserve field errors, headers, throttling and legacy responses. Check scope, input, revision then live conditions. Return the first conflict with scoped findings. Never auto-retry financial writes.

| Phase | Kind and HTTP status | Code and trigger |
|---|---|---|
| All | Access 403 | `leg_forbidden` for denied actions including non-admin writes to disabled detail objects except protective revocation. Scoped misses return 404. |
| All | Input 400 | `leg_disabled` for otherwise authorised non-admin collection writes to disabled communities except protective revocation. `leg_invalid_request` for invalid range, configuration, operation or unsupported legacy action. |
| All | Conflict 409 | `leg_revision_conflict` for stale revision, fenced job or conflicting operation ID. `leg_action_blocked` for other failed preconditions including ineligible activation, inactive invoicing, unqualified route, unapproved month or blocking finding. |
| 1 | Input 413 | `leg_upload_limit` for oversized requests. Proxies may return uncoded 413. |
| 1 | Conflict 409 | `leg_data_hold` for a relevant open intake or data dispute. `leg_point_referenced` for breaking a retained identity. |
| 1 | Job failure | `leg_route_denied` for unassignable or foreign content, `leg_format_invalid` for invalid XML, profile, process, status, product or slot, `leg_resource_limit` for processing limits, `leg_document_conflict` for changed content under one ID, `leg_worker_failed` for exhausted technical retries. |
| 1 | Blocking finding | `leg_mapping_missing` for an unresolved point, `leg_coverage_gap` for roster, assignment or series gaps, `leg_source_unresolved` for unclear timing, purpose or contradictory versions, `leg_quality_unfit` for temporary or unknown quality, `leg_asset_ineligible` for unresolved or excluded production assets. |
| 1–2 | Blocking finding | `leg_balance_mismatch` for allocation errors beyond the rounding bound. |
| 1 | Information | `leg_substitute` for 56, `leg_rounding_difference` within the bound, `leg_equivalent_source` for a later equivalent delivery. |
| 2–4 | Blocking finding | `leg_terms_missing` for missing or conflicting parties, mandates, HKN coverage, rates, matching, quantity basis or supplier VAT evidence, `leg_price_incomplete` for unavailable, provisional or ambiguous prices, `leg_fee_basis_invalid` for an unallocatable fee. |
| 2 | Conflict 409 | `leg_period_overlap` for colliding reservations, `leg_period_committed` for retiring a binding period. |
| 3 | Blocking finding | `leg_document_pending` for missing producer documentation or payout instructions on a dependent action, `leg_material_change` for changed issued facts awaiting correction. |
| 3 | Conflict 409 | `leg_settlement_conflict` for duplicate, excessive, disputed or wrong-direction cash, deletion of confirmed receipts or an invalid adjustment chain. |
| 4 | Conflict 409 | `leg_dispatch_unresolved` for competing handoff or unresolved delivery. |
| 4 | Input 400 | `leg_archive_invalid` for a corrupt, incomplete or unsupported archive. |

Report findings and job failures in the response body. Failed jobs poll as 200 with safe error, stage and retryability. Reads and reconciliation return `LegFinding {code,kind: 'blocking' | 'informational',params: {check,actions,window?,expected?,actual?}}`. Include next actions. Check block authority before revealing format details. Log permission changes, conflicts and uncertain delivery.

### Client and implementation handoff

Today `config.openapi_contract` selects inbox, notifications and selected tariff operations. Extend the selection, annotate DRF responses and refresh OpenAPI and generated Hey API types (ADR 0056). Expose them through `frontend/src/types/api.ts`. Update its three `zev_type` unions and `VerifyEmailPage` cast. Preserve `approved_at`, `replaces?: InvoiceRef[]`, `replaced_by?: InvoiceRef | null` and distinguish invoice purpose from inbox `DocumentKind`.

Follow the [UI patterns](2026-10-ui-patterns-and-component-catalog.md) and [management reference](2026-04-frontend-management-page-design.md). Key TanStack queries by `['leg',accountId,zevId,scope,resource,filters,revision]`. Discard late responses after scope changes, clear private caches on sign-out and invalidate affected list, detail, readiness, attention and dependent views after writes. Refetch on conflict. Translate codes via `lib/api/errors.ts`, findings, actions and documents in de/fr/it/en. Check permission parity, desktop and 400 px, keyboard, console and PDFs with implementation.

Update baselines at delivery. Phase 1 covers community/access, points, import/quality, audit and transfer. Billing adds tariffs, admin/VAT, invoice lifecycle, payments, inbox, PDF and user guide. Preserve ZEV/vZEV behaviour. Demo with synthetic data only, two sellers, two buyers, a linked boundary, correction, partial payment and uncertain delivery.

## Validation register

Reviewed **23 December 2026** unless otherwise dated. Hashes identify original files. Operator examples reflect practice at review time. Sources alone establish neither eligibility nor access and cannot satisfy G1–G5.

### Law and interpretation

| Source and edition | Finding and limits | SHA-256 |
|---|---|---|
| [AS 2024 679](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2024/679/de/pdf-a/fedlex-data-admin-ch-eli-oc-2024-679-de-pdf-a.pdf), [StromVG, 13 August 2026](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2007/418/20260813/de/pdf-a/fedlex-data-admin-ch-eli-cc-2007-418-20260813-de-pdf-a.pdf) Arts. 17d–17e | Effective 1 January 2026. Formation, participation, representation, self-generated supply, residual demand, invoice request and debtors (phase 0). | `c358a0664c093ba6d94c8e356becc9294b704e4461d289612209c39ad2055376` (AS), `224e2481ec6c324c57ed4e70dbd5ebe51fd823ebd91a35b76dd958dd97fb48ec` (consolidated) |
| [AS 2025 139](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2025/139/de/pdf-a/fedlex-data-admin-ch-eli-oc-2025-139-de-pdf-a.pdf), [StromVV, 1 July 2026](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2008/226/20260701/de/pdf-a/fedlex-data-admin-ch-eli-cc-2008-226-20260701-de-pdf-a.pdf) Arts. 8(4), 19e–19h | Effective 1 January 2026 (Arts. 19e–19h). Supply of metering data to third parties, eligibility, written terms, notices, allocation, network reduction, exclusions and storage. | `75678139f6c4acb8223383944823d5aa708eebeb2a4790e0d4717ffb46081f0c` (AS), `7f7092d6f0cc2575fdfcebae039c61f1cee9a768ab23ff20f300b8de1d01efb2` (July consolidation, reproduced) |
| [Federal explanatory report, 19 February 2025](https://www.newsd.admin.ch/newsd/message/attachments/91799.pdf#page=11), printed p. 9 | Internal electricity origin, residual supply and basic-supply limits. Leaves the intermediary question open. | `6d31afec4d06a6eb0126ae3d8227b184b9fab31bd79551c213edb1f92b1c46fe` |
| [AS 2026 765](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/765/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-765-de-pdf-a.pdf), 25 November 2026 | Enacted for 1 January 2027. StromVV Arts. 12a, 19e(6), 19f(2). Apply by effective supply date (phase 0). | `743108fd021a18cf91af25babefa728d4380c05195ebd9a64d37fa968aaad06d` |
| [BFE 12915, November 2026](https://pubdb.bfe.admin.ch/de/publication/download/12915), §§1.3–1.4 and commentary pp. 4–5 | Explains required VNB tasks, exceptions, EVS/HKN conflict and surplus. A published operator price alone cannot determine legal pass-through. | `16a554b6d589337567e8e4d24e6ccefefd338a6dff680d7131c22ab65ef0b9e3` |
| [ElCom FAQ Energiestrategie 2050, 24 November 2026](https://www.elcom.admin.ch/dam/de/sd-web/weRgj22ICsTE/053-00004_20261124_AN_FAQ%20ES2050%20ab%20Mantelerlass_DE.pdf#page=49), §§2.22–23, 9.1–3, 9.5–8, pp. 17, 49–52 | Secretariat guidance on (v)ZEV withdrawal, producer rights, metering, storage, basic supply, topology, participation by direction and existing calculated data. No reseller authorisation inferred. | `7f64daa851fb49153b703460ef73a0bd95599317232e7d1e5d711bc84fee2ae5` |
| [AS 2026 298](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/oc/2026/298/de/pdf-a/fedlex-data-admin-ch-eli-oc-2026-298-de-pdf-a.pdf), EnV Arts. 12, 12a and 80c from 1 January 2027, [BFE market prices](https://www.bfe.admin.ch/de/referenz-marktpreise) | External fallback and transitional cases only. Confirm current applicability and published quarter with the supplier. | `e1f56929405635c4a5c8febde9ccf25a2e72c8f4bce93ec78d45ce7c4860a93d` (AS) |
| [OR, 1 October 2026](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/27/317_321_377/20261001/de/pdf-a/fedlex-data-admin-ch-eli-cc-27-317_321_377-20261001-de-pdf-a.pdf), Arts. 32–33, 86–87, 400 | Authority to represent, allocation among debts to one creditor, agent's duty to account and remit. | `67428586c4e0d9f275dd4a737a05c0a86d733ee0778a31aa8a910708f112e525` |
| [Federal Supreme Court 5C.129/2006, 11 October 2007](https://www.bger.ch/ext/eurospider/live/de/php/aza/http/index.php?highlight_docid=aza%3A%2F%2F11-10-2007-5C-129-2006&lang=de&type=show_document&zoom=), E. 2 ([DFR copy](https://www.fallrecht.ch/bger/2007/071011_5C-129-2006.html)) | General rule on payment to a third party under an agreement or creditor's authority. Insurance dispute, applied by analogy to receipt in A. | HTML judgment |
| [FINMA Circular 2011/1](https://www.finma.ch/de/~/media/finma/dokumente/dokumentencenter/myfinma/rundschreiben/finma-rs-2011-01-01-01-2017.pdf#page=5), amended 4 November 2020, paras. 8–11 | Creditor-side collection of due claims under the anti-money-laundering rules. Check whose instructions govern forwarding. No blanket finding on holding client funds. | `6b16d779df42c95ab1cb1a688a95ac293b8a0c8d5a28b36cdd09c6165348b819` |
| [MWSTG, 31 March 2025](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2009/615/20250331/de/pdf-a/fedlex-data-admin-ch-eli-cc-2009-615-20250331-de-pdf-a.pdf), Arts. 3, 10–11, 20, 20a, 25–27, 41 | Enterprise and registration, direct agency, platform contracting, VAT rate and invoice corrections. Match documentary attribution to actual conduct. | `70a12249fc654fe061bba7dfdc12071fb4f082b18270d3479aea362ec2a39949` |
| ESTV MBI 17, final text published 26 May 2026, [§8.4.1](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/pages/sectorInfos/cipherDisplay.xhtml?publicationId=1041941&componentId=1851789), [§8.4.2](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/pages/sectorInfos/cipherDisplay.xhtml?publicationId=1041941&componentId=1851794), [§8.4.3](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/pages/sectorInfos/cipherDisplay.xhtml?publicationId=1041941&componentId=1851799) | Domestic sales by plant operators, outward identity of the taxable enterprise, recipients and evidence. The ZEV agency example informs separate supplier sections in phase 0. It gives no LEG-specific invoice ruling. | Final web components, no stable PDF hash |

The [StromVV consolidation labelled 1 January 2027](https://www.fedlex.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2008/226/20270101/de/pdf-a/fedlex-data-admin-ch-eli-cc-2008-226-20270101-de-pdf-a.pdf) retrieved on the review date (SHA-256 `2908fdf69f2bea66934e117c8576d22b08558ef0106700290fd79d520b2eec3d`) still omitted Art. 12a and Art. 19e(6) and showed the earlier Art. 19f(2). Use the published amendment AS 2026 765 above for these changes from 1 January 2027.

### Industry recommendations and standards

| Source and edition | Finding and limits | SHA-256 |
|---|---|---|
| [VSE BD LEG – CH 2025 V2](https://www.strom.ch/de/media/15458/download), December 2025 revision | Industry recommendation. §§4.1, 4.3(3),(6) membership and data authority, §6.1 eligible components, §7.1 separate bills, internal keys and collective option, §§8–10 storage, proportional surplus and HKN. Read §4.1(3)(c) subject to the ElCom position above. | `cd776696e2f191b4f1efa402889a60410db6cf2cc46dec6e1f32553781cd1644` |
| [VSE Metering Code Schweiz, MC – CH 2026](https://www.strom.ch/system/files/media/documents/20261203-be-metering-code-schweiz.pdf#page=32), adopted 3 December 2026, reviewed 25 December 2026, §6.1(3)–(5), pp. 32–33, §7.6.1.5, p. 42, §§8.2–8.4, pp. 50–51 | Industry recommendation. Three decimals for quarter-hour energy, half-up rounding, derived values rounded after they are formed. Equal feed-in and withdrawal sums in the LEG aggregate for the transmission system operator. No rule on who bears a difference between rounded LEG shares. Member series due by the fifth working day, aggregates for the LEG representative by the eighth. Corrections without explanation for three months and still possible afterwards. | `1ef28e507a964b525484aad4f5a78e50ccfc60a27d85b9533fae2d31b6a31d4b` |
| [SIX Swiss Implementation Guidelines QR-bill v2.4](https://www.six-group.com/dam/download/banking-services/standardization/qr-bill/ig-qr-bill-v2.4-de.pdf#page=36), valid from 14 November 2026, p. 36 | The creditor name in the payment part identifies the account holder. The standard grants no authority to collect for multiple sellers. | `3e25a999089553e5f4cc8b21ff94ecf6aab18b7eecc7e92d6ec8c75ff33fdad7` |

### Operator practice

| Evidence | Supported conclusion |
|---|---|
| [lokalerstrom model agreement](https://www.lokalerstrom.ch/betriebsmodelle/leg), [LEG Muster](https://clients.eseassets.ch/swisspower/lokalerstrom/assets/LEG-Gesellschaftsvertrag_Lokaler-Strom_de.docx), §§3.1–3.2 and liability clause, retrieved 24 December 2026, DOCX SHA-256 `d8aec8b733a7ca9f2a1a51360e09d24354ae910cc3029d6824119df456a30e4e` | Simple partnership, separate supply and purchase price clauses, individual buyers still liable to producers. See the [scope decision](2026-12-leg-supply-decision.md#1-working-answers-for-the-first-offer). |
| [UpGrid participation contract](https://help.upgrid.ch/de/articles/18327879-vertrag-leg-teilnahme), §§5–7 | Direct sales, one operator-set tariff, collection in producers' names and producer default risk. At signing the operator deducts 2 Rp./kWh excluding VAT from remittances. |
| [EKZ billing tariff 2026](https://www.ekz.ch/dam/ekz/angebote/solar/stromgemeinschaften/leg-abrechnung/2026-EKZ-LEG-Abrechnung-Tarifblatt.pdf), SHA-256 `45112593a41a423ffd612a9ed954cf8527877d4cd5215753c99aa57bb24364af` | Separate consumer and producer prices. EKZ charges the representative 1.5 Rp./kWh excluding VAT. The representative receives the remaining spread. |
| [ewb.LEG terms](https://www.ewb.ch/media/docs/pdf/agb/AGB_ewb.LEG.pdf#page=2), July 2026, §§9.1–2, SHA-256 `ec6b1f08639e0c8623943e5e9a1d927b8c4a273938b25da920aa567bb5470cd5` | Collection includes a payment guarantee and assumption of default risk unless otherwise agreed. Risk follows the terms of the service. |
| [Swisseldex Datahub manual](https://manuals.datahub.swisseldex.ch/staging/user-manual-staging-de.pdf#page=20), v3.5.0, 22 September 2026, pp. 5, 20, SHA-256 `d3ce929f7faf200e78f2c133e19c9ac7251ab68d29c5809c7bfe32ca48140172` | Staging manual documents FTPES delivery to the recipient server or retrieval from the hub. Verify production provisioning and receipt semantics per route. Direct SFTP is a separate integration choice. |
| [BKW billing explanation](https://strom.bkw.com/de/priv/strom-fuer-haushalte/strom-beziehen-und-verwalten/stromkosten-und-rechnung/leg-rechnung), [WWZ LEG](https://www.wwz.ch/de/privatpersonen/energie/eigenproduktion-eigenverbrauch/leg) | BKW distinguishes VNB and internal billing. WWZ describes the LEG's responsibility for internal charges and credits and data provision to a representative or service provider. Neither establishes two principal supplies. |
| [RWB LEG service](https://www.regionalwerke.ch/privat-geschaeftskunden/angebot/eigenverbrauchsgemeinschaften/lokale-elektrizitaetsgemeinschaft-leg), [Regio Energie Solothurn FAQ, item 08](https://www.regioenergie.ch/zev-vzev-und-leg-einfach-erklaert) | RWB offers optional billing/collection and aggregate remittance to the representative. Regio describes internal purchases and sales through its energy bill. Check actual service scope and disable duplicate collection. Do not infer direct payments to every producer or CT02 from a combined customer bill. |
| [BKW metering tariff 2026](https://www.bkw.ch/fileadmin/user_upload/03_Energie/03_06_Gesetzliche_Publikationen/Tarife___Tarifanpassungen/Tarifblaetter_2026/17_Tarifblatt_Messtarife_2026_DE.pdf), [WWZ metering tariff 2026](https://www.wwz.ch/-/media/privatpersonen/energie/strom/tarife/2026/messtarif-2026.pdf) | BKW lists virtual metering at CHF 15/year excluding VAT. WWZ lists CHF 0 for virtual points and a CHF 0.50 monthly LEG device surcharge. No universal fee or right to recharge follows. SHA-256 for BKW `345e8cc58312fc976897c4bda2acc8db33879ee616def3f28486c773b144c65f`, WWZ `199048b4ced5a855eb3bb7fe29bb580ade73e8644bf6070b4948fe1682f3eda1`. |
| [Pronovo LEG factsheet](https://pronovo.ch/news/lokale-elektrizitaetsgemeinschaften-leg-das-wichtigste-auf-einen-blick/), valid from January 2026, pp. 2–3, retrieved 25 December 2026, SHA-256 `d86ab46e1285704c6b04c4e3b8a738fd36cf01564096e6f0e88c054d2563b45d` | EVS plants excluded, with loss of the feed-in premium. Certificates cover all production. The HKN system cancels own use and LEG consumption automatically. |
| [PVshare FAQ](https://pvshare.ch/de/know-how/faq-zu-vzev-und-leg), retrieved 25 December 2026 | Another billing service checks the internal energy sum every quarter-hour and blocks billing only beyond a rounding tolerance. Its size is not stated. |

### SDAT-CH editions and hashes

VSE short links [13633](https://www.strom.ch/de/media/13633/download), [13628](https://www.strom.ch/de/media/13628/download), [13636](https://www.strom.ch/de/media/13636/download), [13631](https://www.strom.ch/de/media/13631/download) and [13704](https://www.strom.ch/de/media/13704/download) now serve 2026 material. All four direct 2025 PDF links returned 403. The archived copies below match the [import baseline](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer) except for the missing V2 process document.

**Evidence gap.** The [archived process PDF](https://web.archive.org/web/20260112224202id_/https://www.strom.ch/de/media/13628/download) (`54fff8cbc9771c7516d44975178f87b77e2d0e65dae04f09223054162cf02928`) predates V2 and has an obsolete December rule. Only indexed V2 text was available for p. 9. Verify the exact V2 edition before relying on its historical cutoffs.

| Edition | Document and relevant sections | SHA-256 |
|---|---|---|
| 2025, 4 December | [Grundlagen und Definitionen](https://web.archive.org/web/20260112224202id_/https://www.strom.ch/de/media/13633/download) §§1.5, 4.1, 4.9–4.13 | `88beaac3f5174c0d01d53ee8fa283f3db035f876712f0115d21e917a706e8f7e` |
| 2025 V2, 1 November | Messdatenaustauschprozesse §§1.1.2, 1.2–1.2.2, 1.12–1.13 | `8e25fdda790610ab0131a3dad232413f11800a71469df204380fb2ec98d06035` (baseline pin, not reproduced) |
| 2025, 4 December | [Annex 3, Core Components](https://web.archive.org/web/20260112224202id_/https://www.strom.ch/de/media/13636/download) community, products and code lists | `c6aa6ce970b4cc9150340069fd673a6f812413c240aab17659a467df969782ea` |
| 2025, 4 December | [Annex 4, XML schemas §4](https://web.archive.org/web/20260112224202id_/https://www.strom.ch/de/media/13631/download) | `14e9f8a395d14ed5b533c050c959de15d1bc24b206bdef220c610946d26d8179` |
| 2025 archive | Historical 13704 ZIP, E66 1p6 / E31 1p3 schemas and examples (§§1.12.3 and 1.13.3). Identify by content, including the aggregate example whose filename ends in `1p6.xml`. | `7d715163f1ab7cb2f0e0e5d9d3b8ddb9dc6a4a7786edda459b70eb4492019a3f` |
| 2026, 4 December | [Grundlagen und Definitionen](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-grundlagen-und-definitionen.pdf) §§1.5, 4.1, 4.9–4.13 | `46cc0a1e9633e7c74511d2a5fb5a053929813b62596adf3c5680aa97d6f116b7` |
| 2026, 4 December | [Messdatenaustauschprozesse](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-messdatenaustauschprozesse.pdf) §§1.1, 1.2.2–1.2.7, 1.12–1.13 | `77a305f558f58030f7e0106b15e0605bbac18e4b776f91c12bf20c0fefa90257` |
| 2026, 4 December | [Annex 3, Core Components](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-anhang3-core-components.pdf) community, direction, quality and product codes | `013a9755d05abb9b7b9909f0a5d197a8f39fb54d6684de28e2b42ee20d9fa211` |
| 2026, 7 December | [Annex 4, XML schemas](https://www.strom.ch/system/files/media/documents/20261207-be-standardisierter-datenaustausch-ch-anhang4-xml-schemas.pdf) §4 pp. 10–11, both edition windows | `a81c6f66714da536e17c383e9eb42898d413b77f54b099901548901d5cbbe93f` |
| 2026, 4 December | [Example archive](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-beispieldaten%20(1).zip), E66 / E31 2p0 schemas and examples | `e85527f6fbb22767ec424d4c3ea330d9a5bcbf2f789a18c16c25668c9f3c29b0` |

### Conformance material

Text inspection of both archives found two communities (CT01 and CT02) in each example. Both E66 §1.12.3 files repeat `8716867000030` for all three producer blocks. The four document schemas allow 9 and 5 only. Record executable checks separately under [phase 1 acceptance](2026-12-leg-settlement-import.md#7-acceptance).

The [offline E66 bundles](../../backend/metering/importers/sdat_xsd/README.md) contain 54 XSDs for 1p6 and 51 for 2p0, including the eCH dependencies. Preserve notices and check E31 dependencies separately. Include `backend/metering/test_fixtures/sdatch/e66_1_4_4_customer.xml` (official 2025 §1.4.4, SHA-256 `02db4e971439d04ec9165162d2aa73202e0088ac8fb29da76fa8e91eb166558a`) in the G3 redistribution review.
