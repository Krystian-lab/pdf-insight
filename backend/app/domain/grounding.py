"""Deterministyczne porządkowanie wyników AI i kontrola, czy kwoty występują w tekście."""

import re
from collections.abc import Iterable

from app.domain.schema import Amount, DateItem

# Liczby w zapisie polskim i angielskim: „184 500,00", „2 500 000", „12,300.00", „8600", „4,2".
_NUMBER = re.compile(
    r"(?<![\d,.])\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+(?:[.,]\d{1,2})?(?!\d)"  # z separatorami tysięcy
    r"|(?<![\d,.])\d+(?:[.,]\d+)?"  # zwykła liczba
)
# Bez samego „m": „5 m" to częściej metry niż miliony i potwierdzałoby zmyśloną kwotę 5 000 000.
_MULTIPLIERS = {"tys": 1e3, "k": 1e3, "mln": 1e6, "million": 1e6, "mld": 1e9, "bn": 1e9}
_MULTIPLIER_AFTER = re.compile(r"\s*(tys|mln|million|mld|k|bn)\b\.?", re.IGNORECASE)
# Procent to nie kwota: „rabat 100%" nie może potwierdzić kwoty 100 PLN.
_PERCENT_AFTER = re.compile(r"\s*%")


def _candidates(token: str) -> set[float]:
    """Wszystkie sensowne interpretacje zapisu liczby (separator tysięcy vs dziesiętny)."""
    compact = token.replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    values: set[float] = set()
    seps = [c for c in compact if c in ",."]
    if not seps:
        values.add(float(compact))
        return values
    last = compact.rfind(seps[-1])
    decimals = len(compact) - last - 1
    # interpretacja: ostatni separator jest dziesiętny
    if decimals <= 2 or len(set(seps)) == 2:
        integer = re.sub(r"[.,]", "", compact[:last])
        values.add(float(f"{integer}.{compact[last + 1 :]}"))
    # interpretacja: wszystkie separatory to separatory tysięcy
    if decimals == 3:
        values.add(float(re.sub(r"[.,]", "", compact)))
    return values


def _variants(token: str) -> list[str]:
    """Wszystkie ciągłe fragmenty tokenu z grup cyfr. Po złączeniu wierszy liczby z sąsiednich
    linii mogą się skleić („12⏎184 500,00" → „12 184 500,00"), więc sprawdzamy też „12"
    i „184 500,00"."""
    parts = re.split(r"[ \u00a0\u202f]", token)
    return [" ".join(parts[i:j]) for i in range(len(parts)) for j in range(i + 1, len(parts) + 1)]


def numbers_in_text(text: str) -> set[float]:
    found: set[float] = set()
    # Zawijanie wierszy w PDF potrafi rozciąć liczbę: „295⏎200,00 zł" — łączymy białe znaki.
    text = re.sub(r"\s+", " ", text)
    for match in _NUMBER.finditer(text):
        if _PERCENT_AFTER.match(text, match.end()):
            continue
        values = {v for variant in _variants(match.group(0)) for v in _candidates(variant)}
        for value in values:
            found.add(round(value, 2))
            multiplier = _MULTIPLIER_AFTER.match(text, match.end())
            if multiplier:
                found.add(round(value * _MULTIPLIERS[multiplier.group(1).lower()], 2))
    return found


def ungrounded_amounts(amounts: Iterable[Amount], source_text: str) -> list[Amount]:
    known = numbers_in_text(source_text)
    return [a for a in amounts if round(a.value, 2) not in known]


def dedupe_strings(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = " ".join(item.split())
        key = clean.casefold()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def dedupe_amounts(amounts: Iterable[Amount]) -> list[Amount]:
    seen: set[tuple[float, str, str]] = set()
    out: list[Amount] = []
    for a in amounts:
        key = (round(a.value, 2), a.currency, a.context.casefold())
        if key not in seen:
            seen.add(key)
            out.append(a)
    return out


def dedupe_dates(dates: Iterable[DateItem], limit: int | None = None) -> list[DateItem]:
    """Usuwa duplikaty, zostawia `limit` pierwszych dat w kolejności zwróconej przez model (nie
    prosimy go o ranking), a dopiero potem sortuje chronologicznie. Sortowanie przed limitem
    zawsze odcinałoby najpóźniejsze terminy, np. zmienione aneksem na końcu dokumentu."""
    seen: set[tuple[str, str]] = set()
    out: list[DateItem] = []
    for d in dates:
        key = (d.date, d.context.casefold())
        if key not in seen:
            seen.add(key)
            out.append(d)
    return sorted(out[:limit], key=lambda d: d.date)


_MONTHS_PL = [
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
]
_MONTHS_EN = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]


def _date_pattern(iso: str) -> re.Pattern[str]:
    y, m, d = (int(part) for part in iso.split("-"))
    day = rf"0?{d}"
    month = rf"0?{m}"
    pl = _MONTHS_PL[m - 1]
    # Pełna nazwa albo skrót: „March", „Mar", „Mar." („Sept" jako częsty wyjątek).
    en = rf"(?:{_MONTHS_EN[m - 1]}|{_MONTHS_EN[m - 1][:3]}{'t?' if m == 9 else ''}\.?)"
    forms = [
        rf"{day}[./-]{month}[./-]{y}",  # 12.03.2026, 1.4.2026, 12/03/2026
        # Format USA miesiąc/dzień/rok, tylko z ukośnikiem: „03.04.2026" z kropkami to w Polsce
        # 3 kwietnia i nie może potwierdzić zamienionego przez model 4 marca.
        rf"{month}/{day}/{y}",  # 03/04/2026 = 4 marca, 12/31/2026
        rf"{y}-{m:02d}-{d:02d}",  # 2026-03-12
        rf"{day}(?:st|nd|rd|th)?\s+(?:{pl}|{en})\s+{y}",  # 12 marca 2026, 12th March 2026
        rf"{en}\s+{day}(?:st|nd|rd|th)?,?\s+{y}",  # March 12, 2026, Mar 12 2026
    ]
    return re.compile(rf"(?<!\d)(?:{'|'.join(forms)})(?!\d)", re.IGNORECASE)


def date_in_text(iso: str, text: str) -> bool:
    """Czy dzień, miesiąc i rok daty są zapisane w tekście (w jednym z typowych formatów)."""
    return _date_pattern(iso).search(re.sub(r"\s+", " ", text)) is not None


def format_amount(a: Amount) -> str:
    return f"{a.value:,.2f}".replace(",", " ").replace(".", ",") + f" {a.currency}"
