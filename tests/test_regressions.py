from decimal import Decimal

import pymupdf
import pytest
from fastapi.testclient import TestClient

from agent_engine import run_policy_agent
from app import DraftRequest, app
from pdf_engine import TEMPLATES_META, format_tutar, generate_policy_pdf


@pytest.mark.parametrize(
    ("value", "formatted", "words"),
    [
        ("2500000", "2.500.000,00 TL", "İki Milyon Beş Yüz Bin Türk Lirası"),
        ("2.500.000,50", "2.500.000,50 TL", "İki Milyon Beş Yüz Bin Türk Lirası Elli Kuruş"),
        ("2500000.50", "2.500.000,50 TL", "İki Milyon Beş Yüz Bin Türk Lirası Elli Kuruş"),
        ("1.234,56 TL", "1.234,56 TL", "Bin İki Yüz Otuz Dört Türk Lirası Elli Altı Kuruş"),
        ("0,01", "0,01 TL", "Sıfır Türk Lirası Bir Kuruş"),
        ("1000", "1.000,00 TL", "Bin Türk Lirası"),
    ],
)
def test_amount_keeps_kurus(value, formatted, words):
    assert format_tutar(value) == (formatted, words)


@pytest.mark.parametrize("value", ["-500", "abc", "12.34.56", "1,234", "NaN", "1e6"])
def test_invalid_amount_is_rejected(value):
    with pytest.raises(ValueError):
        format_tutar(value)


@pytest.mark.parametrize(
    "prompt",
    ["21076 parsel için taslak oluştur", "poliçe no HE123456", "VKN 1234567890", "29/11/2026 tarihinde düzenle"],
)
def test_agent_does_not_treat_identifiers_as_money(monkeypatch, prompt):
    monkeypatch.setenv("AGENT_OFFLINE_ONLY", "1")
    result = run_policy_agent(prompt, DraftRequest().model_dump())
    assert "tutar" not in result["updates"]
    assert "prim" not in result["updates"]


def test_agent_preserves_full_company_and_rate(monkeypatch):
    monkeypatch.setenv("AGENT_OFFLINE_ONLY", "1")
    result = run_policy_agent(
        "Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890",
        DraftRequest().model_dump(),
    )["updates"]
    assert result["template_id"] == "ray_sigorta"
    assert result["yuklenici"] == "ABC İNŞAAT LTD. ŞTİ."
    assert result["oran"] == "4"
    assert Decimal(result["prim"]) == Decimal("180000")


def test_agent_matches_template_as_a_word(monkeypatch):
    monkeypatch.setenv("AGENT_OFFLINE_ONLY", "1")
    result = run_policy_agent("Oraya gönderilecek poliçe no: ABC1234", DraftRequest().model_dump())
    assert "template_id" not in result["updates"]


@pytest.mark.parametrize("template_id", TEMPLATES_META)
def test_all_templates_generate_with_turkish_fonts(template_id):
    data = DraftRequest(template_id=template_id).model_dump()
    content = generate_policy_pdf(data)
    assert content.startswith(b"%PDF-")
    expected_pages = 9 if template_id == "euler_hermes_kefalet" else TEMPLATES_META[template_id]["pages"]
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        assert len(doc) == expected_pages
        assert data["police_no"] in doc[0].get_text()
        assert "TASLAK" in doc[0].get_text()


def test_invalid_api_amount_is_not_silently_zero():
    with TestClient(app) as client:
        response = client.get("/api/format-tutar", params={"tutar": "abc"})
    assert response.status_code == 422


def test_bad_date_is_rejected_before_pdf_generation():
    with TestClient(app) as client:
        response = client.post("/api/preview", json={"duzenleme_tarihi": "31/02/2026"})
    assert response.status_code == 422
