"""Compare one monthly C40 delivery with a roster before anything is imported.

Reads local files only. The report names members by the roster's labels. It never
contains identifiers from the files or XML. Of single intervals it shows only the
first deviation per failed check.
"""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from hashlib import file_digest

from lxml import etree

from allocation.validity import business_tz, civil_date, period_end_exclusive_dt, period_start_dt
from metering.reception.envelope import (
    PARTY_EIC, InvalidEnvelope, profile_valid_on, read_envelope, validate_schema,
)

from .profile import PRODUCTS, SLOT, read_series
from .reconcile import (
    DIRECTIONS, SUBSTITUTE, TEMPORARY, Share, Tally, compare_aggregate, compare_interval, missing_aggregate_quality,
)

MAX_DAYS = 31
LIMITS = (
    "Not established by this check:",
    "- Origin and transmission time. Creation comes from the file itself.",
    "- Purpose. No schema field names a monthly run. The document ID and file name may follow a"
    " convention of the sender, which this check does not interpret. Compare a known daily file of the"
    " same sender, or obtain a run ID, manifest, portal receipt or confirmation.",
    "- The roster. Obtain it from the grid operator independently of the files.",
    "- The rounding rule. A fit to the bound is only compatible with independent rounding of each share.",
    "- E31 schema conformance. No E31 XSD is bundled, only the structure is checked.",
    "- Holders, supply rights, storage and EVS participation of the plants.",
    "- Approval of the month or of the delivery route.",
)


class RosterError(ValueError):
    """Names the field to correct, never its value."""


@dataclass(frozen=True)
class Member:
    label: str
    source: str
    direction: str
    first: date
    last: date


@dataclass(frozen=True)
class Roster:
    community_id: str
    community_type: str
    sender: str
    receiver: str
    first: date
    last: date
    grid_area: str
    members: tuple[Member, ...]


def _field(data, name, pattern, default=None):
    value = data.get(name, default)
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise RosterError(name)
    return value


def _day(data, name, default=None):
    try:
        return date.fromisoformat(_field(data, name, r"[0-9]{4}-[0-9]{2}-[0-9]{2}", default))
    except ValueError:
        raise RosterError(name) from None


def _known(data, where, names):
    if not isinstance(data, dict) or data.keys() - set(names.split()):
        raise RosterError(where)


def read_roster(text):
    try:
        data = json.loads(text)
    except ValueError:
        raise RosterError("JSON") from None
    _known(data, "fields", "community_id community_type sender receiver first last grid_area points")
    first, last = _day(data, "first"), _day(data, "last")
    # Swiss midnight must fit in UTC, including the midnight after the last day.
    if first == date.min:
        raise RosterError("first")
    if last == date.max or not 0 <= (last - first).days < MAX_DAYS:
        raise RosterError("last")
    points = data.get("points")
    if not isinstance(points, list) or not points:
        raise RosterError("points")
    members = []
    for index, point in enumerate(points):
        try:
            _known(point, "fields", "label source direction first last")
            member = Member(
                _field(point, "label", r"[\w ./-]{1,40}"), _field(point, "source", r"\S{33}"),
                _field(point, "direction", "|".join(DIRECTIONS)),
                _day(point, "first", first.isoformat()), _day(point, "last", last.isoformat()),
            )
            if not first <= member.first <= member.last <= last:
                raise RosterError("last")
        except RosterError as exc:
            raise RosterError(f"points[{index}].{exc}") from None
        members.append(member)
    if (len({m.label for m in members}) < len(members)
            or len({(m.source, m.direction) for m in members}) < len(members)):
        raise RosterError("points (repeated)")
    return Roster(
        _field(data, "community_id", "[0-9]{6}-[0-9A-Z]{6}"), _field(data, "community_type", "CT01|CT02"),
        _field(data, "sender", PARTY_EIC), _field(data, "receiver", PARTY_EIC), first, last,
        _field(data, "grid_area", "([0-9]{2}Y[A-Z0-9-]{13})?", ""), tuple(members),
    )


class Report:
    def __init__(self):
        self.lines = []
        self.problems = Counter()

    def add(self, text):
        self.lines.append(text)

    def problem(self, code, text):
        """Use the codes that reception or settlement would report."""
        self.problems[code] += 1
        self.add(f"PROBLEM {code}: {text}")


