# Glossary

## A

**Active Participant**
A participant whose **Valid From** date has arrived and whose **Valid To** date is today, later or blank. See [Managing Participants](03-participant-management.md).

**Admin**
System administrator role with unrestricted access to all ZEVs, settings, and user accounts. See [Roles and Permissions](11-roles-and-permissions.md).

**Allocation**
Sharing locally consumed energy in proportion to each participant’s consumption in the same interval. See [How Energy Allocation Works](08-billing-allocation-explained.md).

**Allocation Mode**
Setting on a metering point assignment deciding who pays for that meter: `Personal` (the assigned participant alone, the default) or `Community` (split across every participant by allocation weight). See [Metering Points](04-metering-points.md#shared-common-area-metering-points).

**Allocation Weight**
A plain relative number per participant deciding how much of a shared cost they carry — not a percentage and not a Wertquote. Defaults to `1`, which splits shared costs equally. See [Managing Participants](03-participant-management.md#allocation-weight).

**Allgemeinstrom**
German for common-area electricity: stairwell lighting, lift, laundry, shared heat pump. In openZEV, billed by marking the meter's assignment as `Community`. See [Metering Points](04-metering-points.md#shared-common-area-metering-points).

## B

**Billing Interval**
Frequency at which invoices are generated: monthly, quarterly, semi-annual, or annual. Set in [ZEV Settings](02-zev-setup.md#billing-interval).

**Bidirectional Meter**
A bidirectional meter measures electricity drawn and fed in separately at a metering point. For solar panels behind the meter, only surplus generation registers as feed-in.

## C

**camt.054**
The bank's detailed notification of incoming payments, an XML file from e-banking. See [Importing payments from the bank](09-invoice-management.md#importing-payments-from-the-bank).

**Charge**
A one-off cost such as postage or a repair. It appears under *Other charges* on the relevant invoices and survives regeneration. See [One-off Charges](07-tariff-configuration.md#one-off-charges).

**Community**
See **ZEV**.

**Community Metering Point**
A metering point whose assignment allocation mode is `Community`: its energy and per-metering-point fees are split across every eligible participant by allocation weight instead of being billed to its holder. The holder of record is unchanged. See [Metering Points](04-metering-points.md#shared-common-area-metering-points).

**Community Share** (*Gemeinschaftsanteil*)
The marker on an invoice line item showing that the amount is this participant's weighted share of a community metering point, rather than their own consumption.

**Consumption**
Energy drawn from the grid or ZEV production. Measured by consumption (or bidirectional) meters.

**Coverage**
Percentage of complete days for a metering point, rounded down. The expected reading count depends on the stored interval and the length of the Swiss calendar day. See [How Gaps Are Detected](06-metering-analysis.md#how-gaps-are-detected).

## D

**Data Quality**
Assessment of metering data completeness and health. Green (complete), yellow (some gaps), red (major gaps). See [Metering Analysis](06-metering-analysis.md).

**Draft Invoice**
Invoice in initial state, not yet approved. Cannot be edited, but can be regenerated or deleted. See [Invoice Management](09-invoice-management.md).

## E

**Energy Tariff**
Price per kWh charged for local or grid consumption or credited for production. See [Tariff Configuration](07-tariff-configuration.md).

**Export / ExportedEnergy**
The part of production that the community does not use in the same interval and sends to the grid.

## F

**Feed-In**
Energy produced by a participant (e.g., from solar panels) that is fed back to the community or external grid. Typically credited at a lower price than local energy. See [Tariff Configuration](07-tariff-configuration.md).

**Feed-In Tariff**
Price per kWh credited for participant production fed back.

**Fixed Fee**
Flat monthly or yearly charge (not energy-based). Examples: community admin fee, meter maintenance fee. Charged to each participant, per metering point, or divided between participants — see **Shared Fee** and [Tariff Configuration](07-tariff-configuration.md).

**Flat Rate**
Constant price per kWh throughout the day/period. Contrast with HT/NT (time-of-use).

## G

**Gap**
One or more consecutive days with no readings (missing) or incomplete readings (partial). [Data Quality](06-metering-analysis.md#how-gaps-are-detected) lists each kind separately.

**Grid Energy**
Energy consumed from the external grid (not available from ZEV production). Typically more expensive than local energy. See [Billing](08-billing-allocation-explained.md).

**Grid Tariff**
Price per kWh charged for grid energy consumed.

## H

**HT (High Tariff)**
Higher price per kWh during peak hours (e.g., 06:00–22:00). Used in time-of-use tariffs. Contrast with **NT**.

## I

**Issuer** (*Rechnungssteller*)
The party a ZEV's invoices, contracts and annual statements are from: its name and address head every document, and it is the payee of the QR bill. The role is dated — an earlier document keeps naming the issuer of its own date — and its account manages the ZEV in openZEV. See [People & access](02-zev-setup.md#people-and-access-tab).

**Import**
Process of uploading metering data (CSV, Excel, SDAT-CH) into openZEV. See [Metering Imports](05-metering-import.md).

**Invoice**
Bill generated for a participant covering a billing period. Contains energy charges and fixed fees. See [Invoice Management](09-invoice-management.md).

**Invoicing Period**
Time range covered by an invoice (e.g., January 1–31, Q1 Jan–Mar, etc.).

## L

**Landowner** (*Grundeigentümer*)
Owner of a plot or building in the community. A ZEV can have several, as a vZEV usually does. Being a landowner gives no access to openZEV by itself. See [People & access](02-zev-setup.md#people-and-access-tab).

**Local Energy**
Energy consumed by a participant that is supplied from the ZEV's own production (not the external grid). Typically cheaper than grid energy. See [Billing](08-billing-allocation-explained.md).

**Local Pool**
Total energy available within the ZEV at a given timestamp = min(production, consumption). See [Billing](08-billing-allocation-explained.md).

**Local Tariff**
Price per kWh charged for local energy consumed.

## M

**Manager**
A person who manages a ZEV’s settings, billing and access. The issuer and representative have this access while they hold their roles. Other managers receive it under **People & access**. See [Roles and Permissions](11-roles-and-permissions.md).

**Metering Point**
Point where an energy flow is measured, assigned to a participant for a validity period. Measures consumption, production, or both. Its ID matches imported readings using the identifier supplied by the data source, which may be a device serial number. The point and its physical device are distinct. The German UI calls this a **Messpunkt**. See [Metering Points](04-metering-points.md).

**MSID**
Metering-point identifier used to match imported readings to a metering point. See [Metering Point](#m).

## N

**NT (Night Tariff)**
Lower price per kWh during off-peak hours (e.g., 22:00–06:00). Used in time-of-use tariffs. Contrast with **HT**.

## P

**Party** (*Partei*)
A person or an organisation a community deals with: a participant, the issuer, the representative, a landowner or another contact. One party can be a participant several times (after a move within the community) and hold several roles. See [People & access](02-zev-setup.md#people-and-access-tab).

**Participant**
Member of a ZEV community with metering points and energy consumption/production. See [Managing Participants](03-participant-management.md).

**Period**
Time window for billing or analysis (day, week, month, quarter, year).

**Price band**
One price of a per-kWh tariff, with the times, weekdays and months it applies (flat, HT, NT, or a named time band). See [Tariff Configuration](07-tariff-configuration.md#tariff-periods).

**Production**
Energy generated by a participant (e.g., solar) and fed back to the community/grid. Measured by production (or bidirectional) meters.

**Production Meter**
See **Metering Point**, type *Production*.

## R

**Representative** (*Vertretung*)
Who represents the community toward the grid operator, for example a property management company. The role is dated, and its account manages the ZEV in openZEV. See [People & access](02-zev-setup.md#people-and-access-tab).

**Reading**
Single-point measurement of energy consumption or production at a specific timestamp. Unit: kWh.

**Resolution**
Aggregation level of a metering chart: hourly, daily, or monthly. Readings themselves are usually 15-minute or hourly values. See [Metering Analysis](06-metering-analysis.md).

## S

**SDAT-CH**
Swiss standard for metering data exchange. openZEV imports E66 `ValidatedMeteredData` files for ZEV/vZEV billing (manual XML/gzip upload) — not all-role SDAT-CH exchange. See [Metering Imports](05-metering-import.md).

**Self-Consumption / Self-Sufficiency**
**Self-consumption** measures how much production is used locally.
**Self-sufficiency** (autarky) measures how much consumption is covered by that production.
If the community uses 60 of the 80 kWh it produces and consumes 100 kWh in total,
its self-consumption rate is 75% and its self-sufficiency rate is 60%.

**Surplus Metering / Net Metering** (*Überschussmessung*)
When generation sits behind a bidirectional meter, the meter records only
surplus feed-in and the remaining grid draw. The electricity used directly in
the building never crosses the meter. Gross production metering uses a
separate meter to record all generation. With surplus metering, openZEV hides the
meter-based self-sufficiency rate. [Your own energy data](20-energy-data.md)
can supply the missing figures. See [Generation behind the meter](04-metering-points.md#generation-behind-the-meter).

**Sent Invoice**
An invoice sent by email or marked as sent after delivery by another method. See [Invoice Management](09-invoice-management.md).

**Shared Fee**
A fixed fee where the configured amount is what the **whole community** pays, divided between the participants active in each billed month — rather than what each participant pays. Used for jointly carried costs such as a caretaker contract or insurance.

**Split Key**
Setting on a shared fee tariff choosing how the amount is divided: equally between participants (the default) or by allocation weight. See [Tariff Configuration](07-tariff-configuration.md#how-a-shared-fee-is-split).

## T

**Tariff**
Pricing rule for energy or fixed fees. Can be energy tariff (per kWh) or fixed fee (monthly/yearly, per metering point, or shared). See [Tariff Configuration](07-tariff-configuration.md).

**Timestamp**
Specific point in time when a reading was recorded (e.g., 2026-01-15 14:00:00).

**Timezone**
Offset used to interpret a timestamp. Readings are stored as exact moments in
time; days, billing periods, tariff hours and charts use Swiss time
(CET/CEST). Timestamps without an offset in an import file are read as Swiss
time unless the import says *UTC*. See [Metering Imports](05-metering-import.md#timestamp-handling).

## V

**VAT**
Value Added Tax. In Switzerland, 8.1% (standard rate since 2024). How openZEV applies it depends on the ZEV's VAT treatment. See [ZEV Setup → VAT Configuration](02-zev-setup.md#vat-configuration).

**Viewer**
A person with read-only access to the community’s management data. See [Roles and Permissions](11-roles-and-permissions.md).

**Validity Period**
Date range during which a participant or a participant-meter assignment is active. Defined by **Valid From** and **Valid To** dates.

## W

**Wertquote**
The legal value quota of a property share under Art. 712e ZGB. openZEV does **not** model it: the allocation weight is a plain relative number a community sets for itself. You may enter value quotas as weights, but that is a community decision, not a legal mapping the system enforces.

## Z

**ZEV / vZEV**
Zusammenschluss zum Eigenverbrauch (self-consumption community) under Swiss law: members share locally produced energy. In a ZEV they sit behind one grid connection; in a virtual ZEV (vZEV) they keep their own connections. See [ZEV Setup](02-zev-setup.md).

**ZEV Scope**
Data isolation boundary for a ZEV. Managers and viewers reach only the ZEVs they have access to. Participants see their own data and, when the privacy threshold is met, community totals.

---

## Related Concepts

### Billing Model

For each interval, openZEV splits consumption between local and grid energy,
then applies the tariffs in effect at that time. It totals the charges over
the billing period and adds any fixed fees. See [How Energy Allocation and Billing Work](08-billing-allocation-explained.md).

### Data Privacy

Participants see their own data and, when the privacy threshold is met, community totals.
Managers and viewers see only communities they can access. Administrators see all data. See
[Roles and Permissions](11-roles-and-permissions.md).

### Audit Trail

A record of actions, dates and changes. Admins see all events. Managers and viewers see events for their communities. See [Roles and Permissions](11-roles-and-permissions.md).

## Feature Matrix by Role

See [Roles and Permissions](11-roles-and-permissions.md#access-control-matrix) for the complete access matrix. Note that an account is either an admin or a user; a user's access comes from each community — as manager, viewer or participant.
