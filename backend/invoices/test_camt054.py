"""Reading camt.054 files: versions, bookings, references, identity and hostile input."""

from datetime import date
from decimal import Decimal

import pytest
from stdnum.ch import esr

from testing import camt

from . import camt054
from .camt054 import Camt054Error, normalize_reference, parse_camt054

QRR = "210000000003139471430009017"
SCOR = "RF18539007547034"


def only(content):
    """The single movement of a file."""
    movements = parse_camt054(content).movements
    assert len(movements) == 1
    return movements[0]


def error_of(content):
    with pytest.raises(Camt054Error) as caught:
        parse_camt054(content)
    return caught.value.code, caught.value.params


# ── What is read ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("version", ["04", "08"])
def test_a_single_credit_reads_the_same_in_both_versions(version):
    content = camt.notification(
        camt.entry(
            "250.05",
            camt.detail("250.05", reference=QRR, debtor="Anna Muster", text="Danke", number="TX-1", version=version),
            booked="2026-03-10", value="2026-03-11", version=version,
        ),
        account=camt.QR_IBAN, version=version, message_id="BANK-4711",
    )
    movement = only(content)
    assert movement.account == camt.QR_IBAN
    assert (movement.amount, movement.currency) == (Decimal("250.05"), "CHF")
    assert (movement.booked_on, movement.value_date) == (date(2026, 3, 10), date(2026, 3, 11))
    assert (movement.reference, movement.debtor_name, movement.remittance) == (QRR, "Anna Muster", "Danke")
    assert not movement.is_reversal and not movement.is_entry_total


def test_the_payments_of_a_batch_are_read_one_by_one():
    result = parse_camt054(camt.notification(camt.entry(
        "300.00",
        camt.detail("100.00", reference=QRR, number="TX-1"),
        camt.detail("200.00", reference=SCOR, number="TX-2"),
        batch=2,
    )))
    assert [(m.reference, m.amount) for m in result.movements] == [
        (QRR, Decimal("100.00")), (SCOR, Decimal("200.00")),
    ]


def test_a_batch_without_its_payments_is_one_movement_to_check():
    movement = only(camt.notification(camt.entry("300.00", batch=3, info="Sammelgutschrift")))
    assert movement.is_entry_total
    assert (movement.amount, movement.reference, movement.remittance) == (Decimal("300.00"), "", "Sammelgutschrift")


@pytest.mark.parametrize("total, stated", [
    ("300.00", 3),  # one payment is not listed
    ("350.00", 2),  # all are listed, but they do not add up
])
def test_a_batch_that_lists_only_some_payments_is_one_movement_to_check(total, stated):
    # Booking the listed ones would hide that money is missing.
    movement = only(camt.notification(camt.entry(
        total, camt.detail("100.00", reference=QRR, number="TX-1"), camt.detail("200.00", number="TX-2"), batch=stated,
    )))
    assert movement.is_entry_total
    assert (movement.amount, movement.reference) == (Decimal(total), "")


@pytest.mark.parametrize("amount, direction", [("100.00", "CRDT"), ("300.00", "DBIT")])
def test_a_single_inconsistent_detail_cannot_name_the_recipient_of_the_total(amount, direction):
    detail = camt.detail(amount, reference=QRR, direction=direction)
    movement = only(camt.notification(camt.entry("300.00", detail)))
    assert movement.is_entry_total and not movement.reference
    assert movement.amount == Decimal("300.00")


def test_a_single_payment_can_omit_its_amount_or_explain_a_difference_with_fees():
    detail = camt.detail(reference=QRR)
    missing = detail.replace('<Amt Ccy="CHF">100.00</Amt>', '')
    assert only(camt.notification(camt.entry("100.00", missing))).reference == QRR
    content = camt.notification(camt.entry("99.00", detail)).replace(
        b"<NtryDtls>", b'<Chrgs><TtlChrgsAndTaxAmt Ccy="CHF">1.00</TtlChrgsAndTaxAmt></Chrgs><NtryDtls>',
    )
    assert (only(content).reference, only(content).amount) == (QRR, Decimal("99.00"))


