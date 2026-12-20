"""Generuje zestaw PDF-ów do testów brzegowych PDF Insight.

Uruchomienie (z katalogu backend, żeby mieć pymupdf i Pillow):
    .venv/Scripts/python ../scripts/edge_cases/make_pdfs.py <katalog_wyjściowy>

Każdy plik ma w CASES opis i oczekiwania sprawdzane przez run.py.
"""

import io
import json
import random
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter

FONT = "C:/Windows/Fonts/arial.ttf"
A4 = (595, 842)


def _page(doc: pymupdf.Document) -> pymupdf.Page:
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_font(fontname="arial", fontfile=FONT)
    return page


def text_page(doc: pymupdf.Document, text: str, size: float = 10.5) -> None:
    page = _page(doc)
    rest = page.insert_textbox(
        pymupdf.Rect(50, 50, A4[0] - 50, A4[1] - 50), text, fontname="arial", fontsize=size
    )
    if rest < 0:
        raise ValueError(f"tekst nie mieści się na stronie ({rest:.0f})")


def columns_page(doc: pymupdf.Document, left: str, right: str) -> None:
    page = _page(doc)
    mid = A4[0] / 2
    page.insert_textbox(pymupdf.Rect(50, 50, mid - 10, 800), left, fontname="arial", fontsize=10)
    page.insert_textbox(pymupdf.Rect(mid + 10, 50, 545, 800), right, fontname="arial", fontsize=10)


def render_text(text: str, dpi: int, size: float = 11) -> Image.Image:
    src = pymupdf.open()
    text_page(src, text, size)
    pix = src[0].get_pixmap(dpi=dpi)
    src.close()
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def image_page(doc: pymupdf.Document, img: Image.Image, fmt: str = "PNG") -> None:
    buf = io.BytesIO()
    img.save(buf, format=fmt, quality=60)
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_image(page.rect, stream=buf.getvalue())


