"""The two evaluators added for the Real Estate Prospecting lens.

The one thing each must get right: absence of a signal is not the same as
evidence of its absence. A company whose ad-pixel scan never ran (site down,
fetch failed) must not score as "confirmed no ads" — that would reward a
broken scrape the same as a clean negative result.
"""

from app.scoring import _active_and_incorporated_passed, _no_ad_spend_passed


def test_active_and_incorporated_passes_for_active_sro():
    results = {"registry_lookup": {"active": True, "legal_form": "s.r.o."}}
    assert _active_and_incorporated_passed(results) is True


def test_active_and_incorporated_fails_when_inactive():
    results = {"registry_lookup": {"active": False, "legal_form": "s.r.o."}}
    assert _active_and_incorporated_passed(results) is False


def test_active_and_incorporated_fails_on_wrong_legal_form():
    # e.g. a sole proprietor (živnostník) slipping through registry data.
    results = {"registry_lookup": {"active": True, "legal_form": "živnosť"}}
    assert _active_and_incorporated_passed(results) is False


def test_active_and_incorporated_fails_when_registry_lookup_missing():
    assert _active_and_incorporated_passed({}) is False


def test_no_ad_spend_passes_when_scan_succeeded_and_found_nothing():
    results = {"ad_pixel_detect": {"ad_platforms_detected": []}}
    assert _no_ad_spend_passed(results) is True


def test_no_ad_spend_fails_when_ads_detected():
    results = {"ad_pixel_detect": {"ad_platforms_detected": ["google_ads"]}}
    assert _no_ad_spend_passed(results) is False


def test_no_ad_spend_fails_when_scan_never_succeeded():
    """The critical case: no result at all must not be read as 'no ads'."""
    assert _no_ad_spend_passed({}) is False