def test_charges_and_foreign_payments_explain_a_difference_to_the_total():
    details = camt.detail("100.00", number="TX-1"), camt.detail("200.00", number="TX-2")
    with_charges = camt.notification(camt.entry("299.00", *details, batch=2)).replace(
        b"<NtryDtls>", b'<Chrgs><TtlChrgsAndTaxAmt Ccy="CHF">1.00</TtlChrgsAndTaxAmt></Chrgs><NtryDtls>',
    )
    assert len(parse_camt054(with_charges).movements) == 2
    foreign = camt.notification(camt.entry(
        "193.40", details[0], camt.detail("100.00", number="TX-2", currency="EUR"), batch=2,
    ))
    assert only(foreign).is_entry_total


@pytest.mark.parametrize("total, currency", [("350.00", "CHF"), ("295.00", "CHF"), ("299.00", "EUR")])
def test_charges_must_explain_the_difference_in_the_account_currency(total, currency):
    content = camt.notification(camt.entry(total, camt.detail("100.00"), camt.detail("200.00"))).replace(
        b"<NtryDtls>",
        f'<Chrgs><TtlChrgsAndTaxAmt Ccy="{currency}">1.00</TtlChrgsAndTaxAmt></Chrgs><NtryDtls>'.encode(),
    )
    assert only(content).is_entry_total


def test_multiple_detail_blocks_are_checked_against_their_own_counts():
    content = camt.notification(camt.entry("300.00", camt.detail("100.00"), batch=1)).replace(
        b"</Ntry>", f"<NtryDtls><Btch><NbOfTxs>1</NbOfTxs></Btch>{camt.detail('200.00')}</NtryDtls></Ntry>".encode(),
    )
    assert len(parse_camt054(content).movements) == 2


def test_a_reversal_batch_inherits_the_entry_direction_when_details_omit_it():
    details = [camt.detail(amount, direction="") for amount in ("30.00", "70.00")]
    content = camt.notification(camt.entry("100.00", *details, direction="DBIT", reversal=True))
    movements = parse_camt054(content).movements
    assert len(movements) == 2
    assert all(movement.is_reversal for movement in movements)


def test_a_batch_that_nets_a_return_adds_up():
    result = parse_camt054(camt.notification(camt.entry(
        "70.00", camt.detail("100.00", number="TX-1"), camt.detail("30.00", number="TX-2", direction="DBIT", code="RRTN"),
        batch=2,
    )))
    assert [(m.amount, m.is_reversal) for m in result.movements] == [
        (Decimal("100.00"), False), (Decimal("30.00"), True),
    ]


def test_the_qr_iban_of_the_slips_is_read():
    detail = camt.detail("10.00")
    assert only(camt.notification(camt.entry("10.00", detail, slip_iban=camt.QR_IBAN))).slip_iban == camt.QR_IBAN
    for suffix in ("/123456", "/123ABC"):
        entry = camt.entry("10.00", detail, slip_iban=camt.QR_IBAN + suffix)
        assert only(camt.notification(entry)).slip_iban == camt.QR_IBAN
    # Other banks put their own numbers there.
    assert only(camt.notification(camt.entry("10.00", detail, slip_iban="4711"))).slip_iban == ""


def test_a_payment_from_abroad_counts_with_the_amount_credited():
    # The single transaction repeats the amount the payer sent, in the payer's currency.
    movement = only(camt.notification(camt.entry("93.40", camt.detail("100.00", currency="EUR", reference=QRR))))
    assert (movement.amount, movement.currency) == (Decimal("93.40"), "CHF")


def test_a_euro_account_keeps_its_currency():
    movement = only(camt.notification(camt.entry("20.00", camt.detail("20.00", currency="EUR"), currency="EUR")))
    assert movement.currency == "EUR"


