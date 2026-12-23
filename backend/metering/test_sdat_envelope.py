import gzip
from datetime import UTC, datetime
from pathlib import Path

import pytest
from lxml import etree

from metering.importers.sdat_schema import E66_SCHEMAS
from metering.reception import envelope
from metering.reception.envelope import Block, Header, InvalidEnvelope, read_envelope

FIXTURES = Path(__file__).parent / "test_fixtures" / "sdatch"
NS = "{http://www.strom.ch}"
POINT = "CH123456" + "0" * 25
AREA = "12Y-AREA-A-00009"


def _message(root="ValidatedMeteredData_16", *, production=False):
    """Synthetic C40 routing example. The settlement consumer checks the values."""
    series = root.split("_")[0]
    aggregate = series == "AggregatedMeteredData"
    period = (
        "<StartDateTime>2026-12-01T23:00:00Z</StartDateTime>"
        "<EndDateTime>2026-12-02T23:00:00Z</EndDateTime>"
    )
    point = "ProductionMeteringPoint" if production else "ConsumptionMeteringPoint"
    identity = (
        f"<MeteringGridArea><EICID>{AREA}</EICID></MeteringGridArea>"
        if aggregate else
        f"<{point}><VSENationalID>{POINT}</VSENationalID></{point}>"
    )
    flow = "E18" if production else "E17"
    criteria = (
        f"<AggregationCriteria><FlowCharacteristic>{flow}</FlowCharacteristic></AggregationCriteria>"
        if aggregate else ""
    )
    return f"""<{root} xmlns="http://www.strom.ch">
    <{series}_HeaderInformation>
      <Sender><ID><EICID>12X-PARTY-A-000K</EICID></ID><Role>{"DEA" if aggregate else "MDR"}</Role></Sender>
      <Receiver><ID><EICID>12X-PARTY-B-000E</EICID></ID><Role>CEM</Role></Receiver>
      <InstanceDocument>
        <DocumentID>private-delivery</DocumentID>
        <DocumentType><ebIXCode>{"E31" if aggregate else "E66"}</ebIXCode></DocumentType>
        <Creation>2026-12-03T00:00:00Z</Creation><Status>5</Status>
      </InstanceDocument>
      <BusinessScopeProcess>
        <BusinessReasonType><VSENationalCode>C40</VSENationalCode></BusinessReasonType>
        <ReportPeriod>{period}</ReportPeriod>
      </BusinessScopeProcess>
    </{series}_HeaderInformation>
    <MeteringData>
      <DocumentID>block-a</DocumentID>
      <Interval>{period}</Interval>{identity}
      <Product><ID><VSENationalCode schemeAgencyID="260">2404050010123</VSENationalCode></ID>
      <MeasureUnit>KWH</MeasureUnit></Product>{criteria}
      <Community>
        <CommunityID>123456-LEG456</CommunityID>
        <CommunityType><VSENationalCode>CT02</VSENationalCode></CommunityType>
      </Community>
      <Observation><Position><Sequence>1</Sequence></Position><Volume>3</Volume></Observation>
    </MeteringData><!-- private tail -->
    </{root}>""".encode()


@pytest.mark.parametrize("code_list", [None, "VSE", "ebIX"])
@pytest.mark.parametrize("fixture, process", [
    ("e66_1_4_4_customer.xml", "E88"),
    ("e66_c38_info.xml", "C38"),
])
def test_ordinary_examples(fixture, process, code_list):
    raw = (FIXTURES / fixture).read_bytes()
    raw = raw.replace(b"xmlns:rsm=", b'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:rsm=', 1)
    if code_list:
        raw = raw.replace(b"<rsm:BusinessReasonType ", f'<rsm:BusinessReasonType codeListID="{code_list}" '.encode())
    # BusinessReasonCodeType fixes the optional attribute even for an ebIXCode child.
    schema, root = E66_SCHEMAS["ValidatedMeteredData_16"], etree.fromstring(raw)
    if code_list == "ebIX":
        with pytest.raises(etree.DocumentInvalid):
            schema.assert_valid(root)
        with pytest.raises(InvalidEnvelope):
            list(read_envelope([raw]))
        return
    schema.assert_valid(root)
    header, *blocks = read_envelope([raw])
    assert header.process == process and header.profile == "1p6"
    assert header.receiver_role == "DEC"
    assert header.status == "9"
    assert len(blocks) == raw.count(b"<rsm:MeteringData>") > 0
    assert all(not b.community_id and not b.community_type for b in blocks)
    assert blocks[0].source == "CH9999901234500000000000000000001"