def degrade(img: Image.Image) -> Image.Image:
    """Słaby skan: szarość, lekki obrót, rozmycie, szum."""
    rnd = random.Random(7)
    img = img.convert("L").rotate(1.8, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    px = img.load()
    w, h = img.size
    for _ in range(w * h // 40):
        x, y = rnd.randrange(w), rnd.randrange(h)
        px[x, y] = rnd.choice((0, 90, 160, 255))
    return img


# ---- treści ---------------------------------------------------------------------------------

INVOICE = """FAKTURA VAT nr FV/2026/11/0042
Data wystawienia: 05.11.2026        Data sprzedaży: 05.11.2026
Sprzedawca: Biuro Rachunkowe Lipa sp. z o.o., ul. Klonowa 3, 30-001 Kraków, NIP 6762345678
Nabywca: Piekarnia Złoty Kłos Jan Nowicki, ul. Polna 12, 32-020 Wieliczka, NIP 6831122334

Lp.  Nazwa usługi                         Netto        VAT    Brutto
1.   Prowadzenie ksiąg - październik      3 200,00 zł  23%    3 936,00 zł
2.   Obsługa kadrowo-płacowa (8 osób)       800,00 zł  23%      984,00 zł

Razem netto: 4 000,00 zł
VAT 23%: 920,00 zł
Do zapłaty: 4 920,00 zł
Słownie: cztery tysiące dziewięćset dwadzieścia złotych 00/100
Termin płatności: 19.11.2026, przelew na rachunek 12 1020 2892 0000 5502 0123 4567
Wystawiła: Maria Lipa"""

INVOICE_P2 = """Uwagi do faktury FV/2026/11/0042
Zgodnie z umową z dnia 02.01.2026 r. wynagrodzenie za obsługę kadrową naliczane jest
w wysokości 100,00 zł netto za każdego pracownika miesięcznie.
W przypadku opóźnienia w płatności naliczane będą odsetki ustawowe za opóźnienie
w transakcjach handlowych. Reklamacje prosimy zgłaszać do 26.11.2026 r."""

RECEIPT = """POTWIERDZENIE ODBIORU SPRZĘTU nr 118/2026
Dnia 14.10.2026 r. firma Serwis-Tech s.c. odebrała od klienta Hotel Pod Lipami
laptop Dell Latitude 5440 (nr seryjny 7HX2K93) w celu naprawy gwarancyjnej.
Szacunkowy koszt naprawy pogwarancyjnej: 7 350,00 zł brutto.
Przewidywany termin zwrotu: 28.10.2026 r.
Odbierający: Krzysztof Wrona      Przekazujący: Agnieszka Bielska"""

LONG_TOPICS = [
    "logistyki magazynowej", "transportu chłodniczego", "obsługi klienta", "systemów IT",
    "bezpieczeństwa pracy", "rozliczeń z przewoźnikami", "zarządzania flotą", "zakupów",
]


def long_report_pages(count: int) -> list[str]:
    rnd = random.Random(3)
    pages = []
    for n in range(1, count + 1):
        topic = LONG_TOPICS[n % len(LONG_TOPICS)]
        lines = [f"Raport roczny Grupa Transportowa Bałtyk S.A. za 2026 r. — rozdział {n}: {topic}."]
        if n == 2:
            lines.append(
                "Zarząd zatwierdził budżet inwestycyjny na 2027 r. w wysokości 2 450 000,00 zł, "
                "z czego 60% przeznaczono na wymianę floty."
            )
        if n == 70:
            lines.append(
                "W sierpniu 2026 r. spółka zapłaciła karę umowną 75 000,00 EUR na rzecz "
                "kontrahenta Nordic Cargo AB za opóźnienia dostaw w terminalu w Gdyni."
            )
        if n == 138:
            lines.append(
                "UWAGA KOŃCOWA: rezerwa na sporne roszczenie wynosi 999 999,00 USD "
                "(tylko w ostatnim rozdziale raportu)."
            )
        while sum(len(x) for x in lines) < 1450:
            lines.append(
                f"W obszarze {topic} zrealizowano {rnd.randint(3, 40)} projektów, a wskaźnik "
                f"terminowości wyniósł {rnd.randint(80, 99)},{rnd.randint(0, 9)}%. Zespół "
                f"przeanalizował {rnd.randint(100, 900)} zgłoszeń i wdrożył usprawnienia procesu."
            )
        pages.append("\n".join(lines))
    return pages


PARAGRAPHS_P1 = """OFERTA
HANDLOWA
nr 7/2026

Szanowni
Państwo,
w odpowiedzi
na zapytanie
z dnia
3 grudnia 2026 r.
przedstawiamy
ofertę na dostawę
i montaż
klimatyzacji
w biurze
przy ul.
Długiej 15
w Gdańsku.

Łączne wyna-
grodzenie za
dostawę i mon-
taż wynosi
38 400,00 zł
netto (47 232,00
zł brutto).

Oferta ważna
do 31 stycznia
2027 r."""

PARAGRAPHS_LEFT = """Zakres prac: dostawa
6 jednostek wewnętrznych
typu split, jednej jed-
nostki zewnętrznej
oraz wykonanie insta-
lacji freonowej i od-
prowadzenia skroplin."""

PARAGRAPHS_RIGHT = """Gwarancja: 36 miesię-
cy na urządzenia,
24 miesiące na mon-
taż. Termin realiza-
cji: 10 dni roboczych
od zaliczki 30%.
Kontakt: Tomasz Kruk,
Klimat-Pro sp. z o.o."""

BAD_AMOUNTS = """PROTOKÓŁ ROZLICZENIA nr 3/2026
Data: 15.12.2026 r.     Strony: Studio Graficzne Pixel sp. z o.o. oraz Fundacja Zielony Most

1. Wynagrodzenie za projekt identyfikacji wizualnej: 12.500,00 zł netto.
2. Druk materiałów: 3,200.00 EUR (faktura zagraniczna).
3. Licencja na zdjęcia: 1 2 5 0 zł.
4. Ryczałt za poprawki: 2 50O,00 zł (zgodnie z ustaleniami telefonicznymi).
5. Kaucja: 25 000 zł (słownie: dwadzieścia tysięcy złotych).
6. Korekta za opóźnienie: -500,00 zł (pomniejsza wynagrodzenie).
7. Opłata manipulacyjna: zł 99,-
8. Hosting: USD 1.234,56 rocznie.
9. Rabat: 10 % od kwoty z pkt 1.

Do zapłaty łącznie według Wykonawcy: 18 950,00 zł."""

MULTILINE_AMOUNTS = """UMOWA DZIERŻAWY nr 21/2026
zawarta 01.12.2026 r. w Poznaniu pomiędzy Gospodarstwem Rolnym Jan Kos (Wydzierżawiający)
a Agro-Serwis Wielkopolska sp. z o.o. (Dzierżawca).

§1. Czynsz roczny wynosi 184
500,00 zł netto i jest płatny do 31 marca każdego roku.
§2. Kaucja zabezpieczająca w wysokości 12 300,
00 PLN zostanie wpłacona w dniu podpisania umowy.
§3. Wartość nakładów na meliorację, które Dzierżawca może ponieść bez zgody, to 1 250 000
złotych.
§4. Ubezpieczenie maszyn: składka 4 500,00
EUR rocznie.
§5. Kara za zwłokę w zwrocie gruntów wynosi
3 750,00 zł
za każdy rozpoczęty miesiąc.
Umowa obowiązuje od 01.01.2027 r. do 31.12.2036 r."""

ENGLISH = """SERVICE AGREEMENT No. SA-2026-118
Effective date: 7 December 2026
Between: Harbor Analytics Ltd (London, UK) and Vistula Data sp. z o.o. (Warsaw, Poland).

1. Vistula Data shall provide data-engineering services for the Harbor reporting platform.
2. Fees: GBP 18,500.00 per month, plus a one-off onboarding fee of USD 7,250.00.
3. Term: 12 months from 1 January 2027 until 31 December 2027.
4. Service credits: 5% of the monthly fee for each full hour of downtime above the SLA.
Signed by: Oliver Grant (Harbor Analytics) and Ewa Lis (Vistula Data)."""


def save(doc: pymupdf.Document, path: Path, **kw: object) -> None:
    doc.save(path, garbage=3, deflate=True, **kw)
    doc.close()


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open()
    image_page(doc, render_text(INVOICE, dpi=200, size=10))
    image_page(doc, render_text(INVOICE_P2, dpi=200, size=10))
    save(doc, out / "01_skan_faktura.pdf")

    doc = pymupdf.open()
    image_page(doc, degrade(render_text(RECEIPT, dpi=110, size=11)), fmt="JPEG")
    save(doc, out / "02_skan_slaba_jakosc.pdf")

    doc = pymupdf.open()
    for text in long_report_pages(140):
        text_page(doc, text, size=9)
    save(doc, out / "03_dlugi_raport_140_stron.pdf")

    doc = pymupdf.open()
    for n in range(151):
        text_page(doc, f"Strona {n + 1} dokumentu testowego z limitem stron.")
    save(doc, out / "04_za_duzo_stron_151.pdf")

    doc = pymupdf.open()
    doc.new_page(width=A4[0], height=A4[1])
    save(doc, out / "05_pusta_strona.pdf")

    (out / "06_zero_bajtow.pdf").write_bytes(b"")
    (out / "07_tekst_udajacy_pdf.pdf").write_bytes("To nie jest PDF, tylko tekst.\n".encode())

    doc = pymupdf.open()
    text_page(doc, "Dokument poufny. Kwota: 1 000,00 zł.")
    save(
        doc,
        out / "08_zaszyfrowany.pdf",
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="tajne",
        owner_pw="wlasciciel",
    )

    doc = pymupdf.open()
    text_page(doc, MULTILINE_AMOUNTS)
    data = doc.tobytes()
    doc.close()
    (out / "09_uszkodzony.pdf").write_bytes(data[: len(data) // 3])

    noise = Image.frombytes("RGB", (2100, 2100), random.Random(1).randbytes(2100 * 2100 * 3))
    doc = pymupdf.open()
    text_page(doc, "Plik z dużym załącznikiem graficznym.")
    image_page(doc, noise)
    save(doc, out / "10_za_duzy_ponad_10MB.pdf")

    doc = pymupdf.open()
    text_page(doc, PARAGRAPHS_P1, size=12)
    columns_page(doc, PARAGRAPHS_LEFT, PARAGRAPHS_RIGHT)
    save(doc, out / "11_dziwne_akapity_i_kolumny.pdf")

    doc = pymupdf.open()
    text_page(doc, BAD_AMOUNTS)
    save(doc, out / "12_bledne_kwoty.pdf")

    doc = pymupdf.open()
    text_page(doc, MULTILINE_AMOUNTS)
    save(doc, out / "13_kwoty_w_kilku_liniach.pdf")

    doc = pymupdf.open()
    text_page(doc, ENGLISH)
    save(doc, out / "14_angielska_umowa.pdf")

    sizes = {p.name: p.stat().st_size for p in sorted(out.glob("*.pdf"))}
    print(json.dumps(sizes, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