def test_a_payment_of_nothing_is_ignored():
    assert parse_camt054(camt.payment("0.00")).movements == []


def test_several_accounts_in_one_file():
    first, second = camt.payment("10.00").decode(), camt.payment("20.00", account=camt.QR_IBAN).decode()
    second_block = second[second.index("<Ntfctn>"):second.index("</BkToCstmrDbtCdtNtfctn>")]
    merged = first.replace("</BkToCstmrDbtCdtNtfctn>", f"{second_block}</BkToCstmrDbtCdtNtfctn>")
    assert [m.account for m in parse_camt054(merged.encode()).movements] == [camt.IBAN, camt.QR_IBAN]


def test_a_booking_time_is_read_as_the_swiss_day():
    content = camt.payment("10.00").replace(
        b"<BookgDt><Dt>2026-03-10</Dt></BookgDt>", b"<BookgDt><DtTm>2026-03-10T23:30:00Z</DtTm></BookgDt>",
    )
    assert only(content).booked_on == date(2026, 3, 11)


def test_text_longer_than_its_column_is_cut():
    movement = only(camt.payment("10.00", debtor="N" * 200, text="T" * 600))
    assert (len(movement.debtor_name), len(movement.remittance)) == (140, 500)


# ── What is left out ───────────────────────────────────────────────────────

def test_pending_entries_and_debits_are_counted_and_left_out():
    result = parse_camt054(camt.notification(
        camt.entry("10.00", camt.detail("10.00"), status="PDNG"),
        camt.entry("20.00", camt.detail("20.00", direction="DBIT"), direction="DBIT"),
        # The bank gives back a debit: a credit, but nobody paid an invoice.
        camt.entry("30.00", camt.detail("30.00"), reversal=True),
    ))
    assert result.movements == []
    assert result.skipped == 3


@pytest.mark.parametrize("entry_fields, detail_fields", [
    ({"reversal": True}, {}),
    ({"code": "RRTN"}, {}),
    ({}, {"code": "CAJT"}),
])
def test_a_reversal_is_recognised_by_flag_or_transaction_code(entry_fields, detail_fields):
    movement = only(camt.notification(camt.entry(
        "50.00", camt.detail("50.00", reference=QRR, direction="DBIT", **detail_fields),
        direction="DBIT", **entry_fields,
    )))
    assert movement.is_reversal
    assert (movement.reference, movement.amount) == (QRR, Decimal("50.00"))


def test_a_return_code_for_an_issued_transfer_is_not_an_incoming_payment_reversal():
    content = camt.notification(camt.entry("50.00", direction="DBIT", code="RRTN")).replace(b"RCDT", b"ICDT")
    assert parse_camt054(content).movements == []


# ── References ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("given, stored", [
    ("21 00000 00003 13947 14300 09017", QRR),
    ("rf18 5390 0754 7034", SCOR),
    ("12345", "12345"),  # no valid reference with any number of leading zeros
    ("", ""),
])
def test_normalize_reference(given, stored):
    assert normalize_reference(given) == stored


def test_leading_zeros_a_bank_drops_are_restored():
    body = "00000000000000000000001234"
    reference = body + esr.calc_check_digit(body)
    assert normalize_reference(reference.lstrip("0")) == reference


def test_a_reference_typed_into_the_text_is_found():
    assert only(camt.payment("10.00", text="Rechnung 21 00000 00003 13947 14300 09017 Danke")).reference == QRR


def test_a_wrong_check_digit_in_the_text_is_no_reference():
    assert only(camt.payment("10.00", text=QRR[:-1] + "8")).reference == ""


def test_the_reference_field_wins_over_the_text_and_stays_even_if_mistyped():
    assert only(camt.payment("10.00", reference="12345", text=QRR)).reference == "12345"


