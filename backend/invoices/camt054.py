"""Read Swiss camt.054.001.04 and .08 without DTDs, entity resolution or network access."""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

from django.utils import timezone
from lxml import etree
from stdnum import iso11649
from stdnum.ch import esr

MAX_CAMT_FILE_BYTES = 8 * 1024 * 1024
SUPPORTED_VERSIONS = ("04", "08")

_NAMESPACE = re.compile(r"\Aurn:iso:std:iso:20022:tech:xsd:([a-z]{4}\.[0-9]{3})\.001\.([0-9]{2})\Z")
_ZERO = Decimal("0")
_MAX_AMOUNT = Decimal("99999999.99")
# Return of a credit transfer and the adjustment of a credit. Banks may book these as an
# ordinary debit instead of setting the reversal indicator.
_RETURN_CODES = frozenset({"RRTN", "CAJT"})
_NO_END_TO_END_ID = "NOTPROVIDED"


class Camt054Error(Exception):
    """The file cannot be read. ``code`` and ``params`` are safe to return to the client."""

    def __init__(self, code: str, detail: str, **params):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.params = params


@dataclass(frozen=True)
class BankMovement:
    """One credit, or the reversal of one, at the level of a single payment."""

    account: str
    # The IBAN printed on the slip, if the bank names it. With a QR-IBAN, ``account`` is the
    # ordinary IBAN behind it.
    slip_iban: str
    dedupe_key: str
    # Identifies the entry on the account, "" when the bank does not number it. An entry the
    # bank reports without a separate payment identity has ``dedupe_key == entry_key``.
    entry_key: str
    amount: Decimal
    currency: str
    is_reversal: bool
    booked_on: date
    value_date: date | None
    reference: str
    # Retain ambiguous candidates for community access and anonymisation only.
    references: frozenset[str]
    debtor_name: str
    remittance: str
    is_entry_total: bool
    has_transaction_id: bool
    single_detail: bool
    is_copy: bool


@dataclass
class BankNotification:
    movements: list[BankMovement] = field(default_factory=list)
    skipped: int = 0


@dataclass(frozen=True)
class _Detail:
    node: etree._Element
    amount: tuple[Decimal, str]
    direction: str
    number: str


@dataclass(frozen=True)
class _Entry:
    node: etree._Element
    account: str
    amount: tuple[Decimal, str]
    booked_on: date
    value_date: date | None
    key: str
    slip_iban: str
    numbers: Counter
    count: int


def parse_camt054(content: bytes) -> BankNotification:
    """Read one camt.054 document, or raise :class:`Camt054Error`."""
    if len(content) > MAX_CAMT_FILE_BYTES:
        raise Camt054Error(
            "camt_too_large", "The bank file is too large.", limit_mb=MAX_CAMT_FILE_BYTES // (1024 * 1024),
        )
    return _Reader(_parse_root(content)).read()


def _parse_root(content: bytes):
    parser = etree.XMLParser(
        resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False,
        remove_comments=True, remove_pis=True,
    )
    try:
        root = etree.fromstring(content, parser)
    except (etree.XMLSyntaxError, ValueError) as exc:
        raise Camt054Error("camt_invalid_xml", "The file is not a readable XML document.") from exc
    if root.getroottree().docinfo.doctype:
        raise Camt054Error("camt_invalid_xml", "The file is not a readable XML document.")
    return root


def normalize_reference(value: str) -> str:
    """The stored form of a QR reference or creditor reference: no spaces, capitals,
    and a QR reference with the leading zeros some banks drop."""
    value = re.sub(r"\s", "", value or "").upper()
    if value.isascii() and value.isdigit() and len(value) < 27:
        padded = value.zfill(27)
        return padded if is_valid_reference(padded) else value
    return value


def is_valid_reference(value: str) -> bool:
    if re.fullmatch(r"[0-9]{27}", value):
        return bool(int(value)) and esr.is_valid(value)
    return bool(re.fullmatch(r"RF[0-9]{2}[A-Z0-9]{1,21}", value)) and iso11649.is_valid(value)


def references_in_text(text: str) -> set[str]:
    """Valid references a payer typed into the free text instead of the reference field.

    Only the shapes openZEV prints: 27 digits, or ``RF`` followed by 22 digits. The check
    digits make an accidental match in other text practically impossible.
    """
    # Match each complete reference before removing separators. Squeezing
    # all the digits first joins two references separated by a space.
    pattern = r"\b(?:RF(?:[\s.-]*[0-9]){22}|[0-9](?:[\s.-]*[0-9]){26})\b"
    candidates = (re.sub(r"[\s.-]", "", match) for match in re.findall(pattern, text.upper()))
    return {candidate for candidate in candidates if is_valid_reference(candidate)}


