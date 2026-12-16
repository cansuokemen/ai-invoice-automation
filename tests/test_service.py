"""Service tests. The Claude call is replaced, so these run offline and free."""

import os
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")

import anthropic  # noqa: E402
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import service  # noqa: E402
from extract import Invoice  # noqa: E402

PDF = (ROOT / "samples" / "invoice-01.pdf").read_bytes()
GOOD = Invoice(vendor_name="ACME", vendor_tax_id="1", invoice_number="A-1", invoice_date=date(2026, 1, 2),
               currency="TRY", subtotal=100, vat_amount=20, total=120)


@pytest.fixture
def client(monkeypatch):
    calls = []

    def fake_extract(_client, data):
        calls.append(data)
        return GOOD

    monkeypatch.setattr(service, "extract", fake_extract)
    c = TestClient(service.app)
    c.calls = calls
    return c


def upload(client, data=PDF, name="a.pdf"):
    return client.post("/extract", files={"file": (name, data, "application/pdf")})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_extract_returns_fields_and_flag(client):
    r = upload(client)
    assert r.status_code == 200
    body = r.json()
    assert body["file"] == "a.pdf"
    assert body["invoice_date"] == "2026-01-02"
    assert body["total"] == 120
    assert body["needs_review"] is False and body["review_reason"] == ""
    assert client.calls == [PDF]


def test_inconsistent_total_is_flagged(client, monkeypatch):
    monkeypatch.setattr(service, "extract", lambda _c, _d: GOOD.model_copy(update={"total": 999}))
    body = upload(client).json()
    assert body["needs_review"] is True
    assert body["review_reason"] == "subtotal + vat != total"


def test_rejects_non_pdf_without_calling_model(client):
    r = upload(client, b"hello", "notes.txt")
    assert r.status_code == 415
    assert client.calls == []


def test_rejects_oversized_file(client):
    r = upload(client, b"%PDF-" + b"0" * service.MAX_BYTES)
    assert r.status_code == 413
    assert client.calls == []


def test_api_failure_is_502_not_a_fake_result(client, monkeypatch):
    def boom(_c, _d):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    monkeypatch.setattr(service, "extract", boom)
    r = upload(client)
    assert r.status_code == 502
    assert "extraction failed" in r.json()["detail"]


def test_serves_web_app(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Invoice reader" in r.text


def test_validate_uses_the_same_rules(client):
    fields = GOOD.model_dump(mode="json")
    assert client.post("/validate", json=fields).json() == {"needs_review": False, "review_reason": ""}
    fixed_wrong = {**fields, "total": 130}
    assert client.post("/validate", json=fixed_wrong).json()["review_reason"] == "subtotal + vat != total"
    missing = {**fields, "invoice_number": None}
    assert client.post("/validate", json=missing).json()["review_reason"] == "missing: invoice_number"


def test_validate_rejects_bad_types(client):
    r = client.post("/validate", json={**GOOD.model_dump(mode="json"), "invoice_date": "not a date"})
    assert r.status_code == 422


def test_serves_sample_invoices(client):
    r = client.get("/samples/invoice-01.pdf")
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF-")