def test_two_character_receiver_and_remote_schema_hint():
    raw = (FIXTURES / "e66_basic.xml").read_bytes()
    raw = raw.replace(b">DEC<", b">PQ<").replace(b"ValidatedMeteredData_16", b"ValidatedMeteredData")
    raw = raw.replace(b"ValidatedMeteredData_1p6.xsd", b"https://example.invalid/wrong.xsd")
    header, *blocks = read_envelope([raw])
    assert header.receiver_role == "PQ" and header.root == "ValidatedMeteredData"
    assert [block.direction for block in blocks] == ["consumption", "production"]


@pytest.mark.parametrize("root", [
    "ValidatedMeteredData_16", "ValidatedMeteredData",
    "AggregatedMeteredData_13", "AggregatedMeteredData",
])
@pytest.mark.parametrize("production", [True, False])
def test_leg_both_editions_and_flows(root, production):
    raw = _message(root, production=production)
    packed = gzip.compress(raw)
    header, block = read_envelope(packed[i:i + 1] for i in range(len(packed)))
    aggregate = root.startswith("Aggregated")
    assert isinstance(header, Header) and isinstance(block, Block)
    assert header.root == root
    assert header.document_type == ("E31" if aggregate else "E66")
    assert header.process == "C40" and header.status == "5"
    assert header.created_at == datetime(2026, 12, 3, tzinfo=UTC)
    assert header.start == block.start < block.end == header.end
    assert block.direction == ("production" if production else "consumption")
    assert block.source == (AREA if aggregate else POINT)
    assert (block.community_id, block.community_type) == ("123456-LEG456", "CT02")
    assert etree.fromstring(block.xml).tag == NS + "MeteringData"
    assert etree.fromstring(header.xml).tag == NS + root.split("_")[0] + "_HeaderInformation"
    assert b"private" not in block.xml and b"block-a" not in header.xml
    assert list(read_envelope([raw])) == [header, block]


@pytest.mark.parametrize("original,replacement", [
    (b"www.strom.ch", b"www.strom.ch.fake"),
    (b"<Volume>", b'<Volume xmlns="urn:other">'),
    (b"<Volume>", b"<Volume><Community/>"),
    (b"<Volume>", b'<Volume foreign="secret">'),
    (b"<Volume>", b"<Volume><Unknown/>"),
    (b"<Role>MDR", b"<Role>DEA"),
    (b"<Role>CEM", b"<Role>DEC"),
    (b"<ID><EICID>", b"<ID><EICID>hidden</EICID><EICID>"),
    (b"12X-", b"12Y-"),
    (b"<Status>5", b"<Status>1"),
    (b"<Creation>", b"<Creation/><Creation>"),
    (b"00:00:00Z", b"00:00:00"),
    (b"E66", b"E31"),
    (b"C40", b"C38"),
    (b"C40", b"C40</VSENationalCode><ebIXCode>E88</ebIXCode><VSENationalCode>C40"),
    (b"<Community>", b"<Community/><Community>"),
    (b"123456-LEG456", b"123456-LEG456-"),
    (b"CT02", b"CT03"),
    (b"<VSENationalID>", b'<VSENationalID schemeID="wrong">'),
    (b"<ConsumptionMeteringPoint>", b"<ProductionMeteringPoint/><ConsumptionMeteringPoint>"),
    (b"<Interval>", b"<Interval/><Interval>"),
    (b"<Interval><StartDateTime>2026", b"<Interval><StartDateTime>2025"),
    (b"<MeteringData>", b"<MeteringData><MeteringGridArea/>"),
    (b"</MeteringData>", b"</MeteringData>private tail"),
])
def test_invalid_or_ambiguous_identity_is_private(original, replacement):
    raw = _message()
    assert original in raw
    with pytest.raises(InvalidEnvelope) as error:
        list(read_envelope([raw.replace(original, replacement, 1)]))
    assert str(error.value) == error.value.code
    assert "private" not in str(error.value)


