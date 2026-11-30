import pymupdf
import pytest
from fastapi.testclient import TestClient

from agent_engine import run_policy_agent
from app import DraftRequest, app
from pdf_engine import generate_policy_pdf


POLICY_FIELDS = {
    "euler_hermes_kefalet": [(1, (120, 128, 250, 147)), (2, (34, 110, 102, 129)), (3, (152, 108, 250, 126))],
    "euler_hermes_bina": [(1, (22, 152, 450, 178))],
    "ray_sigorta": [(0, (136, 189, 262, 204)), (1, (17, 118, 104, 134))],
    "neova_sigorta": [(page, (151, 76, 214, 90)) for page in range(9)],
}


def test_defaults_and_template_presets_use_draft():
    with TestClient(app) as client:
        assert client.get("/api/defaults").json()["police_no"] == "DRAFT"
        templates = client.get("/api/templates").json()["templates"]
    assert len(templates) == 4
    assert all(template["default_police_no"] == "DRAFT" for template in templates)


@pytest.mark.parametrize("prompt", ["Ray Sigorta", "Neova", "Euler Hermes", "Bina tamamlama"])
def test_agent_template_change_preserves_draft(prompt):
    data = DraftRequest().model_dump()
    result = run_policy_agent(prompt, data)
    assert {**data, **result["updates"]}["police_no"] == "DRAFT"


@pytest.mark.parametrize("template_id", POLICY_FIELDS)
def test_draft_is_written_in_policy_number_fields(template_id):
    data = DraftRequest(template_id=template_id, taslak_damgasi=False).model_dump()
    assert data.pop("police_no") == "DRAFT"
    # Filigran olmadan da alanın kendisinde DRAFT yazdığı doğrulanır.
    content = generate_policy_pdf(data)
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        for page_number, coordinates in POLICY_FIELDS[template_id]:
            text = doc[page_number].get_textbox(pymupdf.Rect(coordinates))
            assert "DRAFT" in text, (template_id, page_number + 1, text)
            assert not any(char.isdigit() for char in text), (template_id, page_number + 1, text)
