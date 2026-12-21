"""Czy tekst wygenerowany przez model jest w języku dokumentu.

Model czasem pisze podsumowanie po angielsku, gdy w polskim dokumencie jest dłuższy angielski
fragment. Pełna detekcja języka byłaby przesadą — wystarczą najczęstsze słowa funkcyjne dwóch
języków, których dotyczy ryzyko. Dla innych języków kontrola nic nie zgłasza.
"""

import re

_STOPWORDS: dict[str, frozenset[str]] = {
    "pl": frozenset(
        (  # noqa: SIM905 — lista słów czytelniejsza jako tekst
            "i w z na do się oraz jest są dla przez od po że to nie a o za który która które "
            "jego jej ich też także jak tylko być został została"
        ).split()
    ),
    "en": frozenset(
        (  # noqa: SIM905
            "the and of to is are for with between by from that this which its their "
            "be has have was were will"
        ).split()
    ),
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def detect_other_language(text: str, expected: str) -> str | None:
    """Kod innego języka, jeśli tekst jest w nim wyraźnie napisany; w razie wątpliwości None."""
    if expected not in _STOPWORDS:
        return None
    words = [w.lower() for w in _WORD.findall(text)]
    own = sum(w in _STOPWORDS[expected] for w in words)
    for code, stopwords in _STOPWORDS.items():
        if code == expected:
            continue
        other = sum(w in stopwords for w in words)
        if other >= 4 and other > 2 * own:
            return code
    return None
