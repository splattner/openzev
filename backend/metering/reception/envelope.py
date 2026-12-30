"""Bounded, private SDAT routing inspection. Exhaust the iterator before publishing.

Only routing metadata is qualified here. The recipient must validate the original
profile, observations and business rules independently before adoption.
"""

import re
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from xml.parsers import expat

from lxml import etree

from metering.importers.sdat_schema import E66_SCHEMAS

GZIP_LIMIT = 50_000_000
XML_LIMIT = 500_000_000
BLOCK_LIMIT = 8 * 1024**2
BLOCK_COUNT = 10_000
_STEP = 64 * 1024
_NS = "http://www.strom.ch"
_XSI = "http://www.w3.org/2001/XMLSchema-instance"
PARTY_EIC = r"[0-9]{2}X[A-Z0-9-]{13}"
_ROOTS = {
    "ValidatedMeteredData_16": ("E66", "1p6"),
    "ValidatedMeteredData": ("E66", "2p0"),
    "AggregatedMeteredData_13": ("E31", "1p3"),
    "AggregatedMeteredData": ("E31", "2p0"),
}


class InvalidEnvelope(ValueError):
    def __init__(self, code="invalid_envelope"):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, repr=False)
class Header:
    root: str
    sender: str
    receiver: str
    sender_role: str
    receiver_role: str
    document_type: str
    process: str
    document_id: str
    created_at: datetime
    start: datetime
    end: datetime
    status: str
    xml: bytes

    @property
    def profile(self):
        return _ROOTS[self.root][1]


@dataclass(frozen=True, repr=False)
class Block:
    document_id: str
    source: str
    direction: str
    community_id: str
    community_type: str
    start: datetime
    end: datetime
    xml: bytes


def _pieces(chunks):
    for chunk in chunks:
        for offset in range(0, len(chunk), _STEP):
            yield chunk[offset:offset + _STEP]


def _expanded(chunks):
    pieces = _pieces(chunks)
    first = next(pieces, b"")
    if len(first) == 1:
        first += next(pieces, b"")
    if not first.startswith(b"\x1f\x8b"):
        yield first
        yield from pieces
        return

    decoder = zlib.decompressobj(wbits=31)
    compressed = 0
    piece = first
    while piece:
        compressed += len(piece)
        if compressed > GZIP_LIMIT:
            raise InvalidEnvelope("file_too_large")
        try:
            while piece:
                yield decoder.decompress(piece, _STEP)
                if decoder.unused_data:
                    raise InvalidEnvelope("invalid_gzip")
                piece = decoder.unconsumed_tail
        except zlib.error:
            raise InvalidEnvelope("invalid_gzip") from None
        piece = next(pieces, b"")
    if not decoder.eof:
        raise InvalidEnvelope("invalid_gzip")


def _require(condition):
    if not condition:
        raise InvalidEnvelope()


def validate_route(document_type, profile, process, sender_role, receiver_role):
    """Apply the same supported combinations to provisioning and incoming headers."""
    _require((document_type, profile) in _ROOTS.values())
    if process == "C40":
        _require(sender_role == ("MDR" if document_type == "E66" else "DEA") and receiver_role == "CEM")
    else:
        _require(document_type == "E66" and process in {"E88", "C38"})
        _require(sender_role in {"MDR", "ASP", "DEC"} and receiver_role in {"CEM", "DDQ", "DEA", "DEC", "PQ"})


def profile_valid_on(profile, day):
    """Use the Swiss civil exchange date for both proofs and received documents."""
    if day >= date(2027, 4, 13):
        return profile == "2p0"
    return day >= date(2026, 3, 24) and profile in {"1p6", "1p3"}


def _value(node, path, pattern=None):
    value = node.findtext(path, namespaces={"": _NS})
    _require(value and value.strip() == value and (not pattern or re.fullmatch(pattern, value)))
    return value


def _instant(node, path):
    value = _value(
        node, path,
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])",
    )
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, OverflowError):
        raise InvalidEnvelope() from None


def _period(node, path):
    start = _instant(node, path + "/StartDateTime")
    end = _instant(node, path + "/EndDateTime")
    _require(start < end)
    return start, end


def _header(root, node, xml):
    document = _value(node, "InstanceDocument/DocumentType/ebIXCode")
    expected, profile = _ROOTS[root]
    _require(document == expected)
    sender_role = _value(node, "Sender/Role")
    receiver_role = _value(node, "Receiver/Role")
    reason = node.find(f"{{{_NS}}}BusinessScopeProcess/{{{_NS}}}BusinessReasonType")
    _require(reason is not None and len(reason) == 1)
    if reason[0].tag == f"{{{_NS}}}ebIXCode":
        process = _value(reason, "ebIXCode", "E88")
    else:
        process = _value(reason, "VSENationalCode", "C38|C40")
    validate_route(document, profile, process, sender_role, receiver_role)
    start, end = _period(node, "BusinessScopeProcess/ReportPeriod")
    return Header(
        root=root,
        sender=_value(node, "Sender/ID/EICID", PARTY_EIC),
        receiver=_value(node, "Receiver/ID/EICID", PARTY_EIC),
        sender_role=sender_role,
        receiver_role=receiver_role,
        document_type=document,
        process=process,
        document_id=_value(node, "InstanceDocument/DocumentID", r"\S{1,35}"),
        created_at=_instant(node, "InstanceDocument/Creation"),
        start=start,
        end=end,
        status=_value(node, "InstanceDocument/Status", "5|9"),
        xml=xml,
    )


