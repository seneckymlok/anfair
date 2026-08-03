"""The draft style contract, checked without spending a model call.

These assertions are the deterministic half of the eval harness: they run in
the normal suite on every change, while evals/run_validator.py measures the
half that needs a live model. Cases here are drawn from real generated drafts
(the fallback template, the observed sign-off failure) rather than invented.
"""

import pytest

from app.rag import (
    _sk_number,
    _slovak_typography,
    draft_style_issues,
    sender_prompt_block,
    signature_block,
    template_only_fallback,
    unsupported_numbers,
    with_signature,
)

SENDER = {
    "sender_name": "Filip Hegedüs",
    "sender_role": "konateľ",
    "agency_name": "Free STP",
    "services_description": "Robíme redizajn webov.",
    "sender_email": "filip@freestp.sk",
    "sender_website": "www.freestp.sk",
}

CLEAN = """Dobrý deň,

vaše tržby vzrástli o 252 percent. Váš web má na mobile skóre 45 zo 100.

Máte čas na krátky hovor?

S pozdravom"""


def test_clean_draft_has_no_issues():
    assert draft_style_issues(CLEAN) == []


def test_fallback_template_honors_the_contract():
    """The deterministic fallback ships when the model failed twice; it must
    be at least as presentable as a generated draft."""
    text = template_only_fallback(
        {
            "company_name": "NEOXX a. s.",
            "revenue_growth_pct": 252.0,
            "revenue_previous_year": 5236183,
            "revenue_current_year": 18430869,
            "mobile_lighthouse_score": 45,
            "https_enabled": False,
            "footer_copyright_year": 2021,
            "ad_platforms_detected": ["google_ads", "meta"],
        }
    )
    assert draft_style_issues(text) == []
    # Slovak platform names, not raw scraper keys.
    assert "Google Ads, Meta" in text
    assert "google_ads" not in text


@pytest.mark.parametrize(
    "value, expected",
    [
        # Groups are joined by U+00A0 on purpose: Slovak typography, and it
        # keeps a number from breaking across lines in the sent email.
        (5236183.0, "5 236 183"),  # never "5236183.0" to a company
        (252.0, "252"),
        (21.9, "21,9"),  # Slovak decimal comma
        (1000, "1 000"),
        (None, "None"),
    ],
)
def test_slovak_number_formatting(value, expected):
    assert _sk_number(value) == expected


def test_fallback_omits_missing_and_empty_facts():
    """An empty ad_platforms_detected is a verified absence: it must silence
    the ads line rather than produce an empty one."""
    text = template_only_fallback(
        {"company_name": "Test s.r.o.", "ad_platforms_detected": []}
    )
    assert "meranie reklamy" not in text
    assert draft_style_issues(text) == []


@pytest.mark.parametrize(
    "text, expected",
    [
        (CLEAN.replace("zo 100.", "zo 100 — to je málo."), "contains em/en dash"),
        (CLEAN.replace("hovor?", "hovor!"), "contains exclamation mark"),
        (CLEAN.replace("S pozdravom", "Best regards"), "missing 'S pozdravom' sign-off"),
        (CLEAN.replace("S pozdravom", ""), "missing 'S pozdravom' sign-off"),
    ],
)
def test_violations_are_named(text, expected):
    assert expected in draft_style_issues(text)


def test_invented_sender_after_signoff_is_caught():
    text = CLEAN + "\n\nJán Novák\nAnfair s.r.o."
    issues = draft_style_issues(text)
    assert any("invented sender" in issue for issue in issues)


def test_filler_phrases_are_caught():
    text = CLEAN.replace(
        "vaše tržby", "dúfam, že sa máte dobre. Vaše tržby"
    )
    assert any("filler phrase" in issue for issue in draft_style_issues(text))


def test_english_draft_is_rejected():
    english = """Hello,

your revenue grew by 252 percent. Your website scores 45 out of 100 on mobile.

Do you have time for a short call?

S pozdravom"""
    # The sign-off alone must not make an English body pass as Slovak.
    assert "does not read as Slovak" in draft_style_issues(english)


# ------------------------------------------------------- sender identity ----

def test_signature_is_assembled_from_settings_only():
    signature = signature_block(SENDER)
    assert signature.splitlines() == [
        "Filip Hegedüs",
        "konateľ",
        "Free STP",
        "filip@freestp.sk · www.freestp.sk",
    ]


def test_no_sender_name_means_no_signature():
    """An unconfigured organization still gets a usable letter; it just ends
    at the sign-off for them to complete by hand."""
    assert signature_block({"agency_name": "Free STP"}) == ""
    assert with_signature(CLEAN, {}) == CLEAN


def test_signature_omits_missing_optional_lines():
    signature = signature_block({"sender_name": "Jana Nová", "agency_name": "Studio"})
    assert signature.splitlines() == ["Jana Nová", "Studio"]


