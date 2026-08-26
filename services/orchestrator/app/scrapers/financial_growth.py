"""financial_growth: revenue and year-over-year growth from registeruz.sk (SK only).

Verified API chain (probed live before this was written):

  GET https://www.registeruz.sk/cruz-public/api/uctovne-jednotky?zmenene-od=2000-01-01&ico={ico}
    -> {"id": [154048], ...}
  GET .../uctovna-jednotka?id={unit_id}
    -> {"idUctovnychZavierok": [ids...]}
  GET .../uctovna-zavierka?id={stmt_id}
    -> {"obdobieOd": "2024-04", "obdobieDo": "2025-03", "typ": "Riadna",
        "konsolidovana": bool?, "idUctovnychVykazov": [ids...]}
  GET .../uctovny-vykaz?id={report_id}
    -> {"idSablony": 699, "obsah": {"titulnaStrana": {...periods...},
        "tabulky": [{"nazov": {"sk": "Výkaz ziskov a strát"}, "data": [cells...]}]}}
  GET .../sablona?id={template_id}
    -> row map; the income-statement table's rows carry cisloRiadku + sk text.

Facts learned from live data that this code must respect:
- Big filers (ESET) attach PDFs only: every report has empty tabulky. There is
  nothing structured to read -> fail the job (refund) rather than guess.
- Values are strings of whole EUR; empty string means "no figure".
- The two value columns of the income statement are (current period, previous
  period), so cell = data[(cisloRiadku - 1) * ncols + col].
- Periods are NOT guaranteed to be 12 months. Dedoles's FY2024/25 statement has
  a 3-month previous period (fiscal-year change); naive growth would read +456%
  instead of ~+39%. Both sides are annualized by 12/months before comparing.

params: {"country": "SK", "ico": "..."}  (CZ has no free structured financials;
a CZ job fails cleanly with a refund, and the Lens dispatcher can learn to skip
it for CZ targets.)

result (matches scraper_registry.output_schema for this key):
  {"revenue_previous_year": num, "revenue_current_year": num,
   "revenue_growth_pct": num, ...period metadata as extra keys}
"""

import asyncio

import httpx

CRUZ = "https://www.registeruz.sk/cruz-public/api"

_TIMEOUT = httpx.Timeout(20.0)

# Template definitions are static per id; cache for the process lifetime.
_template_cache: dict[int, dict] = {}


class ScraperError(Exception):
    pass


def _months(period_from: str | None, period_to: str | None) -> int | None:
    """'YYYY-MM' inclusive span in months; None when either end is missing."""
    try:
        fy, fm = map(int, period_from.split("-"))
        ty, tm = map(int, period_to.split("-"))
    except (AttributeError, ValueError):
        return None
    n = (ty - fy) * 12 + (tm - fm) + 1
    return n if n > 0 else None


