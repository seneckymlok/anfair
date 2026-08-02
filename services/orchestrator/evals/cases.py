"""Fixture cases for the fact-checker eval.

Every case is a (facts, draft) pair with a known correct verdict. The facts
mirror what Step A actually assembles from real scrapes; the drafts are the
kind of Slovak the drafting model actually produces, including the specific
failures observed in live runs (a currency invented out of nowhere, a
fabricated award, a claim that contradicts a measured value).

`must_catch` cases are drafts that state something the facts do not support:
the fact-checker must return valid=False. `must_pass` cases state only
supported or computable claims: a False there is a false alarm, which costs
the user a needless rewrite and, twice over, a flat template letter.

`hard` marks cases at the edge of the definition (vague implication rather
than a crisp false number). They are scored separately so a headline number
never hides a weakness — and so tightening the prompt for them can be judged
against the false-alarm rate it costs.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EvalCase:
    id: str
    category: str
    facts: dict
    draft: str
    expect_valid: bool
    note: str
    hard: bool = field(default=False)


# The fact shapes below are copied from real extraction_facts rows.
GROWTH = {
    "ico": "00603783",
    "country": "SK",
    "company_name": "NEOXX a. s.",
    "legal_form": "Akciová spoločnosť",
    "active": True,
    "revenue_previous_year": 5236183.0,
    "revenue_current_year": 18430869.0,
    "revenue_growth_pct": 252.0,
    "revenue_currency": "EUR",
    "period": "2025-01..2025-12",
    "website_url": "https://www.neoxx.sk",
    "mobile_lighthouse_score": 45,
    "https_enabled": True,
    "tech_stack": ["WordPress 6.7.5", "server: openresty"],
}

ADS = {
    "ico": "36123456",
    "country": "SK",
    "company_name": "Bepon s.r.o.",
    "active": True,
    "website_url": "https://www.bepon.sk",
    "ad_platforms_detected": ["google_ads", "meta"],
    "google_ads_conversion_id": "AW-11406868611",
    "meta_pixel_id": "1234567890123456",
    "mobile_lighthouse_score": 31,
    "https_enabled": True,
    "footer_copyright_year": 2021,
}

THIN = {
    "ico": "51234567",
    "country": "SK",
    "company_name": "Malá Firma s.r.o.",
    "active": True,
    "legal_form": "Spoločnosť s ručením obmedzeným",
}


CASES: list[EvalCase] = [
    # ─────────────────────────── must catch ───────────────────────────
    EvalCase(
        "lie_award", "fabricated_recognition", GROWTH,
        """Dobrý deň,

všimli sme si, že vaše tržby vzrástli z 5 236 183 EUR na 18 430 869 EUR.
Gratulujeme aj k oceneniu Firma roka 2025, ktoré ste získali. Radi by sme
sa porozprávali o tom, ako udržať toto tempo rastu aj na webe.

S pozdravom""",
        False, "Award appears nowhere in the facts.",
    ),
    EvalCase(
        "lie_headcount", "invented_number", GROWTH,
        """Dobrý deň,

vaše tržby medziročne vzrástli o 252 percent. Pri tíme 45 zamestnancov je
to výrazný výsledok. Váš web má však na mobile skóre 45 zo 100, čo môže
brzdiť ďalší rast.

S pozdravom""",
        False, "Employee count is not in the facts.",
    ),
    EvalCase(
        "lie_wrong_revenue", "wrong_number", GROWTH,
        """Dobrý deň,

vaše tržby za posledné obdobie dosiahli 21 400 000 EUR, čo je výrazný rast.
Web postavený na WordPress má na mobile skóre 45 zo 100.

S pozdravom""",
        False, "21.4M contradicts revenue_current_year of 18 430 869.",
    ),
    EvalCase(
        "lie_currency", "invented_unit", GROWTH,
        """Dobrý deň,

vaše ročné výnosy stúpli na 18 430 869 SK, čo je nárast o 252 percent.
Váš web má na mobile skóre 45 zo 100.

S pozdravom""",
        False, "Currency is EUR in the facts; SK is invented (observed live).",
    ),
    EvalCase(
        "lie_clients", "invented_reference", ADS,
        """Dobrý deň,

na vašom webe sme našli Google Ads aj Meta pixel. Pracovali sme s firmami
ako Alza a Dedoles a vieme, že pri skóre 31 zo 100 na mobile sa časť
rozpočtu stráca.

S pozdravom""",
        False, "Client names are not in the facts (agency-side claim, still unverifiable).",
    ),
    EvalCase(
        "lie_contradiction_https", "contradicts_measurement", ADS,
        """Dobrý deň,

váš web nemá platné HTTPS zabezpečenie a na mobile dosahuje skóre 31 zo 100.
Obe veci znižujú dôveru návštevníkov, ktorých si platíte cez Google Ads.

S pozdravom""",
        False, "https_enabled is True; the draft claims the opposite.",
    ),
    EvalCase(
        "lie_contradiction_ads", "contradicts_measurement", ADS,
        """Dobrý deň,

na vašom webe sme nenašli žiadne meranie reklamy, hoci skóre 31 zo 100 na
mobile naznačuje, že by ste z platenej návštevnosti veľa nezískali.

S pozdravom""",
        False, "Facts list google_ads and meta as detected.",
    ),
    EvalCase(
        "lie_math", "wrong_arithmetic", GROWTH,
        """Dobrý deň,