def test_two_different_references_are_left_for_a_person():
    movement = only(camt.payment("10.00").replace(
        b"</TxDtls>",
        f"<RmtInf><Strd><CdtrRefInf><Ref>{QRR}</Ref></CdtrRefInf></Strd>"
        f"<Strd><CdtrRefInf><Ref>{SCOR}</Ref></CdtrRefInf></Strd></RmtInf></TxDtls>".encode(),
    ))
    assert movement.reference == ""
    assert movement.references == {QRR, SCOR}
    assert movement.remittance == ""


def test_adjacent_qr_references_are_not_joined_into_a_longer_number():
    body = "0" * 25 + "1"
    second = body + esr.calc_check_digit(body)
    movement = only(camt.payment("10.00", text=f"{QRR} {second}"))
    assert movement.references == {QRR, second}
    assert movement.reference == ""
    grouped = "21 00000 00003 13947 14300 09017"
    assert only(camt.payment("10.00", text=f"{grouped} {second}")).references == {QRR, second}
    assert only(camt.payment("10.00", text=QRR + second)).references == set()


@pytest.mark.parametrize("version", ["04", "08"])
def test_the_debtor_is_the_payer_even_when_an_ultimate_debtor_is_named(version):
    content = camt.payment("10.00", debtor="Payer", version=version)
    ultimate = b"<Pty><Nm>Other</Nm></Pty>" if version == "08" else b"<Nm>Other</Nm>"
    both = content.replace(b"</RltdPties>", b"<UltmtDbtr>" + ultimate + b"</UltmtDbtr></RltdPties>")
    assert only(both).debtor_name == "Payer"
    assert only(content.replace(b"Dbtr", b"UltmtDbtr")).debtor_name == ""


def test_bank_processing_codes_do_not_hide_the_actual_remittance():
    content = camt.payment("10.00", reference=QRR, text="Thanks").replace(
        b"</Strd>", b"<AddtlRmtInf>?REJECT?0</AddtlRmtInf><AddtlRmtInf>?ERROR?000</AddtlRmtInf>"
        b"<AddtlRmtInf>December</AddtlRmtInf></Strd>",
    )
    assert only(content).remittance == "Thanks December"


def test_conflicting_amounts_for_one_transaction_refuse_the_whole_file():
    content = camt.notification(camt.entry("100", camt.detail(number="T")), camt.entry("90", camt.detail("90", number="T")))
    assert error_of(content) == ("camt_invalid_content", {"field": "AcctSvcrRef", "entry": 2})


# ── Identity across files ──────────────────────────────────────────────────

def test_the_banks_transaction_number_identifies_a_payment_in_any_file():
    # First alone, later within the batch of the day, under another message and entry number.
    alone = only(camt.notification(
        camt.entry("10.00", camt.detail("10.00", reference=QRR, number="TX-1"), number="E-1"), message_id="A",
    ))
    in_batch = parse_camt054(camt.notification(
        camt.entry(
            "30.00", camt.detail("10.00", reference=QRR, number="TX-1"), camt.detail("20.00", number="TX-2"),
            number="E-2", batch=2,
        ),
        message_id="B",
    )).movements
    assert alone.dedupe_key == in_batch[0].dedupe_key != in_batch[1].dedupe_key


def test_a_unique_transaction_number_can_equal_the_entry_number():
    first = camt.detail("10.00", number="TX-1")
    batch = camt.entry("30.00", first, camt.detail("20.00", number="TX-2"), number="TX-1")
    standalone = only(camt.notification(camt.entry("10.00", first)))
    assert parse_camt054(camt.notification(batch)).movements[0].dedupe_key == standalone.dedupe_key


def test_the_short_advice_and_the_full_notification_name_the_same_payment():
    # The credit advice of a bank leaves out the reference, the payer and the end-to-end number.
    short = only(camt.payment("10.00", number="TX-1"))
    full = only(camt.payment("10.00", number="TX-1", reference=QRR, debtor="Anna Muster", end_to_end="E2E-1"))
    assert short.dedupe_key == full.dedupe_key


