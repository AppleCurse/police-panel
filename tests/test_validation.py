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


def test_manual_premium_is_not_reinterpreted_as_cover_amount():
    result = run_policy_agent("prim 15000 TL", DraftRequest().model_dump())["updates"]
    assert "tutar" not in result
    assert result["prim"] == "15000"
    assert result["oran"] is None


@pytest.mark.parametrize("payload", [
    {"template_id": "unknown"}, {"vkn": "123"}, {"vkn": "123456789X"},
    {"tutar": "-1"}, {"prim": "abc"}, {"oran": "101"},
    {"template_id": "euler_hermes_bina", "baslangic_tarihi": "02/12/2026", "bitis_tarihi": "01/12/2026"},
    {"bitis_tarihi": "01/12/2027"}, {"yuklenici": ""}, {"yuklenici": "x" * 121},
    {"tutar_yazi": "Bir Türk Lirası"}, {"duzenleme_tarihi": "31/02/2026"},
])
def test_bad_drafts_return_validation_errors(payload):
    with TestClient(app) as client:
        response = client.post("/api/preview", json=payload)
    assert response.status_code == 422


def test_agent_can_repair_an_incomplete_form():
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