def _cell(data: list, ncols: int, row_no: int, col: int) -> float | None:
    idx = (row_no - 1) * ncols + col
    if idx >= len(data):
        return None
    raw = str(data[idx]).replace(" ", "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


async def _get_json(client: httpx.AsyncClient, path: str, **params) -> dict:
    resp = await client.get(f"{CRUZ}/{path}", params=params)
    resp.raise_for_status()
    return resp.json()


async def _template(client: httpx.AsyncClient, template_id: int) -> dict:
    if template_id not in _template_cache:
        _template_cache[template_id] = await _get_json(client, "sablona", id=template_id)
    return _template_cache[template_id]


def _income_table(payload: dict) -> dict | None:
    for table in (payload.get("tabulky") or []):
        name = table.get("nazov")
        name_sk = name.get("sk", "") if isinstance(name, dict) else str(name or "")
        if "zisk" in name_sk.lower():  # "Výkaz ziskov a strát"
            return table
    return None


def _profit_row(template: dict) -> int | None:
    """The net-profit row of an income-statement template, matched by its own
    label rather than by number.

    Row numbers move between templates -- 61 in template 699 is not 61
    everywhere -- so hardcoding one would silently read a different line for
    older filings, and a wrong profit told to somebody mid-call is exactly the
    failure this codebase spends its effort avoiding.

    "po zdanení" specifically, not "pred zdanením" and not either of the two
    partial results above it: what a caller means by "zisk" is what the
    company actually kept.
    """
    table = _income_table(template)
    if table is None:
        return None
    for row in table.get("riadky", []):
        row_no = row.get("cisloRiadku")
        text = ((row.get("text") or {}).get("sk") or "").lower()
        if not row_no:
            continue
        if "výsledok hospodárenia" in text and "po zdanení" in text:
            return row_no
    return None


def _revenue_rows(template: dict) -> tuple[int | None, list[int], int]:
    """(net-turnover row, fallback sales rows, total row count) for the
    income-statement table of a template. Fallback rows are the operating sales
    lines only (tovar / vlastné výrobky / služby), never fixed-asset sales."""
    table = _income_table(template)
    if table is None:
        return None, [], 0
    net_turnover = None
    sales_rows: list[int] = []
    max_row = 0
    for row in table.get("riadky", []):
        row_no = row.get("cisloRiadku")
        if not row_no:
            continue
        max_row = max(max_row, row_no)
        text = ((row.get("text") or {}).get("sk") or "").lower()
        if "čistý obrat" in text and net_turnover is None:
            net_turnover = row_no
        if text.startswith("tržby z predaja") and (
            "tovaru" in text or "vlastných výrobkov" in text or "služieb" in text
        ):
            sales_rows.append(row_no)
    return net_turnover, sales_rows, max_row


async def _statement_revenue(client: httpx.AsyncClient, stmt: dict) -> dict | None:
    """Extract (current, previous) revenue + periods from one statement's
    structured income statement, or None when the filing is PDF-only."""
    for report_id in stmt.get("idUctovnychVykazov") or []:
        report = await _get_json(client, "uctovny-vykaz", id=report_id)
        content = report.get("obsah") or {}
        table = _income_table(content)
        if table is None or not table.get("data"):
            continue
        template = await _template(client, report["idSablony"])
        net_row, sales_rows, nrows = _revenue_rows(template)
        if not nrows:
            continue
        profit_row = _profit_row(template)
        data = table["data"]
        ncols = max(1, len(data) // nrows)

        def revenue(col: int) -> float | None:
            if net_row is not None:
                value = _cell(data, ncols, net_row, col)
                if value is not None:
                    return value
            parts = [_cell(data, ncols, r, col) for r in sales_rows]
            parts = [p for p in parts if p is not None]
            return sum(parts) if parts else None

        def profit(col: int) -> float | None:
            if profit_row is None:
                return None
            return _cell(data, ncols, profit_row, col)

        title = content.get("titulnaStrana") or {}
        return {
            "current": revenue(0),
            "previous": revenue(ncols - 1) if ncols > 1 else None,
            # Profit rides along on the same request. It is read best-effort:
            # a filing whose template has no such row still yields revenue,
            # and revenue is what the growth signal is scored on.
            "profit_current": profit(0),
            "profit_previous": profit(ncols - 1) if ncols > 1 else None,
            "period_from": title.get("obdobieOd") or stmt.get("obdobieOd"),
            "period_to": title.get("obdobieDo") or stmt.get("obdobieDo"),
            "prev_from": title.get("predchadzajuceObdobieOd"),
            "prev_to": title.get("predchadzajuceObdobieDo"),
        }
    return None


def _annualized(value: float, months: int | None) -> float:
    return value * 12 / months if months and months != 12 else value


async def financial_growth(params: dict) -> dict:
    country = (params.get("country") or "").upper()
    ico = (params.get("ico") or "").strip()
    if not ico:
        raise ScraperError(f"financial_growth needs an ico, got {params!r}")
    if country != "SK":
        raise ScraperError(
            "financial_growth covers SK only (registeruz.sk); "
            "CZ has no free structured financial statements"
        )

    # Bounded concurrency + connect retries: a filer can have 25+ statements,
    # and registeruz throttles bursty clients (observed live as ConnectTimeout
    # after repeated full-parallel fetches).
    transport = httpx.AsyncHTTPTransport(retries=2)
    limits = httpx.Limits(max_connections=4)
    async with httpx.AsyncClient(
        timeout=_TIMEOUT, transport=transport, limits=limits
    ) as client:
        units = await _get_json(
            client, "uctovne-jednotky", **{"zmenene-od": "2000-01-01", "ico": ico}
        )
        unit_ids = units.get("id") or []
        if not unit_ids:
            raise ScraperError(f"registeruz: no accounting unit for ICO {ico}")

        unit = await _get_json(client, "uctovna-jednotka", id=unit_ids[0])
        stmt_ids = unit.get("idUctovnychZavierok") or []
        if not stmt_ids:
            raise ScraperError(f"registeruz: no financial statements filed for ICO {ico}")

        stmts = await asyncio.gather(
            *(_get_json(client, "uctovna-zavierka", id=sid) for sid in stmt_ids)
        )
        # Ordinary, non-consolidated filings, newest first. Consolidated group
        # statements would double-count subsidiaries.
        stmts = sorted(
            (s for s in stmts if s.get("typ") == "Riadna" and not s.get("konsolidovana")),
            key=lambda s: s.get("obdobieDo") or "",
            reverse=True,
        )
        if not stmts:
            raise ScraperError(f"registeruz: no ordinary statements for ICO {ico}")

        extracted = None
        for stmt in stmts[:3]:  # newest statements first; skip PDF-only filings
            extracted = await _statement_revenue(client, stmt)
            if extracted is not None:
                break
        if extracted is None or extracted["current"] is None:
            raise ScraperError(
                f"registeruz: statements for ICO {ico} have no structured "
                "income statement (PDF-only filing)"
            )

        current, previous = extracted["current"], extracted["previous"]
        cur_months = _months(extracted["period_from"], extracted["period_to"])
        prev_months = _months(extracted["prev_from"], extracted["prev_to"])

        # The previous column can be empty (first structured filing after a
        # PDF era, or a fresh company). Fall back to the next statement's own
        # current-period figure.
        if previous in (None, 0) and len(stmts) > 1:
            older = await _statement_revenue(client, stmts[1])
            if older and older["current"] is not None:
                previous = older["current"]
                prev_months = _months(older["period_from"], older["period_to"])

        if previous in (None, 0):
            raise ScraperError(
                f"registeruz: no previous-period revenue for ICO {ico}; "
                "growth cannot be computed"
            )

        cur_ann = _annualized(current, cur_months)
        prev_ann = _annualized(previous, prev_months)
        growth_pct = round((cur_ann - prev_ann) / prev_ann * 100, 1)

        # Profit is reported as filed, never annualised. Scaling a part-year
        # loss by 12/months invents a number nobody filed, and unlike revenue
        # it is not being compared year to year here -- it is being read out
        # loud to somebody about to ring the company.
        return {
            "revenue_current_year": cur_ann,
            "revenue_previous_year": prev_ann,
            "revenue_growth_pct": growth_pct,
            "profit_current_year": extracted.get("profit_current"),
            "profit_previous_year": extracted.get("profit_previous"),
            # Extra context (output_schema allows additional properties):
            "period": f"{extracted['period_from']}..{extracted['period_to']}",
            "annualized": (cur_months != 12 or prev_months != 12),
            "source": "registeruz.sk",
        }
