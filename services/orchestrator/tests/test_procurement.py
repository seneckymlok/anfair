"""Winner extraction from TED contract award notices.

The one thing this parser must never get wrong is which party won. A notice
lists the buyer, the winner and the publishing authority in a single
organisation list, so reading it by position or by "first company with an IČO"
would eventually congratulate a hospital on winning its own tender. The
fixture below is trimmed from a real notice (370961-2026) and keeps that exact
shape: three organisations, CDATA-wrapped names, and the winner reachable only
through efac:Tenderer.
"""

import pytest

from app import procurement  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402
from app.procurement import parse_award

NOTICE = """<?xml version="1.0" encoding="UTF-8"?>
<ContractAwardNotice>
  <cac:ProcurementProject>
    <cbc:Name languageID="SLK"><![CDATA[Výstavba bytových domov TERCHOVSKÁ_2]]></cbc:Name>
  </cac:ProcurementProject>
  <cac:ContractingParty>
    <cac:Party>
      <cac:PartyIdentification><cbc:ID>ORG-0002</cbc:ID></cac:PartyIdentification>
    </cac:Party>
  </cac:ContractingParty>
  <efac:NoticeResult>
    <cbc:PayableAmount currencyID="EUR">11397896.76</cbc:PayableAmount>
    <efac:TenderingParty>
      <cbc:ID>TPA-0001</cbc:ID>
      <efac:Tenderer><cbc:ID>ORG-0003</cbc:ID></efac:Tenderer>
    </efac:TenderingParty>
  </efac:NoticeResult>
  <efac:Organizations>
    <efac:Organization>
      <efac:Company>
        <cac:PartyIdentification><cbc:ID schemeName="organization">ORG-0001</cbc:ID></cac:PartyIdentification>
        <cac:PartyName><cbc:Name languageID="SLK"><![CDATA[Úrad pre verejné obstarávanie]]></cbc:Name></cac:PartyName>
        <cac:PartyLegalEntity><cbc:CompanyID>31797903</cbc:CompanyID></cac:PartyLegalEntity>
      </efac:Company>
    </efac:Organization>
    <efac:Organization>
      <efac:Company>
        <cac:PartyIdentification><cbc:ID schemeName="organization">ORG-0002</cbc:ID></cac:PartyIdentification>
        <cac:PartyName><cbc:Name languageID="SLK"><![CDATA[Hlavné mesto Slovenskej republiky Bratislava]]></cbc:Name></cac:PartyName>
        <cac:PartyLegalEntity><cbc:CompanyID>00603481</cbc:CompanyID></cac:PartyLegalEntity>
      </efac:Company>
    </efac:Organization>
    <efac:Organization>
      <efac:Company>
        <cac:PartyIdentification><cbc:ID schemeName="organization">ORG-0003</cbc:ID></cac:PartyIdentification>
        <cac:PartyName><cbc:Name languageID="SLK"><![CDATA[ROKO gips, s.r.o.]]></cbc:Name></cac:PartyName>
        <cac:PartyLegalEntity><cbc:CompanyID>36302031</cbc:CompanyID></cac:PartyLegalEntity>
      </efac:Company>
    </efac:Organization>
  </efac:Organizations>
</ContractAwardNotice>"""


def test_the_winner_is_the_tenderer_not_the_buyer():
    rows = parse_award(NOTICE, "370961-2026")
    assert len(rows) == 1
    row = rows[0]
    assert row["winner_ico"] == "36302031"
    assert row["winner_name"] == "ROKO gips, s.r.o."
    # The city bought; it did not win.
    assert row["buyer_name"] == "Hlavné mesto Slovenskej republiky Bratislava"
    assert row["amount"] == 11397896.76
    assert row["currency"] == "EUR"


def test_the_title_is_the_contract_not_the_publishing_authority():
    """Every notice opens with ÚVO's own name; a naive first-name match would
    title every contract after the regulator."""
    assert parse_award(NOTICE, "x")[0]["title"] == (
        "Výstavba bytových domov TERCHOVSKÁ_2"
    )


def test_a_procedure_with_no_winner_yields_nothing():
    """Cancelled and unsuccessful procedures are a normal outcome, not a parse
    failure: they must produce no signal rather than a wrong one."""
    cancelled = NOTICE.replace(
        "<efac:Tenderer><cbc:ID>ORG-0003</cbc:ID></efac:Tenderer>", ""
    )
    assert parse_award(cancelled, "x") == []


def test_a_buyer_that_also_appears_as_tenderer_is_not_a_winner():
    """Belt and braces for joint procurement, where the same organisation can
    appear on both sides of the document."""
    self_award = NOTICE.replace(
        "<efac:Tenderer><cbc:ID>ORG-0003</cbc:ID></efac:Tenderer>",
        "<efac:Tenderer><cbc:ID>ORG-0002</cbc:ID></efac:Tenderer>",
    )
    assert parse_award(self_award, "x") == []


def test_a_winner_without_a_usable_registration_number_is_skipped():
    """A foreign winner carrying a VAT number cannot be joined to a company,
    and an award we cannot attribute is not a signal."""
    foreign = NOTICE.replace(
        "<cbc:CompanyID>36302031</cbc:CompanyID>",
        "<cbc:CompanyID>ATU12345678</cbc:CompanyID>",
    )
    assert parse_award(foreign, "x") == []


@pytest.mark.asyncio
async def test_a_notice_already_stored_is_not_fetched_again(monkeypatch):
    """The reason the window could be widened.

    Every run used to pull the XML for the whole window regardless of what was
    already in the pool: a 20-day catch-up read 213 notices to learn that 192
    of them were known. That cost is what kept TED_WINDOW_DAYS at seven, and
    seven was too narrow -- notices reach the API days after their publication
    date, so production silently held no awards between 2026-08-11 and
    2026-08-21 while TED had 101 for those dates.

    Skipping is safe because a TED notice is immutable: corrections are
    published under a new number rather than by editing the old one."""
    pool = await get_pool()
    stored_number = await pool.fetchval(
        "select notice_number from procurement_awards limit 1")
    if not stored_number:
        pytest.skip("no awards in the pool to skip")

    fetched: list[str] = []

    async def fake_search(client, since, page):
        if page > 1:
            return {"notices": [], "totalNoticeCount": 2}
        return {
            "notices": [
                {"publication-number": stored_number,
                 "publication-date": "2026-08-01+02:00"},
                {"publication-number": "999999-2026",
                 "publication-date": "2026-08-02+02:00"},
            ],
            "totalNoticeCount": 2,
        }

    async def fake_fetch(client, gate, number):
        fetched.append(number)
        return None

    monkeypatch.setattr(procurement, "_search", fake_search)
    monkeypatch.setattr(procurement, "_fetch_notice", fake_fetch)
    await procurement.ingest(days_back=30)

    assert stored_number not in fetched, "a known notice must not be re-fetched"
    assert "999999-2026" in fetched, "an unseen notice must still be fetched"
    await close_pool()