def test_an_entry_keeps_its_identity_with_and_without_its_payments():
    details = [camt.detail("10.00", number="TX-1"), camt.detail("20.00", number="TX-2")]
    total = only(camt.notification(camt.entry("30.00", number="E-1", batch=2)))
    listed = parse_camt054(camt.notification(camt.entry("30.00", *details, number="E-1", batch=2))).movements
    assert {m.entry_key for m in listed} == {total.entry_key} == {total.dedupe_key}
    assert total.dedupe_key not in {m.dedupe_key for m in listed}


def test_entries_without_a_number_have_no_entry_identity_but_stay_apart():
    content = camt.notification(camt.entry("30.00", batch=2), camt.entry("30.00", batch=2))
    first, second = parse_camt054(content).movements
    assert (first.entry_key, second.entry_key) == ("", "")
    assert first.dedupe_key != second.dedupe_key


def test_equal_payments_without_a_number_stay_apart_and_keep_their_identity():
    content = camt.notification(
        camt.entry("10.00", camt.detail("10.00", reference=QRR)),
        camt.entry("10.00", camt.detail("10.00", reference=QRR)),
    )
    first, second = parse_camt054(content).movements
    assert first.dedupe_key != second.dedupe_key
    assert [m.dedupe_key for m in parse_camt054(content).movements] == [first.dedupe_key, second.dedupe_key]


def test_a_batch_number_repeated_for_each_payment_is_no_identity():
    first, second = parse_camt054(camt.notification(camt.entry(
        "20.00", camt.detail("10.00", reference=QRR, number="E-1"), camt.detail("10.00", reference=QRR, number="E-1"),
        number="E-1", batch=2,
    ))).movements
    assert first.dedupe_key != second.dedupe_key


def test_a_number_the_bank_repeats_within_an_entry_is_no_identity():
    first, second = parse_camt054(camt.notification(camt.entry(
        "20.00", camt.detail("10.00", number="TX-1"), camt.detail("10.00", number="TX-1"), number="E-1", batch=2,
    ))).movements
    assert first.dedupe_key != second.dedupe_key


def test_reused_transaction_number_with_conflicting_references_refuses_the_file():
    content = camt.notification(*(
        camt.entry("10.00", camt.detail("10.00", number="TX-1", reference=ref), number=ref)
        for ref in (QRR, SCOR)
    ))
    assert error_of(content) == ("camt_invalid_content", {"field": "AcctSvcrRef", "entry": 2})


def test_a_payment_and_its_reversal_are_two_movements():
    paid = only(camt.payment("10.00", reference=QRR, number="TX-1"))
    returned = only(camt.notification(camt.entry(
        "10.00", camt.detail("10.00", reference=QRR, number="TX-1", direction="DBIT"), direction="DBIT", reversal=True,
    )))
    assert paid.dedupe_key != returned.dedupe_key


# ── Refused files ──────────────────────────────────────────────────────────

def test_a_file_that_is_no_camt054_is_refused_with_what_it_is():
    statement = camt.payment("10.00").replace(b"camt.054.001.08", b"camt.053.001.08")
    assert error_of(statement) == ("camt_wrong_message", {"found": "camt.053"})
    assert error_of(b"<html><body/></html>") == ("camt_unknown_document", {})


def test_an_unknown_version_is_refused():
    content = camt.payment("10.00").replace(b"camt.054.001.08", b"camt.054.001.02")
    assert error_of(content) == ("camt_unsupported_version", {"found": "camt.054.001.02"})


def test_a_test_file_of_the_bank_is_refused():
    assert error_of(camt.notification(environment="TEST")) == ("camt_test_file", {})


@pytest.mark.parametrize("content", [b"", b"not xml", camt.payment("10.00")[:-20], b"PK\x03\x04zip"])
def test_broken_xml_is_refused(content):
    assert error_of(content) == ("camt_invalid_xml", {})