def _shape(first, last):
    if first == last:
        return "one Swiss day"
    if first.day == 1 and (last + timedelta(days=1)).day == 1 and (first.year, first.month) == (last.year, last.month):
        return "one Swiss month"
    return f"{(last - first).days + 1} Swiss days"


def _header_codes(header):
    node = etree.fromstring(header.xml)
    codes = []
    for path in ("HeaderVersion", "InstanceDocument/VersionID", "BusinessScopeProcess/BusinessDomainType",
                 "BusinessScopeProcess/BusinessSectorType"):
        value = node.findtext(path, namespaces={"": "http://www.strom.ch"})
        if value is not None:
            codes.append(f"{path.split('/')[-1]} {value if re.fullmatch('[A-Z0-9.]{1,8}', value) else '(unexpected)'}")
    return ", ".join(codes) or "none"


class _Check:
    def __init__(self, roster):
        self.roster = roster
        self.report = Report()
        self.start = period_start_dt(roster.first)
        self.slots = (period_end_exclusive_dt(roster.last) - self.start) // SLOT
        # {document type: {(source, direction, product): {slot: watt-hours}}}
        self.volumes = {"E66": defaultdict(dict), "E31": defaultdict(dict)}
        self.conditions = {document: defaultdict(lambda: defaultdict(set)) for document in self.volumes}
        self.repeated = defaultdict(set)
        self.seen = {}

    def slot(self, at):
        return (at - self.start) // SLOT

    def label(self, at):
        return (self.start + at * SLOT).astimezone(business_tz()).isoformat(timespec="minutes")

    def read(self, number, path):
        report, name = self.report, f"File {number}"
        with open(path, "rb") as file:
            digest = file_digest(file, "sha256").hexdigest()
            report.add(f"{name}: SHA-256 {digest}")
            if digest in self.seen.values():
                report.add("  Repeats an earlier file. Skipped.")
                return
            file.seek(0)
            try:
                fragments = read_envelope(iter(partial(file.read, 65536), b""))
                header = next(fragments)
                creation_day = civil_date(header.created_at)
                self.describe(header)
                if header.process != "C40":
                    raise InvalidEnvelope("wrong_process")
                series, foreign, communities = [], 0, set()
                for block in fragments:
                    validate_schema(header, block)
                    series.append(read_series(block))
                    community = block.community_id, block.community_type
                    communities.add(community)
                    foreign += community != (self.roster.community_id, self.roster.community_type)
            except InvalidEnvelope as exc:
                report.problem("leg_format_invalid", f"{name} refused with {exc.code}.")
                return
            except OverflowError:
                report.problem("leg_format_invalid", f"{name} refused. Date out of range in Swiss time.")
                return
        report.add(f"  Blocks: {len(series)}. Sources: {len({(s.source, s.direction) for s in series})}."
                   f" Communities: {len(communities)}.")
        if foreign:
            report.problem("routing", f"{name} refused. {foreign} of {len(series)} blocks name another"
                                      " community or community type.")
            return
        if (header.sender, header.receiver) != (self.roster.sender, self.roster.receiver):
            report.problem("wrong_route", f"{name} refused. Sender or receiver differs from the roster.")
            return
        if header.document_type == "E31" and {s.source for s in series} != {self.roster.grid_area}:
            report.problem("routing", f"{name} refused. Its grid areas differ from the roster.")
            return
        key = (header.sender, header.receiver, header.document_id)
        if key in self.seen:
            report.problem("leg_document_conflict", f"{name} refused. An earlier file has the same document ID.")
            return
        self.seen[key] = digest
        if not profile_valid_on(header.profile, creation_day):
            report.problem("wrong_edition", f"{name}: edition {header.profile} was not valid at creation.")
        for item in series:
            self.collect(header.document_type, item)

    def describe(self, header):
        first, last = civil_date(header.start), civil_date(header.end - timedelta(microseconds=1))
        delay = (header.created_at - header.end).total_seconds() / 3600
        self.report.add(f"  {header.root} ({header.document_type} {header.profile}), {header.process},"
                        f" {header.sender_role} to {header.receiver_role},"
                        f" status {header.status} ({'original' if header.status == '9' else 'replace'})")
        self.report.add(f"  Report period {first} to {last} ({_shape(first, last)}),"
                        f" created {abs(delay):.1f} hours {'after' if delay >= 0 else 'before'} its end")
        self.report.add(f"  Header codes: {_header_codes(header)}")

    def collect(self, document, item):
        key = (item.source, item.direction, item.product)
        offset = self.slot(item.start) - 1
        volumes, repeated = self.volumes[document][key], self.repeated[document, key]
        repeated.update(offset + position for position in item.repeated)
        for position, volume in item.volumes.items():
            at = offset + position
            if at in volumes:
                repeated.add(at)
            volumes[at] = volume
            if position in item.conditions:
                self.conditions[document][key][item.conditions[position]].add(at)

    def windows(self):
        for member in self.roster.members:
            yield member, range(self.slot(period_start_dt(member.first)),
                                self.slot(period_end_exclusive_dt(member.last)))

    def coverage(self, document, name, source, direction, window):
        """Report gaps of one source and return the products with their usable slots."""
        rows = []
        for product in PRODUCTS:
            key = (source, direction, product)
            volumes, repeated = self.volumes[document].get(key), self.repeated.get((document, key), set())
            if volumes is None:
                self.report.problem("leg_coverage_gap", f"{name} {direction}: {product} is missing.")
                rows.append({})
                continue
            missing = [at for at in window if at not in volumes and at not in repeated]
            outside = [at for at in (*volumes, *repeated) if at not in window]
            for found, text in ((missing, "missing"), (sorted(repeated), "delivered more than once"),
                                (sorted(outside), "outside the expected period")):
                if found:
                    self.report.problem("leg_coverage_gap", f"{name} {direction} {product}: {len(found)} intervals"
                                                            f" {text}, first at {self.label(found[0])}.")
            rows.append({at: value for at, value in volumes.items() if at not in repeated})
        return rows

    def quality(self, document, names):
        found = defaultdict(Counter)
        for (source, direction, _), conditions in self.conditions[document].items():
            for code, slots in conditions.items():
                label = code if code in {TEMPORARY, SUBSTITUTE} else "unknown"
                found[label][names.get((source, direction), "?")] += len(slots)
        self.report.add(f"{document} quality: " + (", ".join(
            f"{code} on {sum(found[code].values())} values" for code in sorted(found)) or "no codes") + ".")
        for code in sorted(found.keys() - {SUBSTITUTE}):
            self.report.problem("leg_quality_unfit", f"{document} quality {code} at {', '.join(sorted(found[code]))}.")

    def aggregate_quality(self):
        for key in self.volumes["E31"]:
            _, direction, product = key
            contributors = (codes for other, codes in self.conditions["E66"].items() if other[1:] == key[1:])
            missing = missing_aggregate_quality(contributors, self.conditions["E31"].get(key, {}))
            if missing:
                self.report.problem(
                    "leg_quality_unfit", f"E31 {direction} {product} reports better quality than its contributors"
                    f" in {len(missing)} intervals, first at {self.label(min(missing))}.",
                )

    def run(self, paths):
        report, roster = self.report, self.roster
        report.add(f"Expected: {roster.community_type}, {roster.first} to {roster.last}"
                   f" ({_shape(roster.first, roster.last)}, {self.slots} intervals), {len(roster.members)} points")
        for number, path in enumerate(paths, 1):
            self.read(number, path)
        file_errors = bool(report.problems)
        if not self.volumes["E66"]:
            report.problem("leg_coverage_gap", "No usable E66 file.")
            return report

        names = {(m.source, m.direction): m.label for m in roster.members}
        delivered = {key[:2] for key in self.volumes["E66"]}
        report.add(f"Points: {len(delivered & names.keys())} of {len(names)} delivered")
        unknown = len(delivered - names.keys())
        if unknown:
            report.problem("leg_mapping_missing", f"{unknown} delivered points are not in the roster."
                                                  " Balances are withheld.")
        rows = [(member, window, self.coverage("E66", member.label, member.source, member.direction, window))
                for member, window in self.windows()]
        self.quality("E66", names)
        aggregates = {}
        if self.volumes["E31"]:
            names = {(roster.grid_area, direction): "the aggregate" for direction in DIRECTIONS}
            aggregates = {direction: self.coverage("E31", "E31", roster.grid_area, direction, range(self.slots))
                          for direction in DIRECTIONS}
            self.quality("E31", names)
            self.aggregate_quality()
        elif not file_errors:
            report.add("E31: none. Only a route proven to deliver E66 alone may omit it.")
        if file_errors:
            report.add("A file failed validation. Balances and final totals withheld.")
        elif not unknown:
            self.balance(rows, aggregates)
        return report

    def balance(self, rows, aggregates):
        report = self.report
        tallies = defaultdict(Tally)
        failures = defaultdict(list)
        sums, aggregate_bounds = Counter(), Counter()
        checked = 0
        for at in range(self.slots):
            sides = {direction: {} for direction in DIRECTIONS}
            active = [(member, products) for member, window, products in rows if at in window]
            if any(at not in values for _, products in active for values in products):
                continue
            if any(at not in values for products in aggregates.values() for values in products):
                continue
            checked += 1
            for member, products in active:
                sides[member.direction][member.label] = Share(*(values[at] for values in products))
            comparisons = list(compare_interval(**sides))
            exchange = min(sum(share.total for share in shares.values()) for shares in sides.values())
            for direction, shares in sides.items():
                sums.update({(direction, product): sum(getattr(share, product) for share in shares.values())
                             for product in PRODUCTS})
                aggregate = aggregates.get(direction)
                if aggregate:
                    comparisons += compare_aggregate(
                        direction, Share(*(values[at] for values in aggregate)), shares, exchange)
            for comparison in comparisons:
                check = (comparison.check, comparison.direction)
                if comparison.check.startswith("E31 "):
                    aggregate_bounds[check] += comparison.bound
                tallies[check].add(comparison)
                if not comparison.fits:
                    failures[check].append((at, comparison))

        report.add(f"Balances: {checked} of {self.slots} intervals complete")
        if checked < self.slots:
            report.add("  Incomplete intervals are skipped and final totals withheld.")
        else:
            self.period_totals(sums, aggregates, aggregate_bounds)
        inside = 0
        for (check, direction), tally in tallies.items():
            name = f"{check} {direction}".strip()
            report.add(f"  {name}: {tally.exact} exact, {tally.inside} within the bound, {tally.outside} outside")
            inside += tally.inside
            if tally.inside or tally.outside:
                steps = [f"up to {float(step):g}" for step in tally.STEPS] + [f"above {tally.STEPS[-1]}"]
                report.add(f"    Deviation {float(tally.low):+.3f} to {float(tally.high):+.3f} Wh,"
                           f" mean {float(tally.sum / tally.count):+.3f}, sum {float(tally.sum):+.3f}. Sizes in Wh: "
                           + ", ".join(f"{step}: {n}" for step, n in zip(steps, tally.steps) if n))
        for (check, direction), found in failures.items():
            at, first = found[0]
            who = sorted({str(c.key) for _, c in found if c.key is not None})
            report.problem("leg_balance_mismatch", (
                f"{check} {direction}".strip() + f" fails in {len({slot for slot, _ in found})} intervals"
                + (f" for {', '.join(who)}" if who else "")
                + f", first at {self.label(at)} by {float(first.delta):+.3f} Wh."))
        if inside:
            report.add(f"INFO leg_rounding_difference: {inside} deviations fit the independent half-unit bound."
                       " Require route evidence before treating them as rounding.")

    def period_totals(self, sums, aggregates, bounds):
        """Sum each source separately. Opposing errors cannot clear the interval findings."""
        for direction in DIRECTIONS:
            self.report.add(f"  {direction} in kWh: " + ", ".join(
                f"{product} {_kwh(sums[direction, product])}" for product in PRODUCTS))
            if direction not in aggregates:
                continue
            totals = {product: sum(values[at] for at in range(self.slots))
                      for product, values in zip(PRODUCTS, aggregates[direction], strict=True)}
            self.report.add(f"  E31 {direction} in kWh: " + ", ".join(
                f"{product} {_kwh(value)}" for product, value in totals.items()))
            for product, total in totals.items():
                delta = total - sums[direction, product]
                if delta:
                    bound = bounds[f"E31 {product}", direction]
                    result = "within" if abs(delta) <= bound else "outside"
                    self.report.add(f"    E31 {product} minus E66: {delta:+d} Wh, {result} the"
                                    f" accumulated bound of {float(bound):.1f} Wh.")


def _kwh(wh):
    return f"{wh // 1000}.{wh % 1000:03d}"


def check_delivery(paths, roster):
    """Return the finished ``Report``. Raise only for an unreadable path."""
    report = _Check(roster).run(paths)
    report.lines += ["", *LIMITS]
    return report
