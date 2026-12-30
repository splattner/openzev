"""Self-authored synthetic C40 deliveries. Not derived from VSE examples or real files."""

from datetime import date

from allocation.validity import period_end_exclusive_dt, period_start_dt

SENDER = "99XSENDER-TEST-1"
RECEIVER = "99XRECEIVER-TST1"
AREA = "99YAREA-TEST-001"
COMMUNITY = "987654-TEST01"
DAY = date(2026, 11, 3)
CODES = {
    "total": '<ebIXCode schemeAgencyID="9">8716867000030</ebIXCode>',
    "local": '<VSENationalCode schemeAgencyID="260">2404050010123</VSENationalCode>',
    "residual": '<VSENationalCode schemeAgencyID="260">2404050010124</VSENationalCode>',
}


def point(number):
    return f"CH{number:031d}"


def _period(first, last):
    start, end = (f"{at:%Y-%m-%dT%H:%M:%SZ}" for at in (period_start_dt(first), period_end_exclusive_dt(last)))
    return f"<StartDateTime>{start}</StartDateTime><EndDateTime>{end}</EndDateTime>"


def slots(first=DAY, last=DAY):
    return int((period_end_exclusive_dt(last) - period_start_dt(first)).total_seconds()) // 900


def c40_block(source, direction, product, volume, *, first=DAY, last=DAY, positions=None, conditions=None,
              community=COMMUNITY, community_type="CT01"):
    """``volume`` is one text for every slot. An E31 block has a grid area as its source."""
    conditions = conditions or {}
    if source[2] == "Y":
        identity = f'<MeteringGridArea><EICID schemeAgencyID="305">{source}</EICID></MeteringGridArea>'
        flow = "E17" if direction == "consumption" else "E18"
        criteria = (f'<AggregationCriteria><FlowCharacteristic listAgencyID="260">{flow}</FlowCharacteristic>'
                    "</AggregationCriteria>")
    else:
        tag = f"{direction.capitalize()}MeteringPoint"
        identity = f'<{tag}><VSENationalID schemeID="VSE" schemeAgencyID="260">{source}</VSENationalID></{tag}>'
        criteria = ""
    observations = "".join(
        f"<Observation><Position><Sequence>{n}</Sequence></Position><Volume>{volume}</Volume>"
        + (f"<Condition>{conditions[n]}</Condition>" if n in conditions else "") + "</Observation>"
        for n in (range(1, slots(first, last) + 1) if positions is None else positions)
    )
    return f"""<Interval>{_period(first, last)}</Interval>
      <Resolution><Resolution>15</Resolution><Unit>MIN</Unit></Resolution>{identity}
      <Product><ID>{CODES[product]}</ID><MeasureUnit>KWH</MeasureUnit></Product>{criteria}
      <Community><CommunityID>{community}</CommunityID><CommunityType codeListAgency="260">
        <VSENationalCode>{community_type}</VSENationalCode></CommunityType></Community>{observations}"""


def c40_member(source, direction, total, local, residual, **options):
    return [c40_block(source, direction, product, volume, **options)
            for product, volume in zip(CODES, (total, local, residual), strict=True)]


def c40_file(blocks, *, root="ValidatedMeteredData_16", first=DAY, last=DAY, document="synthetic-1", status="9",
             created="2026-12-03T08:00:00Z"):
    series = root.split("_")[0]
    kind, role = ("E31", "DEA") if series == "AggregatedMeteredData" else ("E66", "MDR")
    data = "".join(
        f"<MeteringData><DocumentID>{document}-{n}</DocumentID>{block}</MeteringData>" for n, block in enumerate(blocks)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <{root} xmlns="http://www.strom.ch"><{series}_HeaderInformation>
      <HeaderVersion>1.0</HeaderVersion>
      <Sender><ID><EICID schemeAgencyID="305">{SENDER}</EICID></ID><Role>{role}</Role></Sender>
      <Receiver><ID><EICID schemeAgencyID="305">{RECEIVER}</EICID></ID><Role>CEM</Role></Receiver>
      <InstanceDocument>
        <DictionaryAgencyID>260</DictionaryAgencyID><VersionID listAgencyID="260">2007B</VersionID>
        <DocumentID>{document}</DocumentID>
        <DocumentType listAgencyID="260"><ebIXCode>{kind}</ebIXCode></DocumentType>
        <Creation>{created}</Creation><Status>{status}</Status>
      </InstanceDocument>
      <BusinessScopeProcess>
        <BusinessReasonType codeListAgency="260"><VSENationalCode>C40</VSENationalCode></BusinessReasonType>
        <BusinessDomainType listAgencyID="260">E02</BusinessDomainType>
        <BusinessSectorType>23</BusinessSectorType>
        <ReportPeriod>{_period(first, last)}</ReportPeriod>
        <BusinessService><ServiceTransaction isIntelligibleCheckRequired="true"/></BusinessService>
      </BusinessScopeProcess>
    </{series}_HeaderInformation>{data}</{root}>""".encode()