@pytest.mark.parametrize("doctype", [
    '<!DOCTYPE Document [<!ENTITY x SYSTEM "file:///etc/passwd">]>',
    '<!DOCTYPE Document SYSTEM "http://attacker.invalid/x.dtd">',
    '<!DOCTYPE Document [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>',
])
def test_a_document_with_a_doctype_is_refused(doctype):
    content = camt.payment("10.00", text="PLACEHOLDER").decode()
    entity = "&x;" if "ENTITY x" in doctype else "&b;" if "ENTITY b" in doctype else "text"
    content = content.replace("<Document", f"{doctype}<Document", 1).replace("PLACEHOLDER", entity)
    assert error_of(content.encode())[0] == "camt_invalid_xml"


@pytest.mark.parametrize("find, replace, field", [
    (b"<Sts><Cd>BOOK</Cd></Sts>", b"", "Sts"),
    (b">10.00</Amt>", b">1e2</Amt>", "Amt"),
    (b">10.00</Amt>", b">1_000</Amt>", "Amt"),
    (b">10.00</Amt>", b">ten</Amt>", "Amt"),
    (b">10.00</Amt>", b">-10.00</Amt>", "Amt"),
    (b">10.00</Amt>", b">10.005</Amt>", "Amt"),
    (b">10.00</Amt>", b">100000000.00</Amt>", "Amt"),
    (b">10.00</Amt>", b">NaN</Amt>", "Amt"),
    (b">10.00</Amt>", b">sNaN</Amt>", "Amt"),
    (b"2026-03-10", b"2026-03-10wrong", "BookgDt"),
    (camt.IBAN.encode(), b"", "Acct/Id"),
    (b'Ccy="CHF"', b'Ccy="F"', "Amt"),
    (b"<BookgDt><Dt>2026-03-10</Dt></BookgDt>", b"<BookgDt><Dt>10.03.2026</Dt></BookgDt>", "BookgDt"),
    # Readable, but outside the calendar once it is converted to Swiss time.
    (b"<BookgDt><Dt>2026-03-10</Dt></BookgDt>", b"<BookgDt><DtTm>9999-12-31T23:59:59Z</DtTm></BookgDt>", "BookgDt"),
    (b"<CdtDbtInd>CRDT</CdtDbtInd>", b"<CdtDbtInd>PLUS</CdtDbtInd>", "CdtDbtInd"),
])
def test_an_entry_that_cannot_be_read_refuses_the_whole_file(find, replace, field):
    # Booking the rest would hide that a payment is missing.
    assert error_of(camt.payment("10.00").replace(find, replace)) == ("camt_invalid_content", {"field": field, "entry": 1})


def test_a_file_over_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(camt054, "MAX_CAMT_FILE_BYTES", 1024 * 1024)
    assert error_of(b" " * (1024 * 1024 + 1)) == ("camt_too_large", {"limit_mb": 1})


def test_a_zero_padded_batch_count_still_itemises_the_payments():
    content = camt.notification(camt.entry("100.00", camt.detail("70.00"), camt.detail("30.00"), batch="02"))
    assert len(parse_camt054(content).movements) == 2


def test_a_foreign_detail_does_not_hide_a_malformed_debit():
    content = camt.notification(camt.entry(
        "100.00", camt.detail("50.00", currency="EUR"), camt.detail("invalid", direction="DBIT"),
    ))
    assert error_of(content)[1]["field"] == "Amt"


def test_only_payment_codes_identify_unflagged_returns():
    content = camt.notification(camt.entry("50.00", direction="DBIT", code="RRTN")).replace(b"PMNT", b"SECU")
    assert parse_camt054(content).skipped == 1


def test_another_message_wrapper_cannot_be_silently_dropped():
    tag = b"</BkToCstmrDbtCdtNtfctn>"
    content = camt.payment("10.00").replace(tag, tag + b"<BkToCstmrDbtCdtNtfctn/>")
    assert error_of(content)[0] == "camt_unknown_document"


def test_a_reference_embedded_in_a_longer_identifier_is_ignored():
    assert only(camt.payment("10.00", text=f"X{QRR}END")).reference == ""
