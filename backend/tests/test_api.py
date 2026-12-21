import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.routes import safe_file_name
from app.api.security import client_ip
from app.config import Settings
from app.main import create_app
from tests.conftest import FakeGenerator, llm_payload, make_pdf

PDF = make_pdf(["Umowa serwisowa. Wynagrodzenie 12 500,00 zł netto. Płatność 01.10.2026."])
ORIGIN = "https://demo.github.io"


def _client(settings: Settings, replies: list[str | Exception] | None = None) -> TestClient:
    gen = FakeGenerator(replies if replies is not None else [json.dumps(llm_payload())] * 10)
    return TestClient(create_app(settings, lambda _: gen))


def _post(
    client: TestClient, data: bytes = PDF, name: str = "umowa.pdf", mime: str = "application/pdf"
) -> object:
    return client.post(
        "/api/analyze", files={"file": (name, data, mime)}, headers={"Origin": ORIGIN}
    )


def test_health(settings: Settings) -> None:
    assert _client(settings).get("/api/health").json() == {"status": "ok"}


def test_analyze_ok(settings: Settings) -> None:
    res = _post(_client(settings))
    assert res.status_code == 200  # type: ignore[attr-defined]
    body = res.json()  # type: ignore[attr-defined]
    assert body["document"]["fileName"] == "umowa.pdf"
    assert body["document"]["pages"] == 1
    assert body["meta"]["chunks"] == 1
    assert res.headers["access-control-allow-origin"] == ORIGIN  # type: ignore[attr-defined]
    assert res.headers["cache-control"] == "no-store"  # type: ignore[attr-defined]


def test_rejects_non_pdf_by_signature(settings: Settings) -> None:
    res = _post(_client(settings), data=b"PK\x03\x04 not a pdf", name="x.pdf")
    assert res.status_code == 415  # type: ignore[attr-defined]
    assert res.json()["error"]["code"] == "NOT_A_PDF"  # type: ignore[attr-defined]


def test_rejects_wrong_mime(settings: Settings) -> None:
    res = _post(_client(settings), mime="image/png")
    assert res.status_code == 415  # type: ignore[attr-defined]


def test_rejects_too_large(settings: Settings) -> None:
    settings.max_file_bytes = 1000
    res = _post(_client(settings), data=PDF + b"0" * 2000)
    assert res.status_code == 413  # type: ignore[attr-defined]
    body = res.json()  # type: ignore[attr-defined]
    assert body["error"]["code"] == "FILE_TOO_LARGE"
    assert body["error"]["retryable"] is False
    assert "10 MB" in body["error"]["message"]


def test_missing_file(settings: Settings) -> None:
    res = _client(settings).post("/api/analyze", headers={"Origin": ORIGIN})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "NO_FILE"


def test_cors_blocks_foreign_origin(settings: Settings) -> None:
    res = _client(settings).options(
        "/api/analyze",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in res.headers


def test_post_from_foreign_origin_is_rejected_before_processing(settings: Settings) -> None:
    gen = FakeGenerator([json.dumps(llm_payload())])
    app = create_app(settings, generator_factory=lambda _: gen)
    res = TestClient(app).post(
        "/api/analyze",
        files={"file": ("a.pdf", PDF, "application/pdf")},
        headers={"Origin": "https://evil.example"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"
    assert gen.calls == []  # limit AI nie został zużyty


def test_post_without_origin_is_allowed(settings: Settings) -> None:
    res = _client(settings).post("/api/analyze", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert res.status_code == 200


def test_cors_preflight_allowed_origin(settings: Settings) -> None:
    res = _client(settings).options(
        "/api/analyze",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == ORIGIN


def test_rate_limit(settings: Settings) -> None:
    settings.rate_limit_per_ip = "2/minute"
    client = _client(settings)
    assert _post(client).status_code == 200  # type: ignore[attr-defined]
    assert _post(client).status_code == 200  # type: ignore[attr-defined]
    res = _post(client)
    assert res.status_code == 429  # type: ignore[attr-defined]
    assert res.json()["error"]["code"] == "RATE_LIMITED"  # type: ignore[attr-defined]
    assert res.headers["retry-after"]  # type: ignore[attr-defined]
    assert res.headers["access-control-allow-origin"] == ORIGIN  # type: ignore[attr-defined]


def test_global_daily_budget(settings: Settings) -> None:
    settings.global_daily_limit = 1
    client = _client(settings)
    assert _post(client).status_code == 200  # type: ignore[attr-defined]
    assert _post(client).status_code == 429  # type: ignore[attr-defined]


def test_ai_error_is_reported_as_retryable(settings: Settings) -> None:
    res = _post(_client(settings, replies=["nope", "nope"]))
    assert res.status_code == 502  # type: ignore[attr-defined]
    assert res.json()["error"]["retryable"] is True  # type: ignore[attr-defined]


def test_unexpected_error_is_internal_with_cors(settings: Settings) -> None:
    res = _post(_client(settings, replies=[RuntimeError("boom")]))
    assert res.status_code == 500  # type: ignore[attr-defined]
    assert res.json()["error"]["code"] == "INTERNAL"  # type: ignore[attr-defined]
    assert res.headers["access-control-allow-origin"] == ORIGIN  # type: ignore[attr-defined]


def test_safe_file_name() -> None:
    assert safe_file_name("C:\\Users\\x\\umowa.pdf") == "umowa.pdf"
    assert safe_file_name("../../etc/passwd") == "passwd"
    assert safe_file_name("a\x00b.pdf") == "ab.pdf"
    assert safe_file_name(None) == "dokument.pdf"


def test_client_ip_uses_last_forwarded_entry() -> None:
    req = SimpleNamespace(headers={"x-forwarded-for": "6.6.6.6, 1.2.3.4"}, client=None)
    assert client_ip(req) == "1.2.3.4"  # type: ignore[arg-type]
