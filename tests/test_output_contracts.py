from decimal import Decimal
from urllib.parse import unquote

import pymupdf
import pytest
from fastapi.testclient import TestClient

import app as app_module
from money import parse_money
from pdf_engine import _redact_zones


@pytest.mark.parametrize("number", [Decimal("1.234"), Decimal("NaN"), Decimal("Infinity"), Decimal("-1"), 1.234])
def test_numeric_objects_are_not_parsed_as_turkish_thousands(number):
    with pytest.raises(ValueError):
        parse_money(number)


def test_decimal_amount_is_not_interpreted_as_grouped_text():
    assert parse_money(Decimal("1E+3")) == Decimal("1000.00")
    assert parse_money(Decimal("1.2300")) == Decimal("1.23")


@pytest.mark.parametrize("redact_images", [False, True])
def test_redaction_mode_preserves_background_or_removes_scan_pixels(redact_images):
    with pymupdf.open() as doc:
        page = doc.new_page(width=100, height=100)
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
        image.clear_with(0)
        page.insert_image(page.rect, pixmap=image)
        _redact_zones(page, [(30, 30, 70, 70)], redact_images=redact_images)
        serialized = doc.tobytes(garbage=4, deflate=True)
    with pymupdf.open(stream=serialized, filetype="pdf") as clean:
        image_xref = clean[0].get_images()[0][0]
        actual_image = pymupdf.Pixmap(clean, image_xref)
        assert actual_image.pixel(50, 50)[:3] == ((255, 255, 255) if redact_images else (0, 0, 0))
        assert actual_image.pixel(5, 5)[:3] == (0, 0, 0)


def test_download_supports_turkish_policy_number():
    with TestClient(app_module.app) as client:
        response = client.post("/api/download", json={"template_id": "euler_hermes_bina", "police_no": "ÇĞİÖŞÜ-42"})
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    header = response.headers["content-disposition"]
    assert "filename*=UTF-8''" in header
    assert "ÇĞİÖŞÜ-42.pdf" in unquote(header)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"] == "application/pdf"


def test_engine_failure_does_not_expose_internal_paths(monkeypatch):
    def fail(_):
        raise RuntimeError("INTERNAL_DETAILS /private/example/font.ttf")
    monkeypatch.setattr(app_module, "generate_policy_pdf", fail)
    with TestClient(app_module.app) as client:
        response = client.post("/api/preview", json={})
    assert response.status_code == 500
    assert "INTERNAL_DETAILS" not in response.text
    assert "/private/" not in response.text
    assert "sunucu günlüğünde" in response.json()["detail"]


def test_layout_error_is_reported_to_the_form(monkeypatch):
    def fail(_):
        raise ValueError("Firma unvanı alana sığmıyor.")
    monkeypatch.setattr(app_module, "generate_policy_pdf", fail)
    with TestClient(app_module.app) as client:
        response = client.post("/api/preview", json={})
    assert response.status_code == 400
    assert response.json()["detail"] == "Firma unvanı alana sığmıyor."
