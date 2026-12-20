"""Licznik zdań odporny na typowe skróty. Ten sam algorytm jest w frontend/src/lib/sentences.ts.

Zdanie kończy się znakiem . ! ? lub …, po którym jest biały znak i wielka litera, cyfra
albo cudzysłów/nawias — chyba że kropka zamyka skrót, po którym zwykle stoi nazwa własna
(„ul. Portowa", „dr Nowak") albo inicjał („A. Kowalczyk").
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

_BOUNDARY = re.compile(r"[.!?…]+[\"'”»)]*\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9„\"«(])")
_LAST_WORD = re.compile(r"(\S+)$")


def _ends_with_abbreviation(fragment: str) -> bool:
    match = _LAST_WORD.search(fragment)
    if match is None:
        return False
    word = match.group(1).rstrip(".").lower()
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
        if before.endswith(".") and _ends_with_abbreviation(before):
            continue
        count += 1
    return count