def test_signed_letter_passes_the_style_contract():
    """The appended signature must not read as an invented sender when the
    linter is told what the real one is."""
    signed = with_signature(CLEAN, SENDER)
    assert draft_style_issues(signed, signature_block(SENDER)) == []
    # ...and without that context it is still correctly suspicious.
    assert any(
        "invented sender" in issue for issue in draft_style_issues(signed)
    )


def test_sender_prompt_block_offers_agency_but_forbids_contact_details():
    block = sender_prompt_block(SENDER)
    assert "Free STP" in block
    assert "Robíme redizajn webov." in block
    # The model is told not to write contact details into the body.
    assert "signature" in block.lower()
    # Personal contact data is never handed to the model as body material.
    assert "filip@freestp.sk" not in block


def test_sender_prompt_block_without_configuration():
    block = sender_prompt_block({})
    assert "not configured" in block


def test_missing_greeting_is_caught():
    """Observed live: a draft opened straight into "Všimli sme si", which in a
    Slovak business letter reads as rude."""
    no_greeting = CLEAN.split("\n\n", 1)[1]
    assert "missing 'Dobrý deň' greeting" in draft_style_issues(no_greeting)


def test_reported_non_finding_is_caught():
    """Observed live on a NEOXX draft: the scan found no ad platforms and the
    model announced that to the recipient. True, useless, and it reveals the
    letter as machine-assembled."""
    text = CLEAN.replace(
        "vaše tržby",
        "zaznamenali sme, že nepoužívate žiadne reklamné platformy. Vaše tržby",
    )
    assert any(
        "non-finding" in issue for issue in draft_style_issues(text)
    )


# --------------------------------------------------- deterministic numbers ----

NUM_FACTS = {
    "company_name": "NEOXX a. s.",
    "revenue_previous_year": 5236183.0,
    "revenue_current_year": 18430869.0,
    "revenue_growth_pct": 252.0,
    "revenue_currency": "EUR",
    "mobile_lighthouse_score": 45,
    "tech_stack": ["WordPress 6.7.5"],
}


def test_number_guard_accepts_facts_and_permitted_arithmetic():
    ok = """Dobrý deň,

tržby vám vzrástli z 5 236 183 EUR na 18 430 869 EUR, teda o 252 percent.
Web na WordPress 6.7.5 má na mobile skóre 45 zo 100.

S pozdravom"""
    assert unsupported_numbers(ok, NUM_FACTS) == []


def test_number_guard_catches_a_figure_the_recipient_could_check():
    """The exact failure class this layer exists for: a number that reads as
    authoritative and is wrong."""
    assert unsupported_numbers(
        "Tržby vám vzrástli o 300 percent.", NUM_FACTS
    ) == ["300"]
    assert unsupported_numbers(
        "Vaše tržby dosiahli 21 400 000 EUR.", NUM_FACTS
    ) == ["21 400 000"]


def test_number_guard_tolerates_rounding_and_scaling_a_writer_would_use():
    assert unsupported_numbers("Tržby 18,4 milióna EUR.", NUM_FACTS) == []
    assert unsupported_numbers("Rast o 252 %.", NUM_FACTS) == []


def test_number_guard_ignores_prose_numbers():
    """A proposed call length is the sender's own offer, not a claim about the
    recipient, and must not trip the guard."""
    assert unsupported_numbers(
        "Máte 15 minút na krátky hovor budúci týždeň?", NUM_FACTS
    ) == []


def test_number_guard_does_not_split_version_strings():
    """'WordPress 6.7.5' must arrive whole; read as 6.7 it looks unsupported."""
    assert unsupported_numbers("Beží vám WordPress 6.7.5.", NUM_FACTS) == []


# ------------------------------------------------------ Slovak typography ----

@pytest.mark.parametrize(
    "raw, expected",
    [
        # Both observed on real drafts (Estate Invest, NEOXX).
        ("rast o 31.5 % za rok", "rast o 31,5 % za rok"),
        # U+00A0 on purpose: the figure and its unit must stay on one line.
        ("nárast o 252% na", "nárast o 252\u00a0% na"),
        # A dotted version string is not a decimal number.
        ("beží na WordPress 6.7.5", "beží na WordPress 6.7.5"),
        # Hostnames must survive untouched.
        ("web estateinvest.sk a", "web estateinvest.sk a"),
        ("píšte na filip@freestp.sk", "píšte na filip@freestp.sk"),
        # Space-grouped thousands are already correct.
        ("tržby 18 430 869 EUR", "tržby 18 430 869 EUR"),
    ],
)
def test_slovak_typography_normalisation(raw, expected):
    assert _slovak_typography(raw) == expected


def test_percent_sign_is_joined_by_a_non_breaking_space():
    """The number and its unit must not split across lines in the sent mail."""
    assert _slovak_typography("252%") == "252 %"


