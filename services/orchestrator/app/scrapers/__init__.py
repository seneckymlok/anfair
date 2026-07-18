"""Scraper implementations, keyed exactly like scraper_registry in the database.

A scraper is an async callable taking a params dict (from scrape_jobs.params)
and returning a result dict that must validate against the registry row's
output_schema — the worker enforces that, not the scraper.
"""

from collections.abc import Awaitable, Callable

from .ad_pixel import ad_pixel_detect
from .financial_growth import financial_growth
from .registry_lookup import registry_lookup
from .tech_failure import tech_failure_grade

Scraper = Callable[[dict], Awaitable[dict]]

SCRAPERS: dict[str, Scraper] = {
    "registry_lookup": registry_lookup,
    "ad_pixel_detect": ad_pixel_detect,
    "financial_growth": financial_growth,
    "tech_failure_grade": tech_failure_grade,
}
