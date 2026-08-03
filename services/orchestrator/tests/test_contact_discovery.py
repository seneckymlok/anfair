"""Extraction of the recipient: emails, phones, and who they belong to.

A wrong address is worse than none, so most of these pin what must NOT be
extracted. Every rejected case below was seen on a real Slovak site.
"""

import pytest

from app.scrapers.contact_discovery import (
    classify_email,
    extract,
    normalize_phone,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("info@firma.sk", ("info@firma.sk", "info")),
        ("Obchod@Firma.sk", ("obchod@firma.sk", "obchod")),
        # mailto: values arrive percent-encoded; observed on datalan.sk, where
        # a leading %20 otherwise became part of the local part.
        ("%20info@firma.sk", ("info@firma.sk", "info")),
        ("jan.novak@firma.sk", ("jan.novak@firma.sk", None)),
    ],
)
def test_company_addresses_are_kept_and_labelled(raw, expected):
    assert classify_email(raw, "firma.sk") == expected


@pytest.mark.parametrize(
    "raw",
    [
        "noreply@firma.sk",          # never answered by a person
        "someone@sentry.io",         # error tracking, not the company
        "logo@2x.png",               # an asset filename read as an address
        "hello@wixpress.com",        # the site builder's own address
        "sales@unrelated-corp.com",  # a different company entirely
        "info@gmail.com",            # template filler, seen live on neoxx.sk
    ],
)
def test_addresses_that_are_not_the_company_are_dropped(raw):
    assert classify_email(raw, "firma.sk") is None


def test_a_real_freemail_account_is_kept():
    """Small companies genuinely run on freemail; only role-named freemail
    inboxes are filler."""
    assert classify_email("neoxx@gmail.com", "neoxx.sk") == (
        "neoxx@gmail.com",
        None,
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("+421 911 441 661", "+421911441661"),
        ("0911 441 661", "+421911441661"),
        ("02/5025 7777", "+421250257777"),
        ("+420 733 547 352", "+420733547352"),
        ("00421 911 441 661", "+421911441661"),
    ],
)
def test_phone_numbers_are_normalised(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["123", "2026", "+1 555 0100", "0900", "1234567890123456"],
)
def test_digit_runs_that_are_not_phone_numbers_are_rejected(raw):
    assert normalize_phone(raw) is None


def test_html_entities_are_decoded():
    """The line drawn here: an entity reference is how HTML encodes a
    character, and a browser shows the reader a normal clickable address. Text
    that says "(at)" is the document itself refusing, and that is honoured
    below."""
    assert classify_email("&#105;nfo@firma.sk", "firma.sk") == (
        "info@firma.sk",
        "info",
    )


def test_obfuscated_addresses_are_left_alone():
    """"meno (at) firma.sk" is the owner asking not to be harvested. Undoing
    that is a decision about someone else's wishes, not a parsing problem."""
    html = '<p>Napíšte nám: obchod (at) firma.sk alebo obchod [zavinac] firma.sk</p>'
    emails, _ = extract(html, "firma.sk")
    assert emails == {}


def test_script_noise_does_not_become_a_phone_number():
    """Inline scripts and tracking ids are full of digit runs; only visible
    text is read."""
    html = (
        '<script>var id="00421000000000"; var ts=421911441661;</script>'
        "<p>Volajte 0911 441 661</p>"
    )
    _, phones = extract(html, "firma.sk")
    assert phones == {"+421911441661"}


def test_contact_page_and_body_addresses_are_both_found():
    html = """
      <a href="mailto:obchod@firma.sk">napíšte nám</a>
      <div class="footer">fakturacia@firma.sk · tel. +421 2 5025 7777</div>
    """
    emails, phones = extract(html, "firma.sk")
    assert emails == {"obchod@firma.sk": "obchod", "fakturacia@firma.sk": "fakturácia"}
    assert phones == {"+421250257777"}


def test_percent_encoded_mailto_yields_one_address_not_two():
    """A word boundary sits between "%" and "2", so a naive \\b let the match
    start at "20info" and produced a bogus second address next to the real
    one. Observed live on datalan.sk."""
    emails, _ = extract('<a href="mailto:%20info@firma.sk">píšte</a>', "firma.sk")
    assert emails == {"info@firma.sk": "info"}