def test_fallback_leads_with_the_won_contract():
    """The award is the only dated fact, so it opens the fallback the same way
    it opens a generated letter."""
    text = template_only_fallback({
        "company_name": "COLAS Slovakia, a.s.",
        "public_contract_subject": "Rekonštrukcia miestnych komunikácií",
        "public_contract_buyer": "Mesto Trenčín",
        "mobile_lighthouse_score": 34,
    })
    first_bullet = next(l for l in text.splitlines() if l.startswith("- "))
    assert "Získali ste zákazku" in first_bullet
    assert "Mesto Trenčín" in first_bullet
    assert draft_style_issues(text) == []


def test_fallback_never_promises_a_list_it_cannot_deliver():
    """Observed live on a tender winner with no website scan: the letter
    announced "niekoľko konkrétnych vecí" and then listed none."""
    text = template_only_fallback({"company_name": "Tichá s.r.o."})
    assert "konkrétnych vecí" not in text
    assert "- " not in text
    assert "kto u vás rieši" in text
    assert draft_style_issues(text) == []


def test_wall_of_text_is_caught():
    """Observed on the DATALAN letter: every fact sourced and correct, and the
    whole argument delivered as one unbroken block."""
    blob = """Dobrý deň,

Zaznamenali sme, že ste získali rámcovú dohodu na dodávky techniky. Pri takomto
raste je spoľahlivý web kľúčový. Vaše mobilné skóre je 37, čo naznačuje priestor
na zlepšenie. Ponúkame redizajn webov a zrýchľovanie stránok. Rád by som vám to
predstavil na krátkom hovore.

S pozdravom"""
    assert any("wall of text" in issue for issue in draft_style_issues(blob))


def test_well_shaped_letter_passes():
    shaped = """Dobrý deň,

Zaznamenali sme, že ste získali rámcovú dohodu na dodávky techniky pre
Katolícku univerzitu v Ružomberku.

Vaše mobilné skóre Lighthouse je 37 zo 100. Pri takto veľkej zákazke je to
škoda, lebo web je prvé, čo si partner overí.

Máte čas na krátky hovor budúci týždeň?

S pozdravom"""
    assert draft_style_issues(shaped) == []


def test_greeting_is_not_counted_as_a_paragraph():
    """A two-sentence body must not be judged by the greeting above it."""
    short = "Dobrý deň,\n\nVaše skóre je 37 zo 100. Máte čas na hovor?\n\nS pozdravom"
    assert draft_style_issues(short) == []


def test_a_bulleted_list_is_not_a_wall_of_text():
    """The fallback template is a list by design; judging it as prose would
    condemn the one letter shape that can never hallucinate."""
    listed = """Dobrý deň,

pozreli sme si NEOXX a. s. a všimli sme si niekoľko konkrétnych vecí:
- Tržby medziročne vzrástli o 252 %.
- Na vašom webe beží aktívne meranie reklamy: Google Ads, Meta.
- Rýchlosť vášho webu na mobile má skóre 45/100.
- Váš web nemá platné HTTPS zabezpečenie.
- V pätičke webu je stále uvedený rok 2021.

Ak vám niektorý z bodov stojí za krátky hovor, radi prejdeme detaily.

S pozdravom"""
    assert draft_style_issues(listed) == []


@pytest.mark.parametrize(
    "raw, expected",
    [
        # Observed on the DATALAN letter: American grouping in a Slovak
        # sentence, where a comma reads as a decimal point.
        ("vzrástli na 60,537,345 EUR", "vzrástli na 60 537 345 EUR"),
        ("tržby 1,250,000 EUR", "tržby 1 250 000 EUR"),
        # A genuine Slovak decimal must survive.
        ("rast o 21,9 %", "rast o 21,9 %"),
        ("skóre 37 zo 100", "skóre 37 zo 100"),
    ],
)
def test_english_thousand_separators_are_converted(raw, expected):
    assert _slovak_typography(raw) == expected


def test_regrouped_number_becomes_checkable_again():
    """The guard could not parse "60,537,345" and skipped it silently. Once
    the grouping is Slovak, the figure is verifiable like any other."""
    facts = {"revenue_current_year": 60537345.0}
    assert unsupported_numbers(_slovak_typography("tržby 60,537,345 EUR"), facts) == []
    # Groups are joined by U+00A0, so the figure reported back carries it too.
    assert unsupported_numbers(
        _slovak_typography("tržby 99,999,999 EUR"), facts
    ) == ["99\u00a0999\u00a0999"]


@pytest.mark.parametrize(
    "phrase",
    [
        "Pri takom úspechu sa mnohé firmy rozhodnú aktualizovať web.",
        "Pomáhame firmám ako je tá vaša s redizajnom.",
        "Väčšina firiem v tomto období investuje do webu.",
    ],
)
def test_generic_appeals_to_other_companies_are_caught(phrase):
    """All three observed live. They say nothing about this recipient, cannot
    be verified, and are the tell of a template."""
    text = f"Dobrý deň,\n\n{phrase}\n\nS pozdravom"
    assert any("filler phrase" in issue for issue in draft_style_issues(text))
