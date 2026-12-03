from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from agent_engine import _parse_amount, run_policy_agent
from app import DraftRequest, app
from money import calculate_premium, parse_money, parse_rate, sayi_yaziya


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1 234 567,89", "1234567.89"), ("1 234,56 TL", "1234.56"), ("1.234", "1234"), ("0", "0"), ("12,5", "12.5"), ("123.45 TRY", "123.45")],
)
def test_supported_money_formats(value, expected):
    assert parse_money(value) == Decimal(expected)


@pytest.mark.parametrize("value", ["", None, True, "1 2 3", "1.2.3", "-1", "∞", "1e10", "1000000000000", "١٢٣"])
def test_invalid_money_formats_are_not_guessed(value):
    with pytest.raises(ValueError):
        parse_money(value)


@pytest.mark.parametrize("value", ["-1", "100.1", "NaN", "1e2", "", "abc"])
def test_invalid_rates_are_rejected(value):
    with pytest.raises(ValueError):
        parse_rate(value)


def test_premium_uses_decimal_half_up_rounding():
    assert calculate_premium(Decimal("0.10"), Decimal("5")) == Decimal("0.01")
    assert calculate_premium(Decimal("2500000.50"), Decimal("4.25")) == Decimal("106250.02")


@pytest.mark.parametrize("number", [-1, 10**15, True, 1.1])
def test_number_words_has_bounds(number):
    with pytest.raises(ValueError):
        sayi_yaziya(number)


@pytest.mark.parametrize(("prompt", "value"), [("4,5 milyon TL", "4500000"), ("1 milyon 250 bin", "1250000"), ("teminat 500", "500"), ("125,75 TL", "125.75")])
def test_agent_amount_units(prompt, value):
    assert _parse_amount(prompt) == Decimal(value)


def test_manual_premium_is_not_reinterpreted_as_cover_amount(monkeypatch):
    monkeypatch.setenv("AGENT_OFFLINE_ONLY", "1")
    result = run_policy_agent("prim 15000 TL", DraftRequest().model_dump())["updates"]
    assert "tutar" not in result
    assert result["prim"] == "15000"
    assert result["oran"] is None


@pytest.mark.parametrize("payload", [
    {"template_id": "unknown"}, {"vkn": "123"}, {"vkn": "123456789X"},
    {"tutar": "-1"}, {"prim": "abc"}, {"oran": "101"},
    {"template_id": "euler_hermes_bina", "baslangic_tarihi": "02/12/2026", "bitis_tarihi": "01/12/2026"},
    {"yuklenici": "x" * 121},
    {"tutar_yazi": "Bir Türk Lirası"}, {"duzenleme_tarihi": "31/02/2026"},
])
def test_bad_drafts_return_validation_errors(payload):
    with TestClient(app) as client:
        response = client.post("/api/preview", json=payload)
    assert response.status_code == 422


def test_blank_draft_defaults_and_preview_succeeds():
    with TestClient(app) as client:
        defaults = client.get("/api/defaults").json()
        assert defaults["yuklenici"] == ""
        assert defaults["vkn"] == ""
        assert defaults["muhatap"] == ""
        assert defaults["tutar"] == ""
        assert defaults["ekler_dahil"] is False
        assert defaults["police_no"] == "DRAFT"
        preview = client.post("/api/preview", json=defaults)
    assert preview.status_code == 200
    assert preview.content.startswith(b"%PDF-")


def test_agent_cloudflare_primary_and_backup_fallback(monkeypatch):
    import agent_engine

    monkeypatch.delenv("AGENT_OFFLINE_ONLY", raising=False)

    calls = []

    def fake_post(url, body, headers=None, timeout=25.0):
        calls.append((url, body.get("mode")))
        return {
            "ok": True,
            "provider": "cloudflare-ai",
            "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
            "updates": {"yuklenici": "TEST YAPI A.Ş.", "vkn": "1234567890", "tutar": "10000000", "oran": "4"},
            "reply": "Alanlar dolduruldu.",
        }

    monkeypatch.setattr(agent_engine, "_http_post_json", fake_post)
    res = run_policy_agent("Test Yapı A.Ş. 10 milyon TL %4", DraftRequest().model_dump())
    assert res["provider"] == "cloudflare-ai"
    assert res["updates"]["prim"] == "400000"
    assert calls and calls[0][1] == "police_panel"

    # Primary fail -> Groq backup fallback
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    def fake_post_backup(url, body, headers=None, timeout=25.0):
        if "ai-fill" in url:
            raise OSError("cf down")
        return {"choices": [{"message": {"content": '{"updates":{"muhatap":"ANKARA BÜYÜKŞEHİR BELEDİYESİ"},"reply":"Yedek ile dolduruldu."}'}}]}

    monkeypatch.setattr(agent_engine, "_http_post_json", fake_post_backup)
    res2 = run_policy_agent("Ankara Büyükşehir Belediyesi için", DraftRequest().model_dump())
    assert res2["provider"] == "groq-backup"
    assert res2["fallback_used"] is True
    assert res2["updates"]["muhatap"] == "ANKARA BÜYÜKŞEHİR BELEDİYESİ"


def test_agent_can_repair_an_incomplete_form(monkeypatch):
    monkeypatch.setenv("AGENT_OFFLINE_ONLY", "1")
    with TestClient(app) as client:
        response = client.post("/api/agent", json={"prompt": "VKN 9876543210", "current_data": {"vkn": "", "yuklenici": "", "muhatap": ""}})
    assert response.status_code == 200
    assert response.json()["updates"]["vkn"] == "9876543210"
    assert response.json()["warnings"]


@pytest.mark.parametrize("payload", [
    {"prompt": " "}, {"prompt": "a" * 3001},
    {"prompt": "test", "current_data": {"vkn": {"value": "123"}}},
    {"prompt": "test", "current_data": {"vkn": 123}},
    {"prompt": "test", "current_data": {"unknown": "value"}},
    {"prompt": "test", "current_data": {"yuklenici": "x" * 301}},
])
def test_agent_payload_is_bounded(payload):
    with TestClient(app) as client:
        response = client.post("/api/agent", json=payload)
    assert response.status_code == 422


def test_api_reports_kurus_and_calculates_same_premium_as_agent():
    with TestClient(app) as client:
        response = client.get("/api/format-tutar", params={"tutar": "2500000,50", "oran": "4,25"})
    assert response.status_code == 200
    assert response.json()["prim"] == "106250.02"
    assert response.json()["formatted"] == "2.500.000,50 TL"
