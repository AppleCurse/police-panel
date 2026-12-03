import pymupdf
import pytest

from app import DraftRequest
from pdf_engine import TEMPLATES_META, _redact_zones, _write_box, generate_policy_pdf


@pytest.fixture(scope="module")
def policy_data():
    return DraftRequest(
        yuklenici="ÇINAR ÖRNEK YAPI LTD. ŞTİ.", vkn="9876543210",
        muhatap="T.C. ÖRNEK BELEDİYESİ", muhatap_adres="Örnek Mah. Deneme Sok. No:5",
        yuklenici_adres="Deneme Mah. Çınar Sok. No:9", yuklenici_tel="0212 555 11 22",
        yuklenici_mail="deneme@example.com", vergi_dairesi="ÖRNEK VERGİ DAİRESİ",
        il="İzmir", ilce="Çeşme", ada_parsel="987 Ada 654 Parsel",
        duzenleme_tarihi="02/12/2026", baslangic_tarihi="03/12/2026",
        tutar="3.456.789,25", prim="172839,46", oran=None,
        taslak_damgasi=False,
    ).model_dump()


@pytest.fixture(scope="module")
def generated_pdfs(policy_data):
    return {name: generate_policy_pdf({**policy_data, "template_id": name}) for name in TEMPLATES_META}


@pytest.mark.parametrize("template_id", TEMPLATES_META)
def test_every_output_page_has_expected_count_and_no_widgets(generated_pdfs, template_id):
    expected_pages = 9 if template_id == "euler_hermes_kefalet" else TEMPLATES_META[template_id]["pages"]
    with pymupdf.open(stream=generated_pdfs[template_id], filetype="pdf") as doc:
        assert len(doc) == expected_pages
        for page in doc:
            assert not list(page.widgets() or [])


@pytest.mark.parametrize("template_id", TEMPLATES_META)
def test_personalized_pages_use_new_company_and_recipient(generated_pdfs, policy_data, template_id):
    with pymupdf.open(stream=generated_pdfs[template_id], filetype="pdf") as doc:
        personal_pages = {"euler_hermes_kefalet": range(5), "euler_hermes_bina": range(3), "ray_sigorta": range(4), "neova_sigorta": range(4)}[template_id]
        for index in personal_pages:
            text = " ".join(doc[index].get_text().split())
            assert policy_data["yuklenici"] in text, (template_id, index + 1)
        all_text = " ".join(" ".join(page.get_text().split()) for page in doc)
        assert policy_data["muhatap"] in all_text
        assert "3.456.789,25 TL" in all_text
        assert "172.839,46 TL" in all_text


@pytest.mark.parametrize("template_id", ["euler_hermes_kefalet", "euler_hermes_bina", "ray_sigorta"])
def test_old_customer_details_are_removed_from_text_templates(generated_pdfs, template_id):
    old_values = {
        "euler_hermes_kefalet": ["HE612599", "1010458369", "KAAN TANSU", "MALTEPE", "kaantansu@gmail.com", "12.200.000"],
        "euler_hermes_bina": ["HE353490", "4710881630", "İLBEYLİ", "KAĞITHANE BELEDİYESİ", "27.000.000"],
        "ray_sigorta": ["RAYK186547", "2130384713", "MEHMET COŞKUN", "BAYRAKLI", "850.000", "85.000", "37558"],
    }
    with pymupdf.open(stream=generated_pdfs[template_id], filetype="pdf") as doc:
        text = " ".join(page.get_text() for page in doc)
    for old_value in old_values[template_id]:
        assert old_value not in text, old_value


def test_neova_header_dates_and_id_update_on_all_pages(generated_pdfs, policy_data):
    with pymupdf.open(stream=generated_pdfs["neova_sigorta"], filetype="pdf") as doc:
        for page in doc:
            header = page.get_textbox(pymupdf.Rect(28, 74, 568, 130))
            assert "DRAFT" in header
            assert policy_data["baslangic_tarihi"] in header
            assert "MÜŞTERİ NO : —" in header
        page_three = doc[2].get_text()
        assert policy_data["vkn"] in page_three
        assert policy_data["ilce"] in page_three
        assert policy_data["duzenleme_tarihi"] in page_three


def test_euler_confirmation_and_sbm_removal(generated_pdfs):
    with pymupdf.open(stream=generated_pdfs["euler_hermes_kefalet"], filetype="pdf") as doc:
        for index in range(9):
            assert "online-sbm" not in doc[index].get_text().lower()
        assert "teyit ederiz" in doc[0].get_text()
        assert "ihale sonucunda" in doc[1].get_text().lower()


def test_table_graphics_survive_text_replacement():
    with pymupdf.open() as doc:
        page = doc.new_page(width=200, height=200)
        page.draw_line((10, 80), (190, 80), color=(0, 0, 0), width=2)
        page.insert_text((35, 74), "OLD VALUE", fontsize=12)
        _redact_zones(page, [(30, 55, 150, 90)])
        assert "OLD VALUE" not in page.get_text()
        pixmap = page.get_pixmap()
        assert pixmap.pixel(100, 80)[:3] == (0, 0, 0)


def test_overflow_is_reported_instead_of_silently_omitted():
    with pymupdf.open() as doc:
        page = doc.new_page()
        with pytest.raises(ValueError, match="alana sığmıyor"):
            _write_box(page, (20, 20, 30, 25), "Çok uzun bir unvan " * 20)


def test_bina_duration_is_derived_from_dates(policy_data):
    content = generate_policy_pdf({**policy_data, "template_id": "euler_hermes_bina", "baslangic_tarihi": "01/12/2026", "bitis_tarihi": "01/12/2027"})
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        assert "Geçerlilik Süresi: 365 gün" in doc[1].get_text()


def test_euler_reference_annexes_keep_page_count(generated_pdfs, policy_data):
    with pymupdf.open(stream=generated_pdfs["euler_hermes_kefalet"], filetype="pdf") as doc:
        assert len(doc) == 9
    full = generate_policy_pdf({**policy_data, "template_id": "euler_hermes_kefalet", "ekler_dahil": True})
    with pymupdf.open(stream=full, filetype="pdf") as doc:
        assert len(doc) == 42


def test_euler_page_fixes_and_blank_safety(generated_pdfs):
    with pymupdf.open(stream=generated_pdfs["euler_hermes_kefalet"], filetype="pdf") as doc:
        assert "Şirketinize hitaben" in doc[0].get_text()
        p2_text = doc[1].get_text()
        assert "Türk Lirası'yi" not in p2_text
        assert "tazmin talebinde bulunulmadığı takdirde" not in p2_text
        assert "iade edilinceye veya yazılı olarak ibra" in p2_text
        p6_text = doc[5].get_text()
        assert "SBLC" not in p6_text
        assert "DRAFT ÇEK" not in p6_text

    blank_pdf = generate_policy_pdf(DraftRequest(template_id="euler_hermes_kefalet", taslak_damgasi=False).model_dump())
    with pymupdf.open(stream=blank_pdf, filetype="pdf") as doc:
        assert len(doc) == 9
        all_blank = " ".join(p.get_text() for p in doc)
        for leftover in ("ADALI METAL", "0070602533", "KAAN TANSU", "ÖRNEK İNŞAAT"):
            assert leftover not in all_blank
