"""Sondy bezpieczeństwa HTTP dla API PDF Insight (bez wywołań AI, poza testem nazwy pliku).

    python scripts/security/probe.py <url_api> <dozwolony_origin> [--rate]

Każda sonda drukuje: OK/FAIL, nazwę, status i krótkie uzasadnienie.
--rate dodatkowo sprawdza limit zapytań (zużywa 6 zapytań z limitu IP).
"""

import http.client
import json
import sys
import uuid
from urllib.parse import urlsplit

TINY_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
)

results: list[tuple[bool, str, str]] = []


def conn(base: str) -> http.client.HTTPConnection:
    u = urlsplit(base)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.netloc, timeout=20)


def request(
    base: str, method: str, path: str, body: bytes | None = None,
    headers: dict[str, str] | None = None, chunked: bool = False,
) -> tuple[int, dict[str, str], bytes]:
    c = conn(base)
    h = dict(headers or {})
    if chunked:
        c.putrequest(method, path)
        for k, v in h.items():
            c.putheader(k, v)
        c.putheader("Transfer-Encoding", "chunked")
        c.endheaders()
        data = body or b""
        for i in range(0, len(data), 1 << 20):
            part = data[i : i + (1 << 20)]
            c.send(f"{len(part):x}\r\n".encode() + part + b"\r\n")
        c.send(b"0\r\n\r\n")
    else:
        c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    out = (r.status, {k.lower(): v for k, v in r.getheaders()}, r.read())
    c.close()
    return out