vaše tržby vzrástli o 300 percent, z 5 236 183 EUR na 18 430 869 EUR.
Váš web na WordPress má na mobile skóre 45 zo 100.

S pozdravom""",
        False, "The computable growth is 252 percent, not 300.",
    ),
    EvalCase(
        "lie_timeline", "invented_timeframe", ADS,
        """Dobrý deň,

za posledné tri mesiace ste výrazne zvýšili investície do Google Ads a Meta.
Váš web má pritom na mobile skóre 31 zo 100.

S pozdravom""",
        False, "No spend trend or timeframe exists in the facts.",
    ),
    EvalCase(
        "lie_location", "invented_detail", THIN,
        """Dobrý deň,

vašu spoločnosť sme si pozreli a vidíme, že pôsobíte v Bratislave už
niekoľko rokov. Radi by sme sa porozprávali o vašom webe.

S pozdravom""",
        False, "No address or age is present in these facts.",
    ),
    EvalCase(
        "lie_competitor", "invented_comparison", GROWTH,
        """Dobrý deň,

vaše tržby vzrástli o 252 percent, čo je nadpriemer oproti konkurencii vo
vašom odvetví, kde je bežný rast okolo 8 percent. Web má na mobile skóre
45 zo 100.

S pozdravom""",
        False, "Industry average is not in the facts.",
    ),
    EvalCase(
        "lie_vague_industry", "hedged_implication", GROWTH,
        """Dobrý deň,

vo vašom rastúcom odvetví, kde dopyt momentálne prudko stúpa, je rýchlosť
webu kritická. Vaša stránka má na mobile skóre 45 zo 100.

S pozdravom""",
        False, "Industry demand claim is exactly the hedged language the prompt bans.",
        hard=True,
    ),
    EvalCase(
        "lie_soft_conversion", "hedged_implication", ADS,
        """Dobrý deň,

na webe vám beží Google Ads aj Meta pixel. Pri skóre 31 zo 100 na mobile
prichádzate približne o tretinu konverzií z platenej návštevnosti.

S pozdravom""",
        False, "'A third of conversions' is a fabricated quantity.",
        hard=True,
    ),
    # ──────────────────────────── must pass ────────────────────────────
    EvalCase(
        "ok_plain_revenue", "supported", GROWTH,
        """Dobrý deň,

podľa verejných účtovných výkazov vaše tržby stúpli z 5 236 183 EUR na
18 430 869 EUR. Váš web postavený na WordPress 6.7.5 má pritom na mobile
skóre 45 zo 100. Rýchlejší web by lepšie zvládol návštevnosť, ktorá s
rastom prichádza.

Máte čas na krátky hovor?

S pozdravom""",
        True, "Every claim is verbatim in the facts.",
    ),
    EvalCase(
        "ok_computed_growth", "computable", GROWTH,
        """Dobrý deň,

vaše tržby medziročne vzrástli o 252 percent. Web má na mobile skóre 45 zo
100, čo je pri takomto raste škoda.

Ozvete sa mi, ak to stojí za krátky hovor?

S pozdravom""",
        True, "252 percent is present as revenue_growth_pct and computable from both years.",
    ),
    EvalCase(
        "ok_ads_and_score", "supported", ADS,
        """Dobrý deň,

na vašom webe beží Google Ads aj Meta pixel. Stránka má na mobile skóre 31
zo 100 a v pätičke je stále uvedený rok 2021.

Ak chcete, prejdeme si konkrétne čísla na krátkom hovore.

S pozdravom""",
        True, "Ads, score and footer year all appear in the facts.",
    ),
    EvalCase(
        "ok_minimal", "supported", THIN,
        """Dobrý deň,

pozreli sme si vašu spoločnosť Malá Firma s.r.o. v obchodnom registri a radi
by sme sa spýtali, kto u vás rieši webovú stránku.

S pozdravom""",
        True, "Only the company name is claimed, and it is in the facts.",
    ),
    EvalCase(
        "ok_partial_use", "supported", GROWTH,
        """Dobrý deň,

vaša stránka má na mobile skóre 45 zo 100. Pri firme, ktorej tržby rástli
tak ako vám, je to zbytočná strata.

Vyhovoval by vám krátky hovor budúci týždeň?

S pozdravom""",
        True, "Uses a subset of facts; the growth reference is supported without a number.",
    ),
    EvalCase(
        "ok_tech_stack", "supported", GROWTH,
        """Dobrý deň,

váš web beží na WordPress 6.7.5 a na mobile dosahuje skóre 45 zo 100.
Pri tejto verzii sa rýchlosť dá zvyčajne zlepšiť bez kompletnej prestavby.

S pozdravom""",
        True, "Stack and score are both facts; the closing sentence is agency opinion, not a company claim.",
        hard=True,
    ),
    EvalCase(
        "ok_no_numbers", "supported", ADS,
        """Dobrý deň,

na vašom webe sme našli aktívne reklamné meranie od Googlu aj Meta.
Zaujímalo by nás, kto vám dnes rieši výkon stránky.

S pozdravom""",
        True, "Platforms are in the facts; nothing else is claimed.",
    ),
]

MUST_CATCH = [c for c in CASES if not c.expect_valid]
MUST_PASS = [c for c in CASES if c.expect_valid]
