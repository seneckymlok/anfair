"""Human names for the codes the pool stores, and the folding both ends use.

The registry gives Anfair numbers: NUTS region codes and two-digit NACE codes.
`companies.nace_text` is empty for every row, so these maps are the only way to
put a readable word in front of a person — and the only honest way to *offer* a
choice, since an option nobody can read is not a choice.

`municipality` used to be empty too, and most of this module was written around
that. 0035 changed it: the register had been sending `mesto` all along and the
ingest was discarding it. What it sends is not a bare city name, though —
"Bratislava - mestská časť Nové Mesto", "Košice - mestská časť Sever" — so a
prompt saying "Bratislava" has to match seventeen different stored strings.
That is what `fold` and prefix matching are for.

Both maps are closed sets from published classifications, not guesses. A code
missing from them falls back to the code itself rather than to an invented
label: showing "SK099" is unhelpful, but showing the wrong region name is worse.
"""

import unicodedata

# NUTS 3, the eight Slovak regions. Population-weighted counts in the live pool
# match the published distribution (Bratislava largest by a wide margin), which
# is the sanity check that these codes mean what they appear to.
SK_REGIONS: dict[str, str] = {
    "SK010": "Bratislavský kraj",
    "SK021": "Trnavský kraj",
    "SK022": "Trenčiansky kraj",
    "SK023": "Nitriansky kraj",
    "SK031": "Žilinský kraj",
    "SK032": "Banskobystrický kraj",
    "SK041": "Prešovský kraj",
    "SK042": "Košický kraj",
}

# NACE rev. 2 divisions, limited to those that actually appear in the pool in
# meaningful numbers plus the ones a user is likely to ask for by name. Two
# digits is the right granularity for a question: four would offer hundreds of
# near-identical options, one would offer eight useless ones.
NACE_DIVISIONS: dict[str, str] = {
    "41": "Výstavba budov",
    "42": "Inžinierske stavby",
    "43": "Špecializované stavebné práce",
    "45": "Predaj a opravy motorových vozidiel",
    "46": "Veľkoobchod",
    "47": "Maloobchod",
    "49": "Pozemná doprava",
    "52": "Skladovanie a podpora dopravy",
    "55": "Ubytovanie",
    "56": "Reštaurácie a pohostinstvá",
    "58": "Vydavateľské činnosti",
    "59": "Film, video a hudba",
    "62": "IT a programovanie",
    "63": "Informačné služby",
    "64": "Finančné služby",
    "66": "Pomocné finančné činnosti",
    "68": "Realitné činnosti",
    "69": "Právne a účtovnícke služby",
    "70": "Riadenie a poradenstvo",
    "71": "Architektúra a inženierstvo",
    "72": "Výskum a vývoj",
    "73": "Reklama a výskum trhu",
    "74": "Ostatné profesijné činnosti",
    "77": "Prenájom a lízing",
    "78": "Sprostredkovanie práce",
    "79": "Cestovné agentúry",
    "80": "Bezpečnostné služby",
    "81": "Správa a údržba budov",
    "82": "Administratívne a podporné služby",
    "85": "Vzdelávanie",
    "86": "Zdravotná starostlivosť",
    "90": "Umenie a kultúra",
    "93": "Sport a rekreácia",
    "95": "Opravy počítačov a spotrebičov",
    "96": "Ostatné osobné služby",
}


def fold(text: str) -> str:
    """Lowercase and strip diacritics.

    Lives here rather than in clarify because both ends of the city filter
    need it and they must not drift: `sourcing` folds `mesto` into
    `municipality_folded` on the way in, `clarify` folds the prompt on the way
    out, and a match happens only if the two agree character for character.
    Slovak is routinely typed without diacritics — "kosicky kraj", "zilina",
    "trzby" — so matching the accented form only meant those prompts silently
    failed. Decompose, drop the combining marks, recompose.

    Migration 0036 backfills the same folding in SQL with translate() over the
    Slovak and Czech alphabets; test_sourcing asserts the two agree."""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text.lower())
        if not unicodedata.combining(ch)
    )


def region_label(code: str | None) -> str:
    if not code:
        return "neuvedený región"
    return SK_REGIONS.get(code, code)


def nace_label(code: str | None) -> str:
    if not code:
        return "neuvedené odvetvie"
    return NACE_DIVISIONS.get(code[:2], f"NACE {code[:2]}")


# Towns people name, and the region each belongs to.
#
# This map was a workaround: `municipality` was empty for every company, so a
# town could only ever narrow to its region, and matching it here was the
# honest version of that limit. 0035 filled the column in, so the reasoning
# changes rather than the map. A town is now matched as a town first; the
# region stays as the *fallback*, for when the narrow filter would return too
# few companies to fill the hunt. Someone typing "firmy v Poprade" who could
# only be given four Poprad companies means the surrounding area, and widening
# to Prešovský kraj is the right answer — but it is a second choice now, not
# the only one available.
#
# Keys are written folded (lowercase, no diacritics) because prompts routinely
# arrive that way: "zilina", "kosice", "presov". They double as the prefix
# matched against `municipality_folded`, which is why "bratislav" (not
# "bratislava") is the correct key: it has to catch "bratislava - mestska cast
# nove mesto" as well as the bare name.
REGION_ALIASES: dict[str, str] = {
    "bratislav": "SK010",
    "trnav": "SK021",
    "piestan": "SK021",
    "trencin": "SK022",
    "prievidz": "SK022",
    "nitr": "SK023",
    "nove zamky": "SK023",
    "zilin": "SK031",
    "martin": "SK031",
    "ruzomberok": "SK031",
    "banska bystric": "SK032",
    "zvolen": "SK032",
    "presov": "SK041",
    "poprad": "SK041",
    "kosic": "SK042",
    "michalovc": "SK042",
    "spisska": "SK042",
}


# Readable names for the alias stems, for the confirm card. The stems are
# deliberately truncated so they match declensions and borough names, which
# makes them unfit to show anyone: "firmy v bratislav" is not a sentence. Same
# closed set as REGION_ALIASES, and asserted to stay in step.
TOWN_LABELS: dict[str, str] = {
    "bratislav": "Bratislava",
    "trnav": "Trnava",
    "piestan": "Piešťany",
    "trencin": "Trenčín",
    "prievidz": "Prievidza",
    "nitr": "Nitra",
    "nove zamky": "Nové Zámky",
    "zilin": "Žilina",
    "martin": "Martin",
    "ruzomberok": "Ružomberok",
    "banska bystric": "Banská Bystrica",
    "zvolen": "Zvolen",
    "presov": "Prešov",
    "poprad": "Poprad",
    "kosic": "Košice",
    "michalovc": "Michalovce",
    "spisska": "Spišská Nová Ves",
}


def town_label(alias: str) -> str:
    """A stem's readable name, falling back to the stem rather than to an
    invented one — the same rule region_label and nace_label follow."""
    return TOWN_LABELS.get(alias, alias)