def _block(header, node, xml):
    start, end = _period(node, "Interval")
    _require(header.start <= start < end <= header.end)
    community_id = community_type = ""
    if header.process == "C40":
        community_id = _value(node, "Community/CommunityID", "[0-9]{6}-[0-9A-Z]{6}")
        community_type = _value(node, "Community/CommunityType/VSENationalCode", "CT01|CT02")
    else:
        _require(node.find(f"{{{_NS}}}Community") is None)

    if header.document_type == "E66":
        points = {
            name: direction for name, direction in (
                ("ConsumptionMeteringPoint", "consumption"),
                ("ProductionMeteringPoint", "production"),
            ) if node.find(f"{{{_NS}}}{name}") is not None
        }
        _require(len(points) == 1)
        point, direction = points.popitem()
        source = _value(node, point + "/VSENationalID", r"\S{33}")
    else:
        source = _value(node, "MeteringGridArea/EICID", "[0-9]{2}Y[A-Z0-9-]{13}")
        flow = _value(node, "AggregationCriteria/FlowCharacteristic", "E17|E18")
        direction = "consumption" if flow == "E17" else "production"
    return Block(
        _value(node, "DocumentID", r"\S{1,35}"), source, direction,
        community_id, community_type, start, end, xml,
    )


# Closed grammar for the routing subset. Only observations can repeat in a
# fragment. Keys distinguish the two meanings of ID and Resolution.
_CHILDREN = {
    "header": {"HeaderVersion", "Sender", "Receiver", "InstanceDocument", "BusinessScopeProcess"},
    "Sender": {"ID", "Role"},
    "Receiver": {"ID", "Role"},
    "ID": {"EICID"},
    "InstanceDocument": {"DictionaryAgencyID", "VersionID", "DocumentID", "DocumentType", "Creation", "Status"},
    "DocumentType": {"ebIXCode"},
    "BusinessScopeProcess": {"BusinessReasonType", "BusinessDomainType", "BusinessSectorType", "ReportPeriod", "BusinessService"},
    "BusinessReasonType": {"ebIXCode", "VSENationalCode"},
    "ReportPeriod": {"StartDateTime", "EndDateTime"},
    "BusinessService": {"ServiceTransaction"},
    "MeteringData": {"DocumentID", "ReferenceToRequestingDocumentID", "Interval", "Resolution", "Product", "Community", "Observation"},
    "Interval": {"StartDateTime", "EndDateTime"},
    "Resolution": {"Resolution", "Unit"},
    "ConsumptionMeteringPoint": {"VSENationalID"},
    "ProductionMeteringPoint": {"VSENationalID"},
    "MeteringGridArea": {"EICID"},
    "AggregationCriteria": {"FlowCharacteristic", "SettlementMethodCharacteristic"},
    "Product": {"ID", "MeasureUnit"},
    "product_id": {"ebIXCode", "VSENationalCode"},
    "Community": {"CommunityID", "CommunityType"},
    "CommunityType": {"VSENationalCode"},
    "Observation": {"Position", "Volume", "Condition", "Feature"},
    "Position": {"Sequence"},
}
_SOURCES = {
    "E66": {"ConsumptionMeteringPoint", "ProductionMeteringPoint"},
    "E31": {"MeteringGridArea", "AggregationCriteria"},
}
_ATTRIBUTES = {
    "EICID": {"schemeAgencyID": {"305"}},
    "VSENationalID": {"schemeID": {"VSE"}, "schemeAgencyID": {"260"}},
    "ebIXCode": {"schemeAgencyID": {"9"}},
    "VSENationalCode": {"schemeAgencyID": {"260"}},
    "BusinessReasonType": {"codeListAgency": {"260"}, "codeListID": {"VSE"}},
    "CommunityType": {"codeListAgency": {"260"}, "codeListID": {"VSE"}},
    "ServiceTransaction": {"isIntelligibleCheckRequired": {"true", "1"}},
    **{tag: {"listAgencyID": {"260"}} for tag in (
        "VersionID", "DocumentType", "BusinessDomainType", "FlowCharacteristic", "SettlementMethodCharacteristic",
    )},
}


