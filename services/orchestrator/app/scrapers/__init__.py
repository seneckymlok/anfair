"""Scraper implementations, keyed exactly like scraper_registry in the database.

A scraper is an async callable taking a params dict (from scrape_jobs.params)
and returning a result dict that must validate against the registry row's
output_schema — the worker enforces that, not the scraper.
"""

from collections.abc import Awaitable, Callable

from .ad_pixel import ad_pixel_detect
from .registry_lookup import registry_lookup

Scraper = Callable[[dict], Awaitable[dict]]

SCRAPERS: dict[str, Scraper] = {
    "registry_lookup": registry_lookup,
    "ad_pixel_detect": ad_pixel_detect,
    # financial_growth and tech_failure_grade are registered in the database
    # catalog but not implemented yet; the worker fails their jobs cleanly
    # (with a credit refund) rather than pretending.
}