class _Reader:
    def __init__(self, root):
        name = etree.QName(root)
        match = _NAMESPACE.match(name.namespace or "")
        if name.localname != "Document" or match is None:
            raise Camt054Error("camt_unknown_document", "The file is not a camt.054 bank notification.")
        message, version = match.groups()
        if message != "camt.054":
            raise Camt054Error(
                "camt_wrong_message", "The file is not a camt.054 bank notification.", found=message,
            )
        if version not in SUPPORTED_VERSIONS:
            raise Camt054Error(
                "camt_unsupported_version", "This version of camt.054 is not supported.",
                found=f"camt.054.001.{version}",
            )
        self._ns = {"c": name.namespace}
        self._root = root
        self._seen: Counter = Counter()
        self._references: dict[str, set[str]] = {}
        self._amounts = {}
        self._entry_number = 0
        self.result = BankNotification()

    # ── XML access ─────────────────────────────────────────────────────────

    def _find_all(self, node, path: str):
        return node.findall("/".join(f"c:{step}" for step in path.split("/")), self._ns)

    def _text(self, node, *paths: str) -> str:
        """The text of the first path that has any."""
        for path in paths:
            for found in self._find_all(node, path):
                text = " ".join((found.text or "").split())
                if text:
                    return text
        return ""

    def _invalid(self, field_name: str):
        return Camt054Error(
            "camt_invalid_content", "The bank file contains an entry that cannot be read.",
            field=field_name, entry=self._entry_number,
        )

    def _amount(self, node, path: str) -> tuple[Decimal, str] | None:
        found = self._find_all(node, path)
        if not found:
            return None
        raw = (found[0].text or "").strip()
        if not re.fullmatch(r"\+?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw):
            raise self._invalid("Amt")
        amount = Decimal(raw)
        currency = (found[0].get("Ccy") or "").strip().upper()
        if (
            amount > _MAX_AMOUNT
            or amount != amount.quantize(Decimal("0.01")) or not re.fullmatch(r"[A-Z]{3}", currency)
        ):
            raise self._invalid("Amt")
        return amount.quantize(Decimal("0.01")), currency

    def _date(self, node, path: str) -> date | None:
        """A ``Dt`` or ``DtTm`` choice. A timestamp with an offset is read in Swiss time."""
        day, moment = self._text(node, f"{path}/Dt"), self._text(node, f"{path}/DtTm")
        try:
            if day:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
                    raise self._invalid(path)
                return date.fromisoformat(day)
            if moment:
                parsed = datetime.fromisoformat(moment)
                return timezone.localdate(parsed) if timezone.is_aware(parsed) else parsed.date()
        except (ValueError, OverflowError) as exc:
            raise self._invalid(path) from exc
        return None

    # ── Message ────────────────────────────────────────────────────────────

    def read(self) -> BankNotification:
        messages = self._find_all(self._root, "BkToCstmrDbtCdtNtfctn")
        if len(messages) != 1:
            raise Camt054Error("camt_unknown_document", "The file is not a camt.054 bank notification.")
        message = messages[0]
        # The Swiss standard states here whether the file is productive: "SPS/2.1/PROD".
        if re.fullmatch(r"SPS/[^/]*/TEST", self._text(message, "GrpHdr/AddtlInf"), re.IGNORECASE):
            raise Camt054Error("camt_test_file", "The bank marked this file as a test file.")
        for notification in self._find_all(message, "Ntfctn"):
            account = re.sub(r"\s", "", self._text(notification, "Acct/Id/IBAN", "Acct/Id/Othr/Id")).upper()[:34]
            self._is_copy = self._text(notification, "CpyDplctInd") in {"COPY", "DUPL", "CODU"}
            for entry in self._find_all(notification, "Ntry"):
                self._entry_number += 1
                self._read_entry(account, entry)
        # Resolve short and detailed copies before deciding which ZEV may see them.
        for i, movement in enumerate(self.result.movements):
            references = frozenset(self._references.get(movement.dedupe_key, ()))
            if references != movement.references:
                self.result.movements[i] = replace(
                    movement, references=references, reference=next(iter(references)) if len(references) == 1 else "",
                )
        return self.result

    def _read_entry(self, account: str, entry) -> None:
        status = self._text(entry, "Sts/Cd", "Sts/Prtry", "Sts")
        if not status:
            raise self._invalid("Sts")
        if status.upper() != "BOOK":
            self.result.skipped += 1
            return
        if not account:
            raise self._invalid("Acct/Id")
        entry_amount = self._amount(entry, "Amt")
        if entry_amount is None:
            raise self._invalid("Amt")
        booked_on = self._date(entry, "BookgDt") or self._date(entry, "ValDt")
        if booked_on is None:
            raise self._invalid("BookgDt")

        nodes = self._find_all(entry, "NtryDtls/TxDtls")
        direction = self._text(entry, "CdtDbtInd")
        details = [
            _Detail(
                node=node, amount=self._detail_amount(node, fallback=entry_amount if len(nodes) == 1 else None),
                direction=self._text(node, "CdtDbtInd") or direction, number=self._bank_number(node, "Refs/AcctSvcrRef"),
            )
            for node in nodes
        ]
        if not self._is_complete(entry, details, entry_amount):
            details = []
        context = _Entry(
            node=entry, account=account, amount=entry_amount, booked_on=booked_on,
            value_date=self._date(entry, "ValDt"), key=self._entry_key(account, entry, entry_amount, booked_on),
            slip_iban=self._slip_iban(entry), count=len(details),
            numbers=Counter(detail.number for detail in details),
        )
        for detail in details or [None]:
            self._read_movement(context, detail)

    def _is_complete(self, entry, details, entry_amount) -> bool:
        for block in self._find_all(entry, "NtryDtls"):
            count = self._text(block, "Btch/NbOfTxs")
            if count and not re.fullmatch(r"[0-9]+", count):
                raise self._invalid("NbOfTxs")
            if count and (count.lstrip("0") or "0") != str(len(self._find_all(block, "TxDtls"))):
                return False
        if not details:
            return True
        total, currency = entry_amount
        direction = self._text(entry, "CdtDbtInd")
        sign = -1 if direction == "DBIT" else 1
        if len(details) == 1 and details[0].direction != direction:
            return False
        if any(detail.amount[1] != currency for detail in details):
            # A single transaction has an unambiguous account amount. For a
            # batch there is no reliable way to apportion the conversion.
            return len(details) == 1
        listed = sum(-d.amount[0] if d.direction == "DBIT" else d.amount[0] for d in details)
        if listed == sign * total:
            return True  # charges can also be collected later
        charges = self._amount(entry, "Chrgs/TtlChrgsAndTaxAmt")
        return charges is not None and charges[1] == currency and listed - charges[0] == sign * total

    def _read_movement(self, entry: _Entry, detail: _Detail | None) -> None:
        node = entry.node if detail is None else detail.node
        direction = detail.direction if detail else self._text(entry.node, "CdtDbtInd")
        is_reversal = self._classify(entry.node, node, direction)
        if is_reversal is None:
            return
        # For a single payment the detail may be in the payer's currency.
        amount, currency = entry.amount if entry.count <= 1 else detail.amount
        if amount == _ZERO:
            return

        references = frozenset()
        debtor_name = ""
        if detail is None:
            remittance = self._text(entry.node, "AddtlNtryInf")
        else:
            lines = []
            for path in ("RmtInf/Ustrd", "RmtInf/Strd/AddtlRmtInf"):
                for line in self._find_all(node, path):
                    text = " ".join((line.text or "").split())
                    # PostFinance puts processing codes in structured additional information.
                    if path.endswith("AddtlRmtInf") and re.fullmatch(r"\?(?:REJECT\?[015]|ERROR\?[0-9]{3})", text):
                        continue
                    if text:
                        lines.append(text)
            remittance = " ".join(lines)
            references = self._reference_candidates(node, remittance)
            debtor_name = self._text(node, "RltdPties/Dbtr/Pty/Nm", "RltdPties/Dbtr/Nm")

        reference = next(iter(references)) if len(references) == 1 else ""
        dedupe_key, numbered = self._dedupe_key(
            entry, detail, amount=amount, currency=currency, is_reversal=is_reversal,
            reference=reference, debtor_name=debtor_name,
        )
        if numbered and self._amounts.setdefault(dedupe_key, (amount, currency)) != (amount, currency):
            raise self._invalid("AcctSvcrRef")
        if references:
            previous = self._references.setdefault(dedupe_key, set())
            if previous and previous.isdisjoint(references):
                raise self._invalid("AcctSvcrRef")
            previous.update(references)
        self.result.movements.append(BankMovement(
            account=entry.account, slip_iban=entry.slip_iban, dedupe_key=dedupe_key, entry_key=entry.key,
            amount=amount, currency=currency, is_reversal=is_reversal,
            booked_on=entry.booked_on, value_date=entry.value_date, reference=reference, references=references,
            debtor_name=debtor_name[:140], remittance=remittance[:500],
            is_entry_total=detail is None, has_transaction_id=numbered, single_detail=entry.count == 1,
            is_copy=self._is_copy,
        ))

    def _classify(self, entry, node, direction) -> bool | None:
        """``False`` for a credit, ``True`` for the reversal of a credit, ``None`` for a
        movement that is no incoming money (counted under ``skipped``)."""
        reversal_flag = self._text(entry, "RvslInd").lower() in ("true", "1")
        if direction == "CRDT":
            if reversal_flag:  # the bank gives back an earlier debit
                self.result.skipped += 1
                return None
            return False
        if direction != "DBIT":
            raise self._invalid("CdtDbtInd")
        source = node if self._find_all(node, "BkTxCd/Domn/Fmly/SubFmlyCd") else entry
        family = self._text(source, "BkTxCd/Domn/Fmly/Cd")
        code = self._text(source, "BkTxCd/Domn/Fmly/SubFmlyCd")
        domain = self._text(source, "BkTxCd/Domn/Cd")
        if reversal_flag or (domain == "PMNT" and family == "RCDT" and code in _RETURN_CODES):
            return True
        self.result.skipped += 1
        return None

    def _detail_amount(self, detail, *, fallback=None) -> tuple[Decimal, str]:
        amount = self._amount(detail, "Amt") or self._amount(detail, "AmtDtls/TxAmt/Amt") or fallback
        if amount is None:
            raise self._invalid("Amt")
        return amount

    def _slip_iban(self, entry) -> str:
        """The Swiss standard puts the QR-IBAN of a batch into ``NtryRef``."""
        value = re.sub(r"\s", "", self._text(entry, "NtryRef")).upper()
        match = re.fullmatch(r"((?:CH|LI)[0-9]{2}[0-9A-Z]{17})(?:/[0-9A-Z]{6})?", value)
        return match[1] if match else ""

    def _reference_candidates(self, detail, remittance: str) -> frozenset[str]:
        """Prefer structured references and keep ambiguous candidates separate from payer text."""
        structured = {
            normalize_reference(node.text or "")
            for node in self._find_all(detail, "RmtInf/Strd/CdtrRefInf/Ref")
        } - {""}
        candidates = structured or references_in_text(remittance)
        return frozenset(value[:35] for value in candidates)

    def _bank_number(self, node, path):
        value = self._text(node, path)
        return "" if value.upper() in {"NOTPROVIDED", "NONREF"} else value

    def _entry_key(self, account, entry, entry_amount, booked_on) -> str:
        """The entry as the bank numbers it, whatever details a message carries for it."""
        number = self._bank_number(entry, "AcctSvcrRef")
        if not number:
            return ""
        amount, currency = entry_amount
        return _digest([
            "entry", account, number, f"{amount:.2f}", currency, self._text(entry, "CdtDbtInd"), booked_on.isoformat(),
        ])

    def _dedupe_key(
        self, entry: _Entry, detail, *, amount: Decimal, currency: str, is_reversal: bool,
        reference: str, debtor_name: str,
    ) -> tuple[str, bool]:
        """Prefer the bank number. A short advice can omit the reference.
        Without a unique number, count equal movements within the file.
        """
        direction = "reversal" if is_reversal else "credit"
        value = [entry.account, f"{amount:.2f}", currency, direction]
        day = entry.booked_on.isoformat()
        slip = self._text(entry.node, "NtryRef")
        if detail is None:
            if entry.key:
                return entry.key, False
            parts = ["entry", entry.account, slip, self._text(entry.node, "AddtlNtryInf"), *value[1:], day]
        else:
            entry_number = self._bank_number(entry.node, "AcctSvcrRef")
            number = detail.number
            if number and entry.numbers[number] == 1:
                return _digest(["transaction", number, entry.account, direction]), True
            if entry.count == 1 and entry.key:
                # A short advice can omit both payer and reference. A subsequent
                # transaction number can still supersede this entry-level key.
                return entry.key, False
            end_to_end = self._text(detail.node, "Refs/EndToEndId")
            parts = [
                "content", entry_number, slip, day, debtor_name, *value, reference,
                "" if end_to_end.upper() == _NO_END_TO_END_ID else end_to_end,
            ]
        seen = self._seen[tuple(parts)]
        self._seen[tuple(parts)] += 1
        return _digest([*parts, str(seen)]), False


def _digest(parts: list[str]) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()