class _Reader:
    """Build one standalone fragment at a time, discarding lexical XML trivia."""

    def __init__(self):
        self.root = ""
        self.header = None
        self.stack = []
        self.ready = []
        self.ids = set()
        self.elements = self.size = 0
        self.namespaces = 0

    def namespace(self, prefix, uri):
        # Keep Expat's interned prefix table bounded across the whole file.
        self.namespaces += 1
        _require(self.namespaces <= 32 and len(prefix or "") <= 64)
        _require(uri in {_XSI, _NS, "http://www.w3.org/2001/XMLSchema"})

    def start(self, qname, attributes):
        namespace, _, tag = qname.partition("}")
        _require(namespace == _NS)
        if not self.root:
            _require(tag in _ROOTS and attributes.keys() <= {_XSI + "}schemaLocation"})
            self.root = tag
            return

        allowed = _ATTRIBUTES.get(tag, {})
        for name, value in attributes.items():
            _require(value in allowed.get(name, ()))
        key = tag
        if not self.stack:
            expected = self.root.split("_")[0] + "_HeaderInformation"
            if self.header is None:
                _require(tag == expected)
                key = "header"
            else:
                _require(tag == "MeteringData")
                if len(self.ids) >= BLOCK_COUNT:
                    raise InvalidEnvelope("xml_limit")
            node = etree.Element("{" + qname, attributes, nsmap={None: _NS})
            self.elements = self.size = 0
        else:
            parent, element, seen = self.stack[-1]
            if parent == "MeteringData" and tag == "ExchangeMeteringPoint":
                raise InvalidEnvelope("exchange_point")
            _require(tag in _CHILDREN.get(parent, ()) or (
                parent == "MeteringData" and tag in _SOURCES[self.header.document_type]
            ))
            _require(tag == "Observation" or tag not in seen)
            if parent in {"product_id", "BusinessReasonType"}:
                _require(not seen)
            if tag in {"ebIXCode", "VSENationalCode"} and parent != "product_id":
                _require(not attributes or parent == "CommunityType")
            seen.add(tag)
            if parent == "Product" and tag == "ID":
                key = "product_id"
            if parent == tag == "Resolution":
                key = "amount"
            node = etree.SubElement(element, "{" + qname, attributes)

        self.stack.append((key, node, set()))
        self.elements += 1
        self.size += 2 * len(tag) + 5 + sum(len(k) + len(v) + 4 for k, v in attributes.items())
        if self.elements > 200_000 or self.size > BLOCK_LIMIT:
            raise InvalidEnvelope("xml_limit")

    def data(self, text):
        if not self.stack or self.stack[-1][0] in _CHILDREN:
            _require(not text.strip(" \n\r\t"))
            return
        node = self.stack[-1][1]
        value = (node.text or "") + text
        # Account for canonical text escaping before allocating the result.
        self.size += (
            len(text.encode()) + 4 * (text.count("&") + text.count("\r"))
            + 3 * (text.count("<") + text.count(">"))
        )
        if len(value) > 256 or self.size > BLOCK_LIMIT:
            raise InvalidEnvelope("xml_limit")
        node.text = value

    def end(self, qname):
        if not self.stack:  # root
            _require(self.ids)
            return
        _, node, _ = self.stack.pop()
        if self.stack:
            return
        xml = etree.tostring(node, method="c14n")
        if len(xml) > BLOCK_LIMIT:
            raise InvalidEnvelope("xml_limit")
        if self.header is None:
            self.header = _header(self.root, node, xml)
            self.ready.append(self.header)
        else:
            block = _block(self.header, node, xml)
            _require(block.document_id not in self.ids)
            self.ids.add(block.document_id)
            self.ready.append(block)


def _reject(*args):
    raise InvalidEnvelope("invalid_xml")


def _declaration(version, encoding, standalone):
    if version != "1.0" or (encoding and encoding.lower() != "utf-8"):
        _reject()


def read_envelope(chunks: Iterable[bytes]) -> Iterator[Header | Block]:
    reader = _Reader()
    parser = expat.ParserCreate(encoding="UTF-8", namespace_separator="}")
    parser.XmlDeclHandler = _declaration
    parser.StartNamespaceDeclHandler = reader.namespace
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.data
    parser.StartDoctypeDeclHandler = _reject
    parser.ExternalEntityRefHandler = _reject
    parser.ProcessingInstructionHandler = _reject
    total = 0
    for piece in _expanded(chunks):
        total += len(piece)
        if total > XML_LIMIT:
            raise InvalidEnvelope("file_too_large")
        try:
            parser.Parse(piece, False)
        except (expat.ExpatError, LookupError, UnicodeError):
            raise InvalidEnvelope("invalid_xml") from None
        # Expat may buffer unfinished tokens, including comments and attributes.
        if total - parser.CurrentByteIndex > _STEP:
            raise InvalidEnvelope("xml_limit")
        yield from reader.ready
        reader.ready.clear()
    try:
        parser.Parse(b"", True)
    except (expat.ExpatError, LookupError, UnicodeError):
        raise InvalidEnvelope("invalid_xml") from None
    yield from reader.ready


def validate_schema(header, block):
    """Check one header and block against the bundled XSD. There is no E31 bundle.

    Both E66 schemas are one header followed by independent, unbounded MeteringData
    elements, so this needs only one bounded tree at a time.
    """
    schema = E66_SCHEMAS.get(header.root)
    if schema:
        root = etree.Element(f"{{{_NS}}}{header.root}")
        root.append(etree.fromstring(header.xml))
        root.append(etree.fromstring(block.xml))
        try:
            schema.assert_valid(root)
        except etree.DocumentInvalid:
            raise InvalidEnvelope("invalid_schema") from None