@pytest.mark.parametrize("old,new", [
    (b"E17", b"E19"),
    (b"12Y-", b"12X-"),
    (b"<AggregationCriteria>", b"<AggregationCriteria/><AggregationCriteria>"),
    (b"<MeteringGridArea>", b"<ConsumptionMeteringPoint/><MeteringGridArea>"),
])
def test_aggregate_identity(old, new):
    with pytest.raises(InvalidEnvelope):
        list(read_envelope([_message("AggregatedMeteredData").replace(old, new)]))


@pytest.mark.parametrize("prefix", [
    b'<!DOCTYPE x SYSTEM "file:///private">',
    b'<!DOCTYPE x [<!ENTITY secret "private">]>',
    b'<?xml-stylesheet href="private"?>',
    b'<?xml version="1.0" encoding="unknown"?>',
    b"<!--" + b"x" * 150_000,
])
def test_unsafe_xml(prefix):
    with pytest.raises(InvalidEnvelope):
        list(read_envelope([prefix, _message()]))


def test_truncated_corrupted_or_additional_gzip_member():
    packed = gzip.compress(_message())
    for bad in (packed[:-1], packed[:-8] + bytes(8), packed * 2, packed + b"more"):
        with pytest.raises(InvalidEnvelope, match="invalid_gzip"):
            list(read_envelope([bad[:1], bad[1:len(packed)], bad[len(packed):]]))


def test_byte_limits_count_actual_input_and_expansion(monkeypatch):
    raw = _message().replace(b"<!-- private tail -->", b" " * 180_000)
    packed = gzip.compress(raw)
    monkeypatch.setattr(envelope, "XML_LIMIT", len(raw))
    monkeypatch.setattr(envelope, "GZIP_LIMIT", len(packed))
    assert list(read_envelope([packed])) == list(read_envelope([raw]))
    monkeypatch.setattr(envelope, "GZIP_LIMIT", len(packed) - 1)
    with pytest.raises(InvalidEnvelope, match="file_too_large"):
        list(read_envelope([packed]))
    monkeypatch.setattr(envelope, "GZIP_LIMIT", len(packed))
    monkeypatch.setattr(envelope, "XML_LIMIT", len(raw) - 1)
    for data in (raw, packed):
        with pytest.raises(InvalidEnvelope, match="file_too_large"):
            list(read_envelope([data]))


def test_incremental_check_includes_final_block(monkeypatch):
    raw = _message()
    first, tail = raw.split(b"<!--")
    block = first[first.index(b"<MeteringData>"):]
    end = b"<!--" + tail
    second = block.replace(b"block-a", b"block-b")
    assert len(list(read_envelope([first, second, end]))) == 3
    for bad in (block, second.replace(b"CT02", b"CT03"), b"<broken>"):
        parts = read_envelope([first, bad, end])
        assert isinstance(next(parts), Header)
        assert isinstance(next(parts), Block)
        with pytest.raises(InvalidEnvelope):
            list(parts)
    monkeypatch.setattr(envelope, "BLOCK_COUNT", 1)
    with pytest.raises(InvalidEnvelope, match="xml_limit"):
        list(read_envelope([first, second, end]))
    monkeypatch.setattr(envelope, "BLOCK_LIMIT", 64)
    with pytest.raises(InvalidEnvelope, match="xml_limit"):
        list(read_envelope([raw]))


def test_missing_blocks_and_scalar_limit():
    raw = _message()
    with pytest.raises(InvalidEnvelope):
        list(read_envelope([raw.split(b"<MeteringData>")[0], b"</ValidatedMeteredData_16>"]))
    with pytest.raises(InvalidEnvelope, match="xml_limit"):
        list(read_envelope([raw.replace(b"<Volume>3", b"<Volume>" + b"1" * 257)]))


def test_streamed_gzip_at_full_expansion_limit():
    import zlib

    first, end = _message().split(b"<!-- private tail -->")
    encoder = zlib.compressobj(wbits=31)

    def compressed():
        yield encoder.compress(first)
        padding = b" " * 1024**2
        chunks, last = divmod(500_000_000 - len(first) - len(end), len(padding))
        for _ in range(chunks):
            yield encoder.compress(padding)
        yield encoder.compress(padding[:last])
        yield encoder.compress(end)
        yield encoder.flush()

    header, block = read_envelope(compressed())
    assert header.process == "C40" and block.source == POINT
