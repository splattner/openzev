"""Synthetic camt.054 bank files, laid out like the examples in the Swiss Payment Standards.

The banks deliver two versions: 04 (2013) and 08 (2019). Version 08 wraps the entry status in
``<Cd>`` and the parties in ``<Pty>``; everything else used here is the same.
"""

from xml.sax.saxutils import escape

QR_IBAN = "CH4431999123000889012"
IBAN = "CH9300762011623852957"


def _tag(name, content):
    return f"<{name}>{content}</{name}>" if content else ""


def _party(name, version):
    if not name:
        return ""
    inner = _tag("Nm", escape(name))
    return _tag("RltdPties", _tag("Dbtr", _tag("Pty", inner) if version == "08" else inner))


def detail(
    amount="100.00", *, reference="", text="", debtor="", number="", end_to_end="NOTPROVIDED", currency="CHF",
    direction="CRDT", code="", version="08",
):
    """One ``TxDtls``: a single payment with its reference, payer and the bank's own number."""
    remittance = _tag("Strd", _tag("CdtrRefInf", _tag("Ref", reference))) + _tag("Ustrd", escape(text))
    return (
        "<TxDtls>"
        f"<Refs>{_tag('AcctSvcrRef', number)}{_tag('EndToEndId', end_to_end)}</Refs>"
        f'<Amt Ccy="{currency}">{amount}</Amt><CdtDbtInd>{direction}</CdtDbtInd>'
        f"{_bank_code(code)}{_party(debtor, version)}{_tag('RmtInf', remittance)}"
        "</TxDtls>"
    )


def _bank_code(sub_family):
    return _tag("BkTxCd", f"<Domn><Cd>PMNT</Cd><Fmly><Cd>RCDT</Cd><SubFmlyCd>{sub_family}</SubFmlyCd></Fmly></Domn>") \
        if sub_family else ""


def entry(
    amount, *details, booked="2026-03-10", value="", number="", direction="CRDT", reversal=False, status="BOOK",
    currency="CHF", code="", batch=0, info="", slip_iban="", version="08",
):
    """One ``Ntry``: what the bank booked on the account, with the payments it consists of."""
    batch_xml = f"<Btch><NbOfTxs>{batch}</NbOfTxs></Btch>" if batch else ""
    details_xml = f"<NtryDtls>{batch_xml}{''.join(details)}</NtryDtls>" if details or batch else ""
    return (
        f"<Ntry>{_tag('NtryRef', slip_iban)}"
        f'<Amt Ccy="{currency}">{amount}</Amt><CdtDbtInd>{direction}</CdtDbtInd>'
        f"{'<RvslInd>true</RvslInd>' if reversal else ''}"
        f"<Sts>{f'<Cd>{status}</Cd>' if version == '08' else status}</Sts>"
        f"<BookgDt><Dt>{booked}</Dt></BookgDt><ValDt><Dt>{value or booked}</Dt></ValDt>"
        f"{_tag('AcctSvcrRef', number)}{_bank_code(code)}{details_xml}{_tag('AddtlNtryInf', escape(info))}</Ntry>"
    )


def notification(*entries, account=IBAN, version="08", message_id="MSG-1", environment="PROD"):
    """A whole camt.054 file as bytes."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.054.001.{version}"><BkToCstmrDbtCdtNtfctn>'
        f"<GrpHdr><MsgId>{message_id}</MsgId><CreDtTm>2026-03-10T18:00:00+01:00</CreDtTm>"
        f"<AddtlInf>SPS/{'1.7' if version == '04' else '2.1'}/{environment}</AddtlInf></GrpHdr>"
        f"<Ntfctn><Id>{message_id}-1</Id><Acct><Id><IBAN>{account}</IBAN></Id></Acct>{''.join(entries)}</Ntfctn>"
        "</BkToCstmrDbtCdtNtfctn></Document>"
    ).encode()


def payment(amount, *, booked="2026-03-10", account=IBAN, version="08", **fields):
    """A file with a single credit."""
    return notification(
        entry(amount, detail(amount, version=version, **fields), booked=booked, version=version),
        account=account, version=version,
    )
