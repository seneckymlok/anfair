"""The readable names, and the copy of them the web app carries.

taxonomy.py is the original. apps/web/lib/nace.ts is a mirror, so the calling
queue can label a filter chip without a round trip for a constant that changes
when a published classification does -- which is to say, almost never.

A copy nobody checks is a copy that is wrong within a month, and both failure
modes here are quiet: a division added on this side would simply never appear
as a filter, and one renamed here would keep showing the old name to the
person on the phone.
"""

import os
import pathlib
import re

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app.taxonomy import NACE_DIVISIONS  # noqa: E402

_WEB_COPY = (
    pathlib.Path(__file__).resolve().parents[3] / "apps/web/lib/nace.ts"
)


def test_the_typescript_copy_of_the_divisions_has_not_drifted():
    if not _WEB_COPY.exists():
        pytest.skip("web app not present")
    pairs = dict(
        re.findall(r'^\s*"(\d{2})":\s*"([^"]+)"', _WEB_COPY.read_text(), re.M)
    )
    assert pairs == NACE_DIVISIONS, (
        "apps/web/lib/nace.ts and taxonomy.NACE_DIVISIONS disagree"
    )
