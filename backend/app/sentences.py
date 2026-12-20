"""Licznik zdań odporny na typowe skróty. Ten sam algorytm jest w frontend/src/lib/sentences.ts.

Zdanie kończy się znakiem . ! ? lub …, po którym jest biały znak i wielka litera, cyfra
albo cudzysłów/nawias — chyba że kropka zamyka skrót, po którym zwykle stoi nazwa własna
(„ul. Portowa", „dr Nowak") albo inicjał („A. Kowalczyk"). Skróty, po których zwykle stoi
liczba („tj. 226 935 zł", „ust. 2", „godz. 10:00"), nie kończą zdania, gdy po nich jest cyfra.
"""

import re

# Skróty, po których zwykle występuje wielka litera, a które nie kończą zdania.
ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "ul",
        "al",
        "pl",
        "os",
        "dr",
        "prof",
        "mgr",
        "inż",
        "hab",
        "św",
        "gen",
        "płk",
        "mr",
        "mrs",
        "ms",
        "st",
        "no",
        "nr",
    }
)

# Skróty, po których zwykle występuje liczba — nie kończą zdania, gdy następny znak to cyfra.
NUMBER_ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "art",
        "ca",
        "godz",
        "min",
        "mld",
        "mln",
        "ok",
        "par",
        "pkt",
        "poz",
        "pp",
        "p",
        "rozdz",
        "s",
        "str",
        "tab",
        "tj",
        "tys",
        "ust",
        "wg",
        "zał",
        "approx",
        "sec",
        "vol",
    }
)

_BOUNDARY = re.compile(r"[.!?…]+[\"'”»)]*\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9„\"«(])")
_LAST_WORD = re.compile(r"(\S+)$")


def _ends_with_abbreviation(fragment: str, next_char: str) -> bool:
    match = _LAST_WORD.search(fragment)
    if match is None:
        return False
    word = match.group(1).rstrip(".").lower()
    if word in NUMBER_ABBREVIATIONS and next_char.isdigit():
        return True
    # inicjał, np. „A." w „A. Kowalczyk"
    if len(word) == 1 and word.isalpha():
        return True
    return word in ABBREVIATIONS


def count_sentences(text: str) -> int:
    text = text.strip()
    if not text:
        return 0
    count = 1
    for match in _BOUNDARY.finditer(text):
        before = text[: match.start() + 1]
        next_char = text[match.end() : match.end() + 1]
        if before.endswith(".") and _ends_with_abbreviation(before, next_char):
            continue
        count += 1
    return count