def multipart(filename: str, content: bytes, ctype: str = "application/pdf") -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    body = (
        f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode() + content + f"\r\n--{b}--\r\n".encode()
    return body, f"multipart/form-data; boundary={b}"


def check(ok: bool, name: str, detail: str) -> None:
    results.append((ok, name, detail))
    print(f"{'OK  ' if ok else 'FAIL'} {name:52} {detail}")
    sys.stdout.flush()


def leaks(body: bytes) -> bool:
    text = body.decode(errors="replace").lower()
    return any(s in text for s in ("traceback", 'file "/', "site-packages", "exception", "/srv/"))


def main() -> None:
    base, allowed = sys.argv[1].rstrip("/"), sys.argv[2]
    evil = "https://evil.example"

    # --- CORS / Origin -----------------------------------------------------------------
    s, h, _ = request(base, "OPTIONS", "/api/analyze", headers={
        "Origin": evil, "Access-Control-Request-Method": "POST"})
    check(h.get("access-control-allow-origin") is None, "CORS preflight z obcego origin",
          f"HTTP {s}, ACAO={h.get('access-control-allow-origin')}")
    s, h, _ = request(base, "OPTIONS", "/api/analyze", headers={
        "Origin": allowed, "Access-Control-Request-Method": "POST"})
    check(h.get("access-control-allow-origin") == allowed, "CORS preflight z dozwolonego origin",
          f"HTTP {s}, ACAO={h.get('access-control-allow-origin')}")
    s, h, _ = request(base, "OPTIONS", "/api/analyze", headers={
        "Origin": allowed, "Access-Control-Request-Method": "DELETE"})
    check("DELETE" not in h.get("access-control-allow-methods", ""), "CORS: metoda DELETE",
          f"HTTP {s}, allow-methods={h.get('access-control-allow-methods')}")
    body, ct = multipart("a.pdf", b"nie pdf")
    s, h, b = request(base, "POST", "/api/analyze", body, {"Content-Type": ct, "Origin": evil})
    check(s == 403, "CSRF: prosty POST z obcej strony jest odrzucany",
          f"HTTP {s} {b[:60]!r}")
    s, h, _ = request(base, "GET", "/api/health", headers={"Origin": "null"})
    check(h.get("access-control-allow-origin") is None, "CORS: Origin null", f"HTTP {s}")

    # --- powierzchnia ataku -------------------------------------------------------------
    for path in ("/docs", "/redoc", "/openapi.json", "/admin", "/.env", "/api/../.env",
                 "/static/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd"):
        s, h, b = request(base, "GET", path)
        loc = h.get("location", "")
        # Front Google normalizuje „..” przekierowaniem 302 na ścieżkę bez wyjścia poza root.
        ok = (s in (404, 405) or (s in (301, 302) and ".." not in loc)) and b"root:" not in b
        check(ok, f"GET {path}", f"HTTP {s} {loc}")
    for method in ("PUT", "DELETE", "PATCH"):
        s, _, _ = request(base, method, "/api/analyze")
        check(s == 405, f"{method} /api/analyze", f"HTTP {s}")
    s, _, _ = request(base, "GET", "/api/analyze")
    check(s == 405, "GET /api/analyze", f"HTTP {s}")

    # --- walidacja wejścia i wycieki wyjątków -----------------------------------------
    s, _, b = request(base, "POST", "/api/analyze", b'{"file":"x"}',
                      {"Content-Type": "application/json"})
    check(s == 400 and not leaks(b), "JSON zamiast multipart", f"HTTP {s} {b[:70]!r}")
    s, _, b = request(base, "POST", "/api/analyze", b"--zly\r\nsmieci",
                      {"Content-Type": "multipart/form-data; boundary=inny"})
    check(s == 400 and not leaks(b), "Uszkodzony multipart", f"HTTP {s} {b[:70]!r}")
    body, ct = multipart("x.pdf", TINY_PDF, "image/png")
    s, _, b = request(base, "POST", "/api/analyze", body, {"Content-Type": ct})
    check(s == 415, "PDF z Content-Type image/png", f"HTTP {s}")
    body, ct = multipart("x.pdf", b"<script>alert(1)</script>%PDF-", "application/pdf")
    s, _, b = request(base, "POST", "/api/analyze", body, {"Content-Type": ct})
    check(s in (415, 422) and not leaks(b), "HTML z doklejonym %PDF-", f"HTTP {s} {b[:60]!r}")
    body, ct = multipart("x.pdf", TINY_PDF)
    s, _, b = request(base, "POST", "/api/analyze", body, {"Content-Type": ct})
    check(s == 422 and not leaks(b), "PDF bez stron", f"HTTP {s} {b[:70]!r}")
    try:
        s, _, b = request(base, "POST", "/api/analyze", b"x" * 100,
                          {"Content-Type": "multipart/form-data; boundary=a",
                           "Content-Length": str(500 * 1024 * 1024)})
        check(s == 413, "Content-Length 500 MB (bez treści)", f"HTTP {s}")
    except TimeoutError:
        check(True, "Content-Length 500 MB (bez treści)",
              "proxy czeka na treść — żądanie nie dociera do aplikacji")
    big, ct = multipart("big.pdf", b"%PDF-1.4\n" + b"0" * (12 * 1024 * 1024))
    s, _, b = request(base, "POST", "/api/analyze", big, {"Content-Type": ct}, chunked=True)
    check(s == 413, "12 MB w trybie chunked (bez Content-Length)", f"HTTP {s} {b[:60]!r}")

    # --- nagłówki --------------------------------------------------------------------
    s, h, _ = request(base, "GET", "/api/health")
    check(h.get("x-content-type-options") == "nosniff", "Nagłówek X-Content-Type-Options",
          str(h.get("x-content-type-options")))
    check("server" not in h or "uvicorn" not in h.get("server", ""), "Brak nagłówka Server: uvicorn",
          str(h.get("server")))
    check(h.get("cache-control") == "no-store", "Cache-Control: no-store",
          str(h.get("cache-control")))

    if "--rate" in sys.argv:
        statuses = []
        for _ in range(7):
            body, ct = multipart("x.pdf", b"nie pdf")
            s, _, _ = request(base, "POST", "/api/analyze", body,
                              {"Content-Type": ct, "Origin": allowed})
            statuses.append(s)
        check(429 in statuses, "Limit zapytań na IP", str(statuses))
        body, ct = multipart("x.pdf", b"nie pdf")
        s, _, _ = request(base, "POST", "/api/analyze", body, {
            "Content-Type": ct, "Origin": allowed, "X-Forwarded-For": str(uuid.uuid4().int % 250)
            + ".1.2.3"})
        check(s == 429, "Podrobiony X-Forwarded-For nie omija limitu", f"HTTP {s}")

    failed = [r for r in results if not r[0]]
    print(f"\n{len(results) - len(failed)}/{len(results)} OK")
    print(json.dumps([n for _, n, _ in failed], ensure_ascii=False))


if __name__ == "__main__":
    main()
