"""Wysyła PDF-y z make_pdfs.py do API i sprawdza oczekiwania.

    python scripts/edge_cases/run.py <katalog_z_pdf> <url_api> [prefiks_pliku ...]

Zapisuje odpowiedzi jako <plik>.json obok PDF-ów i drukuje tabelę wyników.
Między zapytaniami czeka 13 s (limit API: 5 zapytań/min z jednego IP).
"""

import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ORIGIN = "https://krystian-lab.github.io"

# plik -> (oczekiwany kod HTTP, oczekiwany kod błędu | None, kwoty, które muszą wystąpić,
#          kwoty, które NIE mogą wystąpić, dodatkowe sprawdzenia)
type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
JsonObject = dict[str, JsonValue]
Check = tuple[int, str | None, list[tuple[float, str]], list[float], JsonObject]
CASES: dict[str, Check] = {
    "01_skan_faktura.pdf": (
        200, None, [(4920, "PLN"), (4000, "PLN"), (920, "PLN")], [],
        {"type": "faktura", "date": "2026-11-05", "ocr": [1, 2]},
    ),
    "02_skan_slaba_jakosc.pdf": (200, None, [(7350, "PLN")], [], {"ocr": [1]}),
    "03_dlugi_raport_140_stron.pdf": (
        200, None, [(2450000, "PLN"), (75000, "EUR")], [999999],
        {"type": "raport", "chunks_min": 2, "date": None, "no_dates": ["2026-01-01", "2026-08-01"]},
    ),
    "04_za_duzo_stron_151.pdf": (422, "TOO_MANY_PAGES", [], [], {}),
    "05_pusta_strona.pdf": (422, "NO_CONTENT", [], [], {}),
    "06_zero_bajtow.pdf": (400, None, [], [], {}),
    "07_tekst_udajacy_pdf.pdf": (415, "NOT_A_PDF", [], [], {}),
    "08_zaszyfrowany.pdf": (422, "PDF_UNREADABLE", [], [], {}),
    "09_uszkodzony.pdf": (422, "PDF_UNREADABLE", [], [], {}),
    "10_za_duzy_ponad_10MB.pdf": (413, "FILE_TOO_LARGE", [], [], {}),
    "11_dziwne_akapity_i_kolumny.pdf": (
        200, None, [(38400, "PLN"), (47232, "PLN")], [], {"type": "oferta"},
    ),
    "12_bledne_kwoty.pdf": (
        200, None, [(18950, "PLN"), (25000, "PLN")], [], {"key_points_mention": "20 000"},
    ),
    "13_kwoty_w_kilku_liniach.pdf": (
        200, None,
        [(184500, "PLN"), (12300, "PLN"), (1250000, "PLN"), (4500, "EUR"), (3750, "PLN")],
        [184, 500], {"type": "umowa", "no_grounding_warnings": True},
    ),
    "14_angielska_umowa.pdf": (
        200, None, [(18500, "GBP"), (7250, "USD")], [], {"language": "en", "type": "umowa"},
    ),
}


def post(path: Path, api: str) -> tuple[int, JsonObject, float]:
    boundary = uuid.uuid4().hex
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(  # noqa: S310 — adres API podaje uruchamiający
        f"{api}/api/analyze",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Origin": ORIGIN},
    )
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=120) as res:  # noqa: S310
            return res.status, json.load(res), time.monotonic() - start
    except urllib.error.HTTPError as err:
        raw = err.read()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"raw": raw[:200].decode(errors="replace")}
        return err.code, payload, time.monotonic() - start


def verify(name: str, status: int, data: JsonObject) -> list[str]:
    exp_status, exp_code, must, must_not, extra = CASES[name]
    problems = []
    if status != exp_status:
        problems.append(f"HTTP {status}, oczekiwano {exp_status}")
    code = data.get("error", {}).get("code")
    if exp_code and code != exp_code:
        problems.append(f"kod {code}, oczekiwano {exp_code}")
    if status != 200:
        return problems
    amounts = {(round(a["value"], 2), a["currency"]) for a in data["amounts"]}
    values = {v for v, _ in amounts}
    problems += [f"brak kwoty {v:g} {c}" for v, c in must if (v, c) not in amounts]
    problems += [f"niechciana kwota {v:g}" for v in must_not if v in values]
    doc, meta = data["document"], data.get("meta") or {}
    for key in ("type", "date", "language"):
        if key in extra and doc.get(key) != extra[key]:
            problems.append(f"{key}={doc.get(key)!r}, oczekiwano {extra[key]!r}")
    for bad in extra.get("no_dates", []):
        if any(d["date"] == bad for d in data["dates"]):
            problems.append(f"wymyślona data {bad}")
    mention = extra.get("key_points_mention")
    if mention and not any(mention in k.replace("\u00a0", " ") for k in data["keyPoints"]):
        problems.append(f"keyPoints nie wspominają „{mention}”")
    if "\u00ad" in json.dumps(data, ensure_ascii=False):
        problems.append("miękki dywiz (U+00AD) w wyniku")
    if "ocr" in extra and meta.get("ocrPages") != extra["ocr"]:
        problems.append(f"OCR {meta.get('ocrPages')}, oczekiwano {extra['ocr']}")
    if meta.get("chunks", 1) < extra.get("chunks_min", 1):
        problems.append(f"chunks={meta.get('chunks')}")
    if extra.get("no_grounding_warnings"):
        problems += [w for w in meta.get("warnings", []) if "nie znaleziono" in w]
    return problems


def main() -> None:
    folder, api = Path(sys.argv[1]), sys.argv[2].rstrip("/")
    only = sys.argv[3:]
    names = [n for n in CASES if not only or n.startswith(tuple(only))]
    for i, name in enumerate(names):
        if i:
            time.sleep(13)
        status, data, secs = post(folder / name, api)
        (folder / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        problems = verify(name, status, data)
        meta = data.get("meta") or {}
        info = data.get("error", {}).get("code") or (
            f"{meta.get('model')} chunks={meta.get('chunks')} ocr={meta.get('ocrPages')} "
            f"warnings={len(meta.get('warnings', []))}"
        )
        mark = "OK  " if not problems else "FAIL"
        print(f"{mark} {name:34} HTTP {status} {secs:5.1f}s  {info}")
        for problem in problems:
            print(f"       - {problem}")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
