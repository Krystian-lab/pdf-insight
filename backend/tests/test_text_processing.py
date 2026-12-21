import pytest

from app.domain.document import PageText
from app.domain.grounding import (
    date_in_text,
    dedupe_dates,
    dedupe_strings,
    numbers_in_text,
    ungrounded_amounts,
)
from app.domain.schema import Amount, DateItem
from app.services import chunking


def test_numbers_in_polish_and_english_formats() -> None:
    text = (
        "wynagrodzenie 184 500,00 zł, kapitał 2 500 000,00 zł, licencje 2 150 EUR, "
        "hosting 890 USD, kwota 12,300.00 USD, 4,2 mln zł, 68 080,50"
    )
    found = numbers_in_text(text)
    for value in (184500.0, 2500000.0, 2150.0, 890.0, 12300.0, 4.2, 4200000.0, 68080.5):
        assert value in found, value


def test_percent_does_not_ground_an_amount() -> None:
    assert 100.0 not in numbers_in_text("Rabat 100% opłaty abonamentowej.")
    assert 99.82 not in numbers_in_text("Dostępność 99,82 %")


def test_metres_are_not_millions() -> None:
    found = numbers_in_text("Kabel ma 5 m długości.")
    assert 5_000_000.0 not in found
    assert 5.0 in found


def test_english_million_still_grounds() -> None:
    assert 3_000_000.0 in numbers_in_text("a fee of 3 million EUR")


def test_number_broken_across_lines() -> None:
    found = numbers_in_text("abonament (295\n200,00 zł za 24 miesiące)")
    assert 295200.0 in found


def test_numbers_glued_from_adjacent_lines_still_match() -> None:
    found = numbers_in_text("Strona 1 z 12\n184 500,00 zł")
    assert 184500.0 in found
    assert 12.0 in found


def test_dates_are_not_mistaken_for_big_numbers() -> None:
    found = numbers_in_text("zawarta 12.03.2026 r.")
    assert 12032026.0 not in found


def test_ungrounded_amounts() -> None:
    amounts = [
        Amount(value=184500, currency="PLN", context="netto"),
        Amount(value=1, currency="PLN", context="wartość umowy"),
    ]
    missing = ungrounded_amounts(amounts, "Kwota 184 500,00 zł netto.")
    assert [a.value for a in missing] == [1]


def test_dedupe() -> None:
    assert dedupe_strings(["Anna  Kowalczyk", "anna kowalczyk", "Marek"]) == [
        "Anna Kowalczyk",
        "Marek",
    ]
    dates = dedupe_dates(
        [
            DateItem(date="2026-10-12", context="Go-live"),
            DateItem(date="2026-04-01", context="start"),
            DateItem(date="2026-10-12", context="go-live"),
        ]
    )
    assert [d.date for d in dates] == ["2026-04-01", "2026-10-12"]


def test_date_limit_keeps_model_order_before_sorting() -> None:
    dates = [DateItem(date="2028-03-31", context="koniec umowy")] + [
        DateItem(date=f"2025-01-{day:02d}", context=f"drobna data {day}") for day in range(1, 30)
    ]
    kept = dedupe_dates(dates, limit=25)
    assert len(kept) == 25
    assert kept[-1].date == "2028-03-31"  # najważniejsza (pierwsza od modelu) zostaje
    assert [d.date for d in kept] == sorted(d.date for d in kept)


@pytest.mark.parametrize(
    ("iso", "text", "found"),
    [
        ("2026-03-12", "zawarta w Gdańsku w dniu 12.03.2026 r.", True),
        ("2026-04-01", "od 1 kwietnia 2026 r. do 31 marca 2028 r.", True),
        ("2028-03-31", "od 1 kwietnia 2026 r. do 31 marca 2028 r.", True),
        ("2026-04-01", "Start 01.04.2026", True),
        ("2026-03-12", "signed on March 12, 2026", True),
        ("2026-03-12", "signed on 12th March 2026", True),
        ("2026-03-12", "data: 2026-03-12", True),
        ("2025-09-01", "Dostępność we wrześniu 2025: 99,82%", False),
        ("2026-01-01", "budżet za 2026 r.", False),
        ("2026-04-01", "termin 11.04.2026", False),  # 1.04 nie może pasować do 11.04
        ("2026-03-12", "zawarta 12\nmarca  2026", True),
        # Format USA miesiąc/dzień/rok — wcześniej po cichu usuwany z listy dat.
        ("2026-03-04", "Invoice date: 03/04/2026 (MM/DD/YYYY)", True),
        ("2026-12-31", "Due 12/31/2026", True),
        ("2026-03-12", "signed on Mar 12, 2026", True),
        ("2026-03-12", "signed on 12 Mar 2026", True),
        # Kolejność miesiąc-pierwszy tylko z ukośnikiem: polska data z kropkami „03.04.2026"
        # to 3 kwietnia i nie może potwierdzić zamienionego przez model 4 marca.
        ("2026-03-04", "zawarta 03.04.2026 r.", False),
    ],
)
def test_date_in_text(iso: str, text: str, found: bool) -> None:
    assert date_in_text(iso, text) is found


def _pages(n: int, size: int) -> list[PageText]:
    return [PageText(i, "x" * size, "text") for i in range(1, n + 1)]


def test_chunks_respect_limit_and_page_boundaries() -> None:
    chunks = chunking.split_into_chunks(_pages(10, 900), 2000)
    assert all(len(c) <= 2000 for c in chunks)
    assert len(chunks) == 5
    assert chunks[0].startswith("[[STRONA 1]]")


def test_oversized_page_is_split() -> None:
    page = PageText(1, "\n\n".join(["y" * 300] * 20), "ocr")
    chunks = chunking.split_into_chunks([page], 1000)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    assert chunks[0].startswith("[[STRONA 1 — OCR]]")


def test_truncate() -> None:
    kept, truncated = chunking.truncate_pages(_pages(5, 1000), 2600)
    assert truncated
    assert len(chunking.build_text(kept)) <= 2600
    kept, truncated = chunking.truncate_pages(_pages(2, 100), 2600)
    assert not truncated
    assert len(kept) == 2
