import os
from datetime import date, datetime
from threading import RLock

import pymupdf

from money import format_tutar, sayi_yaziya

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
FONTS_DIR = os.path.join(BASE_DIR, "assets", "fonts")
EULER_LOGO_PATH = os.path.join(BASE_DIR, "assets", "euler_hermes_logo.png")
EDEVLET_QR_PATH = os.path.join(BASE_DIR, "assets", "edevlet_qr.png")
PDF_LOCK = RLock()

FONTS = {
    "arial": "LiberationSans-Regular.ttf",
    "arial_b": "LiberationSans-Bold.ttf",
    "times": "LiberationSerif-Regular.ttf",
    "times_b": "LiberationSerif-Bold.ttf",
    "times_i": "LiberationSerif-Italic.ttf",
    "calibri": "LiberationSans-Regular.ttf",
    "calibri_b": "LiberationSans-Bold.ttf",
    "calibri_i": "LiberationSans-Italic.ttf",
    "calibri_bi": "LiberationSans-BoldItalic.ttf",
}

TEMPLATES_META = {
    "euler_hermes_kefalet": {
        "id": "euler_hermes_kefalet",
        "name": "Euler Hermes / Allianz Trade — Kesin Kefalet Senedi (42 Sayfa Tam Paket)",
        "subtitle": "42 Sayfa (Teyit + Kefalet + Poliçe Özeti + Teminat + Genel Şartlar + Ekler)",
        "file": "euler_hermes_kefalet.pdf",
        "pages": 42,
        "allows_end_date": True,
        "note": "1–5. sayfalar formdan doldurulur; hem İhale/Alt Yüklenici hem de 6306 Yapı Ruhsatı metin formatını destekler.",
    },
    "euler_hermes_bina": {
        "id": "euler_hermes_bina",
        "name": "Euler Hermes — Bina Tamamlama Sigortası (4 Sayfa)",
        "subtitle": "4 Sayfa (Teyit + Teminat Detayı + Özel/Genel Şartlar)",
        "file": "euler_hermes_bina.pdf",
        "pages": 4,
        "allows_end_date": True,
        "note": "1–3. sayfalar formdan doldurulur; 4. sayfa genel şarttır.",
    },
    "ray_sigorta": {
        "id": "ray_sigorta",
        "name": "Ray Sigorta — Kesin Kefalet Senedi (8 Sayfa)",
        "subtitle": "8 Sayfa (Kefalet Senedi + Poliçe Özeti + Özel/Genel Şartlar)",
        "file": "ray_sigorta.pdf",
        "pages": 8,
        "allows_end_date": True,
        "note": "1–4. sayfalar formdan doldurulur; İhale/Alt Yüklenici ve 6306 formatlarını destekler.",
    },
    "neova_sigorta": {
        "id": "neova_sigorta",
        "name": "Neova Katılım Sigorta — Kefalet Taslağı (9 Sayfa)",
        "subtitle": "9 Sayfa (Poliçe Özeti + Kesin Kefalet Senedi + Genel Şartlar)",
        "file": "neova_sigorta.pdf",
        "pages": 9,
        "allows_end_date": True,
        "note": "1–4. sayfaların alanları ve dokuz sayfanın başlıkları güncellenir; İhale ve 6306 formatlarını destekler.",
    },
}


def _get_font(key: str) -> str:
    filename = FONTS.get(key)
    if not filename:
        raise RuntimeError(f"Tanımsız font: {key}")
    path = os.path.join(FONTS_DIR, filename)
    if not os.path.isfile(path):
        raise RuntimeError(f"Gerekli font dosyası bulunamadı: {filename}")
    return path


def _redact_zones(page, rects, fill=False, redact_images=False):
    for coords in rects:
        x0, y0, x1, y1 = coords
        page.add_redact_annot(pymupdf.Rect(x0, y0, x1, y1), fill=fill)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_PIXELS if redact_images else pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
    )


def _write_box(
    page,
    rect_coords,
    text: str,
    font_key: str = "arial",
    fontsize: float = 11.0,
    align: int = 0,
    color=(0, 0, 0),
):
    x0, y0, x1, y1 = rect_coords
    fontfile = _get_font(font_key)
    fontname = f"F_{font_key}"
    if not text:
        return
    fs = max(fontsize, 6.5)
    while True:
        rc = page.insert_textbox(
            pymupdf.Rect(x0, y0, x1, y1),
            text,
            fontsize=fs,
            fontname=fontname,
            fontfile=fontfile,
            color=color,
            align=align,
            lineheight=1.2,
            overlay=True,
        )
        if rc >= 0:
            return
        if fs <= 6.5:
            raise ValueError(f"{page.number + 1}. sayfada metin alana sığmıyor: {text[:60]!r}. Bu alanı kısaltın.")
        fs = max(6.5, fs - 0.5)


def _cover_and_write(
    page,
    rect_coords,
    text: str,
    font_key: str = "arial",
    fontsize: float = 11.0,
    align: int = 0,
    color=(0, 0, 0),
    fill=False,
    pad: float = 1.0,
    redact_images: bool = False,
):
    x0, y0, x1, y1 = rect_coords
    r = pymupdf.Rect(x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    page.add_redact_annot(r, fill=fill)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_PIXELS if redact_images else pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
    )
    _write_box(page, rect_coords, text, font_key, fontsize, align, color)


def _replace_fields(page, fields, redact_images=False):
    # Görsel tablo çizgileri korunur; yalnız taranmış şablonda pikseller silinir.
    _redact_zones(page, [field[0] for field in fields], redact_images=redact_images)
    for field in fields:
        _write_box(page, *field)


def _accusative_tutar(tutar_yazi: str) -> str:
    return "'u" if tutar_yazi.strip().endswith("Kuruş") else "'nı"


def _build_ihale_paragraphs(
    sigortaci_adi: str,
    yuklenici: str,
    muhatap: str,
    isin_adi: str,
    sozlesme_tarihi: str,
    noter_sozlesme: str,
    tutar_str: str,
    tutar_yazi: str,
    bitis_tarihi: str,
) -> tuple[str, str]:
    y_ad = yuklenici or "................"
    m_ad = muhatap or "................"
    isin_ifadesi = f"“{isin_adi}” işini" if isin_adi else "sözleşme konusu işi"
    if sozlesme_tarihi:
        sozlesme_ifadesi = f"{sozlesme_tarihi} tarihli sözleşme"
    elif noter_sozlesme:
        sozlesme_ifadesi = noter_sozlesme
    else:
        sozlesme_ifadesi = "akdedilen sözleşme"
    if tutar_str and tutar_yazi:
        tutar_ifadesi = f"{tutar_str} (Yalnız / {tutar_yazi}){_accusative_tutar(tutar_yazi)}"
    else:
        tutar_ifadesi = "................ TL (Yalnız / ................)'nı"
    p_main = (
        f"Şirketinizce yapılan ihale sonucunda, {isin_ifadesi} taahhüt eden yüklenici "
        f"{y_ad} ile Şirketiniz {m_ad} arasında akdedilen {sozlesme_ifadesi} hükümlerine göre "
        f"vermek zorunda olduğu kesin teminat tutarı olan {tutar_ifadesi} "
        f"{sigortaci_adi} garanti ettiğinden, {y_ad}'nin taahhüdünü ilgili sözleşme hükümlerine göre "
        f"kısmen veya tamamen yerine getirmediğini bildiren ilk yazılı talebiniz üzerine, protesto çekmeye, "
        f"hüküm ve {y_ad}'nin iznini almaya gerek kalmaksızın ve {y_ad} ile Şirketiniz arasında "
        f"ortaya çıkacak herhangi bir uyuşmazlık ve bunun akıbet ve kanuni neticeleri nazarı itibara "
        f"alınmaksızın, yukarıda yazılı tutara kadar talep edilen bir meblağı derhal ve gecikmeksizin "
        f"Şirketinize nakden ve tamamen ve talep tarihinden ödeme tarihine kadar geçen günlere ait kanuni "
        f"faiziyle birlikte ödeyeceğimizi {sigortaci_adi}'nin imza atmaya yetkili temsilcisi ve sorumlusu "
        f"sıfatıyla ve {sigortaci_adi} ad ve hesabına gayri kabili rücu olarak taahhüt ve beyan ederiz."
    )
    if bitis_tarihi == "SÜRESİZ":
        p_sure = (
            f"İşbu kefalet senedimiz Kesin ve Süresiz olup, ilgili sözleşme hükümleri çerçevesinde "
            f"tarafınıza verilen bu senedin aslı tarafımıza iade edilinceye veya yazılı olarak ibra "
            f"edilinceye kadar {sigortaci_adi} sorumluluğu yürürlükte kalacaktır."
        )
    else:
        p_sure = (
            f"İşbu kefalet senedimiz {bitis_tarihi} tarihine kadar geçerli olup, yazılı tazmin başvurunuz "
            f"{bitis_tarihi} günü mesai saati sonuna kadar elimize geçmediği takdirde, başkaca bir işleme "
            f"gerek kalmaksızın, bu kefalet senedinden doğan yükümlülüğümüz kendiliğinden sona erecektir."
        )
    return p_main, p_sure


def _build_ihale_body(
    sigortaci_adi: str,
    yuklenici: str,
    muhatap: str,
    isin_adi: str,
    sozlesme_tarihi: str,
    noter_sozlesme: str,
    tutar_str: str,
    tutar_yazi: str,
    bitis_tarihi: str,
) -> str:
    p_main, p_sure = _build_ihale_paragraphs(
        sigortaci_adi, yuklenici, muhatap, isin_adi, sozlesme_tarihi, noter_sozlesme, tutar_str, tutar_yazi, bitis_tarihi
    )
    return f"{p_main}\n\n{p_sure}"


def _build_ticari_paragraphs(
    sigortaci_adi: str,
    yuklenici: str,
    muhatap: str,
    isin_adi: str,
    sozlesme_tarihi: str,
    noter_sozlesme: str,
    tutar_str: str,
    tutar_yazi: str,
    bitis_tarihi: str,
) -> tuple[str, str]:
    y_ad = yuklenici or "................"
    m_ad = muhatap or "................"
    isin_ifadesi = f"“{isin_adi}”" if isin_adi else "ticari alım-satım / tedarik"
    if sozlesme_tarihi:
        sozlesme_ifadesi = f"{sozlesme_tarihi} tarihli sözleşme"
    elif noter_sozlesme:
        sozlesme_ifadesi = noter_sozlesme
    else:
        sozlesme_ifadesi = "ticari sözleşme"
    if tutar_str and tutar_yazi:
        tutar_ifadesi = f"{tutar_str} (Yalnız / {tutar_yazi}){_accusative_tutar(tutar_yazi)}"
    else:
        tutar_ifadesi = "................ TL (Yalnız / ................)'nı"
    p_main = (
        f"{y_ad} ile Şirketiniz {m_ad} arasında akdedilen {sozlesme_ifadesi} kapsamındaki "
        f"{isin_ifadesi} işleminden doğan ödeme ve taahhüt yükümlülüklerinin teminatı olarak vermek "
        f"zorunda olduğu {tutar_ifadesi} {sigortaci_adi} garanti ettiğinden, {y_ad}'nin "
        f"yükümlülüklerini ilgili sözleşme hükümlerine göre kısmen veya tamamen yerine getirmediğini "
        f"bildiren ilk yazılı talebiniz üzerine, protesto çekmeye, hüküm ve {y_ad}'nin iznini almaya "
        f"gerek kalmaksızın ve {y_ad} ile Şirketiniz arasında ortaya çıkacak herhangi bir uyuşmazlık ve "
        f"bunun akıbet ve kanuni neticeleri nazarı itibara alınmaksızın, yukarıda yazılı tutara kadar "
        f"talep edilen bir meblağı derhal ve gecikmeksizin Şirketinize nakden ve tamamen ve talep "
        f"tarihinden ödeme tarihine kadar geçen günlere ait kanuni faiziyle birlikte ödeyeceğimizi "
        f"{sigortaci_adi}'nin imza atmaya yetkili temsilcisi ve sorumlusu sıfatıyla ve "
        f"{sigortaci_adi} ad ve hesabına gayri kabili rücu olarak taahhüt ve beyan ederiz."
    )
    if bitis_tarihi == "SÜRESİZ":
        p_sure = (
            f"İşbu kefalet senedimiz Kesin ve Süresiz olup, ilgili sözleşme hükümleri çerçevesinde "
            f"tarafınıza verilen bu senedin aslı tarafımıza iade edilinceye veya yazılı olarak ibra "
            f"edilinceye kadar {sigortaci_adi} sorumluluğu yürürlükte kalacaktır."
        )
    else:
        p_sure = (
            f"İşbu kefalet senedimiz {bitis_tarihi} tarihine kadar geçerli olup, yazılı tazmin başvurunuz "
            f"{bitis_tarihi} günü mesai saati sonuna kadar elimize geçmediği takdirde, başkaca bir işleme "
            f"gerek kalmaksızın, bu kefalet senedinden doğan yükümlülüğümüz kendiliğinden sona erecektir."
        )
    return p_main, p_sure


def _build_ticari_body(
    sigortaci_adi: str,
    yuklenici: str,
    muhatap: str,
    isin_adi: str,
    sozlesme_tarihi: str,
    noter_sozlesme: str,
    tutar_str: str,
    tutar_yazi: str,
    bitis_tarihi: str,
) -> str:
    p_main, p_sure = _build_ticari_paragraphs(
        sigortaci_adi, yuklenici, muhatap, isin_adi, sozlesme_tarihi, noter_sozlesme, tutar_str, tutar_yazi, bitis_tarihi
    )
    return f"{p_main}\n\n{p_sure}"


def _dative_muhatap(muhatap: str) -> str:
    up = muhatap.strip().upper()
    if up.endswith(("ŞTİ.", "ŞTİ", "ŞİRKETİ")):
        return f"{muhatap}'ne"
    if up.endswith(("A.Ş.", "A.Ş")):
        return f"{muhatap}'ye"
    if up.endswith(("E", "İ", "Ö", "Ü")):
        return f"{muhatap}'ne"
    return f"{muhatap}'na"


def _ablative_muhatap(muhatap: str) -> str:
    up = muhatap.strip().upper()
    if up.endswith(("ŞTİ.", "ŞTİ", "ŞİRKETİ")):
        return f"{muhatap}'nden"
    if up.endswith(("A.Ş.", "A.Ş")):
        return f"{muhatap}'den"
    if up.endswith(("E", "İ", "Ö", "Ü")):
        return f"{muhatap}'nden"
    return f"{muhatap}'ndan"


def _add_draft_watermark(doc, tpl_id: str = "euler_hermes_kefalet"):
    navy = (0 / 255, 55 / 255, 129 / 255)
    slate = (82 / 255, 96 / 255, 113 / 255)
    rule_color = (203 / 255, 213 / 255, 225 / 255)
    badge_bg = (0.94, 0.96, 0.985)
    badge_border = (0.11, 0.24, 0.42)
    total_pages = len(doc)
    for page in doc:
        w, h = page.rect.width, page.rect.height
        if tpl_id == "euler_hermes_kefalet" and page.number >= 9:
            page.draw_line((18, h - 18), (w - 18, h - 18), color=rule_color, width=0.5, overlay=True)
            _write_box(
                page,
                (18, h - 16, w - 78, h - 3),
                "TASLAK EKİ · 19.06.2018 / 30453 (Mük.) Resmî Gazete",
                "arial",
                6.5,
                align=0,
                color=slate,
            )
            _write_box(
                page,
                (w - 78, h - 16, w - 18, h - 3),
                f"Sayfa {page.number + 1} / {total_pages}",
                "arial_b",
                6.5,
                align=2,
                color=navy,
            )
            continue
        badge_rect = (
            pymupdf.Rect(w - 168, 49, w - 24, 64)
            if tpl_id == "euler_hermes_kefalet"
            else pymupdf.Rect(w - 168, 12, w - 24, 27)
        )
        red_bg = (254 / 255, 242 / 255, 242 / 255)
        red_border = (220 / 255, 38 / 255, 38 / 255)
        red_text = (185 / 255, 28 / 255, 28 / 255)
        page.draw_rect(
            badge_rect,
            color=red_border,
            fill=red_bg,
            width=0.8,
            overlay=True,
        )
        _write_box(
            page,
            (badge_rect.x0 + 2, badge_rect.y0 + 3, badge_rect.x1 - 2, badge_rect.y1 - 1),
            "ÖDEME BEKLENİYOR · TASLAK",
            "arial_b",
            7.0,
            align=1,
            color=red_text,
        )
        if tpl_id == "euler_hermes_kefalet":
            _write_box(
                page,
                (24, h - 29, w - 24, h - 16),
                "İşbu doküman ön bilgilendirme amaçlı taslak metindir; kesin hüküm yalnızca sigorta şirketinin e-imzalı asıl senedi ile doğar.",
                "arial",
                6.6,
                align=1,
                color=slate,
            )


def _fix_euler_hermes_branding(doc, total_pages: int = 9):
    logo_exists = os.path.isfile(EULER_LOGO_PATH)
    navy = (0 / 255, 55 / 255, 129 / 255)
    euler_blue = (44 / 255, 114 / 255, 183 / 255)
    rule_color = (203 / 255, 213 / 255, 225 / 255)
    slate = (82 / 255, 96 / 255, 113 / 255)

    keep_xrefs = {img[0] for p in list(doc)[9:] for img in p.get_images(full=True)}
    clear_xrefs = {
        img[0]
        for p in list(doc)[:9]
        for img in p.get_images(full=True)
        if img[0] not in keep_xrefs
    }
    for xref in clear_xrefs:
        doc.update_object(xref, "<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] >>")
        doc.update_stream(xref, b"")

    for page in list(doc)[:9]:
        # Alttaki Online SBM / KEP doğrulama satırlarını ve çerçevesini kaldır.
        page.add_redact_annot(pymupdf.Rect(70, 730, 535, 832), fill=(1, 1, 1))
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )
        # Eski kırık OCR logo metnini ("■ EULER HERMES") temizle.
        page.add_redact_annot(pymupdf.Rect(15, 0, 165, 62), fill=(1, 1, 1))
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        )

        w, h = page.rect.width, page.rect.height
        # Üst kurumsal antet bandı (Allianz Trade / Euler Hermes çift katmanlı)
        page.draw_rect(pymupdf.Rect(0, 0, w, 5), color=None, fill=navy, overlay=True)
        page.draw_rect(pymupdf.Rect(0, 5, 185, 8), color=None, fill=euler_blue, overlay=True)
        if logo_exists:
            page.insert_image(
                pymupdf.Rect(24, 17, 146, 62),
                filename=EULER_LOGO_PATH,
                keep_proportion=True,
                overlay=True,
            )
        _write_box(
            page,
            (320, 17, w - 24, 31),
            "EULER HERMES SİGORTA A.Ş.",
            "arial_b",
            8.5,
            align=2,
            color=navy,
        )
        _write_box(
            page,
            (320, 31, w - 24, 44),
            "Allianz Trade  ·  Kurumsal Kefalet Sigortaları",
            "arial",
            7.5,
            align=2,
            color=slate,
        )
        page.draw_line((24, 71), (w - 24, 71), color=rule_color, width=0.7, overlay=True)
        if page.number in (0, 1) and os.path.isfile(EDEVLET_QR_PATH):
            page.insert_image(
                pymupdf.Rect(w - 114, 76, w - 24, 166),
                filename=EDEVLET_QR_PATH,
                keep_proportion=True,
                overlay=True,
            )

        # Alt kurumsal bilgi satırı ve sayfa numarası
        page.draw_line((24, 772), (w - 24, 772), color=rule_color, width=0.7, overlay=True)
        _write_box(
            page,
            (24, 777, w - 24, 790),
            "EULER HERMES SİGORTA A.Ş.  |  Esentepe Mah. Büyükdere Cad. K-7 / 100 Şişli / İstanbul  |  Büyük Mükellefler V.D.: 3810422958",
            "arial",
            7.0,
            align=0,
            color=slate,
        )
        _write_box(
            page,
            (24, 790, 440, 803),
            "Müşteri Hizmetleri: 0850 303 06 87  |  KEP: eulerhermessigorta@hs01.kep.tr",
            "arial",
            7.0,
            align=0,
            color=slate,
        )
        _write_box(
            page,
            (450, 790, w - 24, 803),
            f"Sayfa {page.number + 1} / {total_pages}",
            "arial_b",
            7.0,
            align=2,
            color=navy,
        )
        page.draw_rect(pymupdf.Rect(w - 185, h - 8, w, h - 5), color=None, fill=euler_blue, overlay=True)
        page.draw_rect(pymupdf.Rect(0, h - 5, w, h), color=None, fill=navy, overlay=True)


def generate_policy_pdf(data: dict) -> bytes:
    tpl_id = data.get("template_id", "euler_hermes_kefalet")
    meta = TEMPLATES_META.get(tpl_id)
    if not meta:
        raise ValueError(f"Bilinmeyen şablon: {tpl_id}")

    # PyMuPDF aynı süreçte eşzamanlı iş parçacıklarından çağrılmamalıdır.
    with PDF_LOCK:
        src_path = os.path.join(TEMPLATES_DIR, meta["file"])
        with pymupdf.open(src_path) as source, pymupdf.open() as doc:
            if len(source) != meta["pages"]:
                raise RuntimeError("Şablon sayfa sayısı beklenen değerle uyuşmuyor.")
            doc.insert_pdf(source)
            ekler_dahil = bool(data.get("ekler_dahil", False))
            mevzuat_eki = bool(data.get("mevzuat_eki", False))
            if tpl_id == "euler_hermes_kefalet":
                if ekler_dahil:
                    total_pages = len(doc)
                elif mevzuat_eki:
                    total_pages = 26
                else:
                    total_pages = 9
            else:
                total_pages = len(doc)
            if tpl_id == "euler_hermes_kefalet":
                _fix_euler_hermes_branding(doc, total_pages=total_pages)
            _fill_policy(doc, data, tpl_id)
            if tpl_id == "euler_hermes_kefalet" and not ekler_dahil:
                if mevzuat_eki and len(doc) > 25:
                    doc.delete_pages(9, 24)
                elif len(doc) > 9:
                    doc.delete_pages(9, len(doc) - 1)
            if data.get("taslak_damgasi", True):
                _add_draft_watermark(doc, tpl_id=tpl_id)
            doc.subset_fonts()
            return doc.tobytes(garbage=4, deflate=True)


def _draw_table_cell(
    page,
    rect_coords,
    text: str,
    font_key: str = "calibri",
    fontsize: float = 8.4,
    align: int = 0,
    color=(0.08, 0.11, 0.16),
    fill=None,
    border=(203 / 255, 213 / 255, 225 / 255),
    border_width: float = 0.5,
    pad_x: float = 5.0,
    pad_y: float = 2.0,
):
    rect = pymupdf.Rect(rect_coords)
    page.draw_rect(rect, color=border, fill=fill, width=border_width, overlay=True)
    if text:
        _write_box(
            page,
            (rect.x0 + pad_x, rect.y0 + pad_y, rect.x1 - pad_x, rect.y1 - pad_y),
            text,
            font_key,
            fontsize,
            align=align,
            color=color,
        )


def _draw_signature_block(page, x0: float, x1: float, y_line: float, navy, slate, rule_color):
    page.draw_line((x0, y_line), (x1, y_line), color=rule_color, width=0.6, overlay=True)
    _write_box(page, (x0, y_line + 6, x1, y_line + 23), "EULER HERMES SİGORTA A.Ş.", "times_b", 11.5, align=1, color=navy)
    _write_box(
        page,
        (x0, y_line + 24, x1, y_line + 40),
        "Yetkili Temsilciler · E-İmza ile Onaylanacaktır",
        "calibri",
        8.2,
        align=1,
        color=slate,
    )


def _measure_text_height(text: str, max_width: float, font_key: str, fontsize: float, lineheight: float = 1.2) -> float:
    font_obj = pymupdf.Font(fontfile=_get_font(font_key))
    total_lines = 0
    for para in text.split("\n"):
        if not para.strip():
            total_lines += 1
            continue
        words = para.split(" ")
        line = ""
        lines_in_para = 1
        for word in words:
            candidate = f"{line} {word}".strip() if line else word
            if font_obj.text_length(candidate, fontsize=fontsize) <= max_width - 1.0:
                line = candidate
            else:
                lines_in_para += 1
                line = word
        total_lines += lines_in_para
    return total_lines * fontsize * lineheight + 3.0


def _render_clause_blocks(page, blocks, navy, x0: float = 24.0, x1: float = 571.0, y_start: float = 90.0, y_max: float = 758.0) -> float:
    y = y_start
    ink = (0.12, 0.14, 0.18)
    styles = {
        "section": ("calibri_b", 9.6, navy, 6.0, 2.5),
        "heading": ("calibri_b", 8.8, navy, 4.0, 1.5),
        "body": ("calibri", 8.5, ink, 0.0, 2.5),
    }
    width = x1 - x0
    for kind, text in blocks:
        font_key, size, color, gap_before, gap_after = styles[kind]
        if y > y_start:
            y += gap_before
        height = _measure_text_height(text, width, font_key, size)
        if y + height > y_max:
            raise ValueError(f"{page.number + 1}. sayfada metin taşması oluştu: {text[:50]!r}")
        _write_box(page, (x0, y, x1, y + height), text, font_key, size, align=0, color=color)
        y += height + gap_after
    return y


def _fill_policy(doc, data, tpl_id):
    metin_turu = (data.get("metin_turu") or "ihale").strip()
    isin_adi = str(data.get("isin_adi") or "").strip()
    sozlesme_tarihi = str(data.get("sozlesme_tarihi") or "").strip()
    police_no = (data.get("police_no") or "DRAFT").strip()
    duzenleme_tarihi = (data.get("duzenleme_tarihi") or date.today().strftime("%d/%m/%Y")).strip()
    baslangic_tarihi = (data.get("baslangic_tarihi") or duzenleme_tarihi).strip()
    bitis_tarihi = (data.get("bitis_tarihi") or "SÜRESİZ").strip()
    if bitis_tarihi == "SÜRESİZ":
        gecerlilik = "SÜRESİZ"
    else:
        days = (datetime.strptime(bitis_tarihi, "%d/%m/%Y") - datetime.strptime(baslangic_tarihi, "%d/%m/%Y")).days
        if days < 0:
            raise ValueError("Bitiş tarihi başlangıç tarihinden önce olamaz.")
        gecerlilik = f"{days} gün"
    duzenleme_yeri = str(data.get("duzenleme_yeri") or "").strip()
    yuklenici = str(data.get("yuklenici") or "").strip()
    vkn = str(data.get("vkn") or "").strip()
    vergi_dairesi = str(data.get("vergi_dairesi") or "").strip()
    yuklenici_adres = str(data.get("yuklenici_adres") or "").strip()
    yuklenici_tel = str(data.get("yuklenici_tel") or "").strip()
    yuklenici_mail = str(data.get("yuklenici_mail") or "").strip()
    muhatap = str(data.get("muhatap") or "").strip()
    muhatap_adres = str(data.get("muhatap_adres") or "").strip()
    il = str(data.get("il") or "").strip()
    ilce = str(data.get("ilce") or "").strip()
    ada_parsel = str(data.get("ada_parsel") or "").strip()
    noter_sozlesme = str(data.get("noter_sozlesme") or "").strip()
    raw_tutar = str(data.get("tutar") or "").strip()
    if raw_tutar:
        tutar_str, tutar_yazi = format_tutar(raw_tutar)
    else:
        tutar_str, tutar_yazi = "", ""
    if data.get("tutar_yazi") and raw_tutar and data["tutar_yazi"].strip().casefold() != tutar_yazi.casefold():
        raise ValueError("Yazıyla tutar, rakamsal tutarla uyuşmuyor.")
    raw_prim = str(data.get("prim") or "").strip()
    prim_str = format_tutar(raw_prim)[0] if raw_prim else ""
    oran_raw = str(data.get("oran") or "").strip()
    y_disp = yuklenici or "................"
    m_disp = muhatap or "................"
    hitap = "Şirketinize" if metin_turu in ("ihale", "ticari") else "İdarenize"
    suresiz_ad = "Kesin ve Süresiz Kefalet Senedinin" if bitis_tarihi == "SÜRESİZ" else "Kesin Kefalet Senedinin"
    tutar_clause = f"{tutar_str} (Yalnız / {tutar_yazi}) tutarındaki" if tutar_str else "................ TL tutarındaki"
    if metin_turu == "ihale":
        soz_kisa = f"{sozlesme_tarihi} tarihli sözleşme" if sozlesme_tarihi else (noter_sozlesme or "")
        if soz_kisa or isin_adi:
            konu_ozeti = f"{soz_kisa} kapsamında {isin_adi + ' ' if isin_adi else ''}kesin teminatı.".strip()
        else:
            konu_ozeti = ""
    elif metin_turu == "ticari":
        soz_kisa = f"{sozlesme_tarihi} tarihli sözleşme" if sozlesme_tarihi else (noter_sozlesme or "")
        if soz_kisa and isin_adi:
            konu_ozeti = f"{soz_kisa} kapsamında {isin_adi} ödeme teminatı."
        elif isin_adi:
            konu_ozeti = f"{isin_adi} teminatı."
        else:
            konu_ozeti = ""
    else:
        parts = [noter_sozlesme, f"{il} İli" if il else "", f"{ilce} İlçesi" if ilce else "", ada_parsel]
        joined = " ".join(p for p in parts if p)
        konu_ozeti = f"{joined} taşınmazın teminatı." if joined else ""

    if tpl_id == "euler_hermes_kefalet":
        navy = (0 / 255, 55 / 255, 129 / 255)
        euler_blue = (44 / 255, 114 / 255, 183 / 255)
        slate = (82 / 255, 96 / 255, 113 / 255)
        ink = (0.08, 0.11, 0.16)
        rule_color = (203 / 255, 213 / 255, 225 / 255)
        tint_bg = (0.955, 0.968, 0.988)
        header_bg = (0.935, 0.955, 0.985)
        white = (1.0, 1.0, 1.0)

        # Sayfa 1: Kurumsal Teyit Yazısı (hizalı antet, konu, özet kartı ve imza bloğu)
        p1 = doc[0]
        _redact_zones(p1, [
            (70, 224, 530, 295),
            (50, 333, 295, 356),
            (40, 384, 576, 462),
            (320, 610, 560, 640),
        ])
        _write_box(p1, (90, 104, 505, 128), "KEFALET SENEDİ TEYİT YAZISI", "times_b", 13.5, align=1, color=navy)
        p1.draw_rect(pymupdf.Rect(258, 131, 338, 133), color=None, fill=euler_blue, overlay=True)
        _write_box(p1, (345, 152, 553, 168), f"Düzenleme Tarihi : {duzenleme_tarihi}", "calibri", 9.5, align=2, color=slate)
        _write_box(p1, (345, 168, 553, 184), f"Poliçe / Ref. No : {police_no}", "calibri_b", 9.5, align=2, color=navy)

        _write_box(p1, (55, 218, 540, 244), muhatap, "times_b", 12, align=1, color=navy)
        _write_box(p1, (55, 246, 540, 286), muhatap_adres, "calibri", 10.2, align=1, color=slate)
        p1.draw_line((42, 302), (553, 302), color=rule_color, width=0.6, overlay=True)

        _write_box(p1, (42, 326, 88, 344), "KONU :", "calibri_b", 10.5, color=navy)
        _write_box(p1, (88, 326, 420, 344), "Kefalet Senedi Teyidi Hakkında", "calibri_b", 10.5, color=ink)
        yuklenici_label = f"'{yuklenici}'" if yuklenici else "................"
        body1 = (
            f"Müşterilerimizden {yuklenici_label} Lehine, {hitap} hitaben yazılan; "
            f"{duzenleme_tarihi} tarihli {police_no} poliçe nolu {tutar_clause} bu {suresiz_ad} "
            f"yetkili kişiler tarafından e-imza ile imzalandığını ve Euler Hermes Sigorta A.Ş. "
            f"tarafından verildiğini teyit ederiz."
        )
        p1.draw_rect(pymupdf.Rect(42, 368, 44.5, 448), color=None, fill=euler_blue, overlay=True)
        _write_box(p1, (54, 368, 553, 456), body1, "calibri", 10.6, align=0, color=ink)

        # Kurumsal 3 kolonlu özet kartı
        card_rect = pymupdf.Rect(42, 480, 553, 552)
        p1.draw_rect(card_rect, color=(0.80, 0.84, 0.89), fill=(0.97, 0.98, 0.995), width=0.6, overlay=True)
        p1.draw_rect(pymupdf.Rect(42, 480, 553, 482.5), color=None, fill=navy, overlay=True)
        p1.draw_line((296, 490), (296, 544), color=(0.85, 0.88, 0.92), width=0.5, overlay=True)
        p1.draw_line((438, 490), (438, 544), color=(0.85, 0.88, 0.92), width=0.5, overlay=True)
        _write_box(p1, (52, 490, 288, 502), "YÜKLENİCİ / SİGORTALI", "arial_b", 7.0, align=0, color=slate)
        _write_box(p1, (52, 504, 288, 546), yuklenici or "—", "arial_b", 8.5, align=0, color=navy)
        _write_box(p1, (306, 490, 430, 502), "TEMİNAT TUTARI", "arial_b", 7.0, align=0, color=slate)
        _write_box(p1, (306, 508, 430, 534), tutar_str or "—", "arial_b", 9.8, align=0, color=navy)
        _write_box(p1, (448, 490, 545, 502), "GEÇERLİLİK / VADE", "arial_b", 7.0, align=0, color=slate)
        _write_box(p1, (448, 508, 545, 534), bitis_tarihi, "arial_b", 9.5, align=0, color=navy)

        _draw_signature_block(p1, 353, 553, 608, navy, slate, rule_color)

        # Sayfa 2: Kesin Kefalet Senedi
        p2 = doc[1]
        p2_zones = [
            (130, 62, 470, 92),
            (30, 127, 265, 172),
            (90, 226, 510, 249),
            (30, 297, 578, 595) if metin_turu in ("ihale", "ticari") else (30, 297, 578, 506),
            (320, 610, 560, 640),
        ]
        _redact_zones(p2, p2_zones)
        p2_title = "KESİN VE SÜRESİZ KEFALET SENEDİ" if bitis_tarihi == "SÜRESİZ" else "KESİN KEFALET SENEDİ"
        _write_box(p2, (90, 86, 505, 110), p2_title, "times_b", 14.5, align=1, color=navy)
        p2.draw_rect(pymupdf.Rect(258, 111, 338, 113), color=None, fill=euler_blue, overlay=True)
        _write_box(p2, (38, 131, 118, 146), "Poliçe No", "calibri_b", 10.0, color=navy)
        _write_box(p2, (122, 131, 248, 146), f": {police_no}", "calibri_b", 10.0, color=ink)
        _write_box(p2, (38, 151, 118, 166), "Düzenleme Tarihi", "calibri_b", 10.0, color=navy)
        _write_box(p2, (122, 151, 248, 166), f": {duzenleme_tarihi}", "calibri", 10.0, color=ink)
        p2.draw_line((38, 182), (557, 182), color=rule_color, width=0.6, overlay=True)
        _write_box(p2, (55, 212, 540, 240), muhatap, "times_b", 12, align=1, color=navy)
        if metin_turu in ("ihale", "ticari"):
            builder = _build_ticari_paragraphs if metin_turu == "ticari" else _build_ihale_paragraphs
            p2_main, p2_sure = builder(
                "EULER HERMES SİGORTA A.Ş.",
                yuklenici,
                muhatap,
                isin_adi,
                sozlesme_tarihi,
                noter_sozlesme,
                tutar_str,
                tutar_yazi,
                bitis_tarihi,
            )
            _write_box(p2, (38, 274, 557, 492), p2_main, "calibri", 10.5, align=0, color=ink)
            _write_box(p2, (38, 502, 557, 586), p2_sure, "calibri", 10.5, align=0, color=ink)
        else:
            tutar_k_ifade = f"{tutar_str} (Yalnız / {tutar_yazi})" if tutar_str else "................ TL (Yalnız / ................)"
            body2 = (
                f"İdarenizce yapı ruhsatı düzenlenecek olan {noter_sozlesme or 'sözleşme'} ile {il or '......'} İli "
                f"{ilce or '......'} İlçesi {ada_parsel or '......'} bulunan taşınmazın müteahhidi olan "
                f"{vkn or '..........'} Vergi kimlik numaralı {y_disp}'ın 6306 sayılı Kanunun Yönetmeliği'nin "
                f"13. maddesi 9. fıkrası (b) bendi gereği vermekle yükümlü olduğu, yapı yaklaşık maliyet bedelinin "
                f"%6'sına karşılık gelen ve teminat tutarı olan {tutar_k_ifade} EULER HERMES SİGORTA A.Ş. tarafından "
                f"garanti edilmiştir. İlgili yönetmelik hükümleri çerçevesinde, teminatın gelir kaydedileceği hallerin "
                f"ortaya çıkması halinde, hüküm ve adı geçenin iznini almaya gerek kalmaksızın ve {y_disp} ile aranızda "
                f"ortaya çıkacak herhangi bir uyuşmazlık dikkate alınmaksızın, yukarıda belirtilen tutarı ilk yazılı "
                f"talebiniz üzerine derhal ve gecikmeksizin idarenize nakden ve tamamen ödeyeceğimizi, "
                f"EULER HERMES SİGORTA A.Ş. adına imza atmaya yetkili temsilci sıfatıyla taahhüt ve beyan ederiz."
            )
            _write_box(p2, (38, 274, 557, 498), body2, "calibri", 10.5, align=0, color=ink)
        _draw_signature_block(p2, 357, 557, 610, navy, slate, rule_color)

        # Sayfa 3: Poliçe Özeti (x = 24..571 simetrik vektör tablo; İSTEM acenta satırı korunur)
        p3 = doc[2]
        p3.add_redact_annot(pymupdf.Rect(10, 74, 595, 742), fill=white)
        p3.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )

        # Üst 5 kolonlu özet şeridi
        top_cols = [(24, 110), (110, 232), (232, 300), (300, 476), (476, 571)]
        top_headers = ["Poliçe No", "Poliçe Vadesi", "Yenileme No", "Düzenleme Tarihi - Yeri ve Saati", "Sigorta Süresi"]
        for (cx0, cx1), lbl in zip(top_cols, top_headers):
            _draw_table_cell(p3, (cx0, 92, cx1, 110), lbl, "calibri_b", 8.2, align=1, color=navy, fill=header_bg, border=rule_color, pad_x=3, pad_y=2)
        top_vals = [
            (police_no, "calibri_b", 9.0, navy),
            (f"{baslangic_tarihi} - {bitis_tarihi}", "calibri", 8.5, ink),
            ("0", "calibri", 8.8, ink),
            (f"{duzenleme_yeri + ' · ' if duzenleme_yeri else ''}{duzenleme_tarihi} - 10:00", "calibri", 8.5, ink),
            (bitis_tarihi, "calibri", 8.8, ink),
        ]
        for (cx0, cx1), (val, fkey, fsz, clr) in zip(top_cols, top_vals):
            _draw_table_cell(p3, (cx0, 110, cx1, 129), val, fkey, fsz, align=1, color=clr, fill=white, border=rule_color, pad_x=4, pad_y=3.2)

        # Acenta bandı (İSTEM acenta satırı korunur)
        _draw_table_cell(p3, (24, 129, 158, 146), "ACENTA UNVANI", "calibri_b", 8.2, color=navy, fill=tint_bg, border=rule_color, pad_y=1.8)
        _draw_table_cell(p3, (158, 129, 571, 146), "İSTEM SİGORTA ARACILIK HİZMETLERİ LİMİTED ŞİRKETİ", "calibri_b", 8.8, color=ink, fill=white, border=rule_color, pad_y=1.8)
        _draw_table_cell(p3, (24, 146, 158, 163), "ACENTA KODU", "calibri_b", 8.2, color=navy, fill=tint_bg, border=rule_color, pad_y=1.8)
        _draw_table_cell(p3, (158, 146, 310, 163), "—", "calibri", 8.4, color=slate, fill=white, border=rule_color, pad_y=1.8)
        _draw_table_cell(p3, (310, 146, 420, 163), "LEVHA NO", "calibri_b", 8.2, color=navy, fill=tint_bg, border=rule_color, pad_y=1.8)
        _draw_table_cell(p3, (420, 146, 571, 163), "—", "calibri", 8.4, color=slate, fill=white, border=rule_color, pad_y=1.8)

        def _p3_section_header(y_top: float, title: str) -> float:
            _draw_table_cell(p3, (24, y_top, 571, y_top + 17), title, "calibri_b", 9.0, color=navy, fill=header_bg, border=rule_color, pad_x=8, pad_y=2.0)
            p3.draw_rect(pymupdf.Rect(24, y_top, 26.5, y_top + 17), color=None, fill=navy, overlay=True)
            return y_top + 17

        def _p3_kv_rows(y_top: float, rows) -> float:
            y = y_top
            for label, value, row_h, val_font in rows:
                _draw_table_cell(p3, (24, y, 158, y + row_h), label, "calibri_b", 8.0, color=slate, fill=tint_bg, border=rule_color, pad_y=1.8)
                _draw_table_cell(p3, (158, y, 571, y + row_h), value or "—", val_font, 8.4, color=ink, fill=white, border=rule_color, pad_y=1.8)
                y += row_h
            return y

        # Bölüm 1: SİGORTA ŞİRKETİ
        y_p3 = _p3_section_header(169, "SİGORTA ŞİRKETİ")
        y_p3 = _p3_kv_rows(y_p3, [
            ("UNVANI", "EULER HERMES SİGORTA A.Ş.", 15.0, "calibri_b"),
            ("İLETİŞİM ADRESİ", "Esentepe Mah. Büyükdere Cad. K-7 / 100 Şişli / İstanbul", 15.0, "calibri"),
            ("VD - VKN", "BÜYÜK MÜKELLEFLER VERGİ DAİRESİ - 3810422958", 15.0, "calibri"),
            ("KEP", "eulerhermessigorta@hs01.kep.tr", 15.0, "calibri"),
            ("TELEFON NUMARASI", "0850 303 06 87", 15.0, "calibri"),
            ("E-POSTA ADRESİ", "—", 15.0, "calibri"),
        ])

        # Bölüm 2: SİGORTA ETTİREN / SİGORTALI
        y_p3 = _p3_section_header(y_p3 + 6, "SİGORTA ETTİREN / SİGORTALI")
        y_p3 = _p3_kv_rows(y_p3, [
            ("UNVANI", yuklenici or "—", 19.0, "calibri_b"),
            ("TELEFON NUMARASI", yuklenici_tel or "—", 15.0, "calibri"),
            ("E-POSTA ADRESİ", yuklenici_mail or "—", 15.0, "calibri"),
            ("FİRMA KEP", "—", 15.0, "calibri"),
            ("VERGİ DAİRESİ", vergi_dairesi or "—", 15.0, "calibri"),
            ("VERGİ NO", vkn or "—", 15.0, "calibri"),
            ("MUHATAP / LEHTAR", muhatap or "—", 19.0, "calibri_b"),
        ])

        # Bölüm 3: SİGORTA KONUSU RİSK BİLGİLERİ
        y_p3 = _p3_section_header(y_p3 + 6, "SİGORTA KONUSU RİSK BİLGİLERİ")
        if metin_turu == "ticari":
            risk_rows = [
                ("SÖZLEŞME / REF. NO", police_no, 15.0, "calibri"),
                ("SÖZLEŞME TARİHİ", sozlesme_tarihi or duzenleme_tarihi, 15.0, "calibri"),
                ("MUHATAP KEP ADRESİ", "—", 15.0, "calibri"),
                ("MUHATAP FİRMA", muhatap or "—", 19.0, "calibri"),
                ("İŞİN KONUSU", konu_ozeti or "—", 36.0, "calibri"),
            ]
        else:
            risk_rows = [
                ("İHALE NO", "—", 15.0, "calibri"),
                ("İHALE TARİHİ", sozlesme_tarihi or "—", 15.0, "calibri"),
                ("KURUM KEP ADRESİ", "—", 15.0, "calibri"),
                ("VERİLECEK KURUM", muhatap or "—", 19.0, "calibri"),
                ("İŞİN KONUSU", konu_ozeti or "—", 36.0, "calibri"),
            ]
        y_p3 = _p3_kv_rows(y_p3, risk_rows)

        # Bölüm 4: SİGORTA TEMİNATLARI / SİGORTA BEDELLERİ
        y_p3 = _p3_section_header(y_p3 + 6, "SİGORTA TEMİNATLARI / SİGORTA BEDELLERİ")
        _draw_table_cell(p3, (24, y_p3, 262, y_p3 + 16), "SİGORTA TEMİNATLARI", "calibri_b", 8.0, align=0, color=navy, fill=tint_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (262, y_p3, 424, y_p3 + 16), "SİGORTA BEDELİ", "calibri_b", 8.0, align=2, color=navy, fill=tint_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (424, y_p3, 571, y_p3 + 16), "NET PRİM", "calibri_b", 8.0, align=2, color=navy, fill=tint_bg, border=rule_color, pad_y=2)
        y_p3 += 16
        _draw_table_cell(p3, (24, y_p3, 262, y_p3 + 16), "KEFALET BEDELİ", "calibri_b", 8.3, align=0, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (262, y_p3, 424, y_p3 + 16), tutar_str or "—", "calibri_b", 8.5, align=2, color=navy, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (424, y_p3, 571, y_p3 + 16), prim_str or "—", "calibri_b", 8.5, align=2, color=navy, fill=white, border=rule_color, pad_y=2)
        y_p3 += 16
        _draw_table_cell(p3, (24, y_p3, 262, y_p3 + 16), "PRİM ORANI / KOŞUL", "calibri_b", 8.3, align=0, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (262, y_p3, 424, y_p3 + 16), "KESİN KEFALET", "calibri", 8.3, align=2, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (424, y_p3, 571, y_p3 + 16), f"%{oran_raw}" if oran_raw else "—", "calibri", 8.4, align=2, color=ink, fill=white, border=rule_color, pad_y=2)
        y_p3 += 16

        # Bölüm 5: PRİM ÖDEME TABLOSU
        y_p3 += 6
        _draw_table_cell(p3, (24, y_p3, 148, y_p3 + 16), "PRİM ÖDEME TABLOSU", "calibri_b", 8.0, align=1, color=navy, fill=header_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (148, y_p3, 262, y_p3 + 16), "TAKSİT ÖDEME TARİHİ", "calibri_b", 8.0, align=1, color=navy, fill=header_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (262, y_p3, 392, y_p3 + 16), "ÖDENECEK PRİM", "calibri_b", 8.0, align=2, color=navy, fill=header_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (392, y_p3, 571, y_p3 + 16), "PRİM ÖZETİ", "calibri_b", 8.0, align=1, color=navy, fill=header_bg, border=rule_color, pad_y=2)
        y_p3 += 16
        _draw_table_cell(p3, (24, y_p3, 148, y_p3 + 16), "PEŞİN", "calibri", 8.3, align=1, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (148, y_p3, 262, y_p3 + 16), duzenleme_tarihi, "calibri", 8.3, align=1, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (262, y_p3, 392, y_p3 + 16), prim_str or "—", "calibri", 8.3, align=2, color=ink, fill=white, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (392, y_p3, 482, y_p3 + 16), "NET PRİM", "calibri_b", 8.0, align=0, color=slate, fill=tint_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (482, y_p3, 571, y_p3 + 16), prim_str or "—", "calibri", 8.3, align=2, color=ink, fill=white, border=rule_color, pad_y=2)
        y_p3 += 16
        _draw_table_cell(p3, (392, y_p3, 482, y_p3 + 16), "GİDER VERGİSİ", "calibri_b", 8.0, align=0, color=slate, fill=tint_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (482, y_p3, 571, y_p3 + 16), "0,00 TL" if prim_str else "—", "calibri", 8.3, align=2, color=ink, fill=white, border=rule_color, pad_y=2)
        y_p3 += 16
        _draw_table_cell(p3, (392, y_p3, 482, y_p3 + 16), "TOPLAM PRİM", "calibri_b", 8.2, align=0, color=navy, fill=header_bg, border=rule_color, pad_y=2)
        _draw_table_cell(p3, (482, y_p3, 571, y_p3 + 16), prim_str or "—", "calibri_b", 8.4, align=2, color=navy, fill=header_bg, border=rule_color, pad_y=2)

        # Alt Taraf Bilgileri
        p3.draw_line((24, 696), (571, 696), color=rule_color, width=0.6, overlay=True)
        _write_box(p3, (24, 701, 355, 713), "SİGORTALI", "calibri_b", 8.0, align=0, color=navy)
        _write_box(p3, (24, 714, 355, 740), yuklenici or "—", "calibri", 8.5, align=0, color=ink)
        _write_box(p3, (370, 701, 571, 713), "SİGORTACI", "calibri_b", 8.0, align=2, color=navy)
        _write_box(p3, (370, 714, 571, 730), "EULER HERMES SİGORTA A.Ş.", "calibri_b", 8.8, align=2, color=navy)

        # Sayfa 4: Teminat Mektubu Detayı (bozuk ligatürler ve kayık satırlar temizlenir)
        p4 = doc[3]
        p4.add_redact_annot(pymupdf.Rect(10, 74, 595, 745), fill=white)
        p4.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )

        _write_box(p4, (24, 88, 460, 105), "TEMİNAT MEKTUBU / KEFALET POLİÇESİ DETAYI", "arial_b", 10.5, align=0, color=navy)
        _write_box(p4, (24, 110, 150, 125), "Teminat Mektubu No", "calibri_b", 10.0, align=0, color=slate)
        _write_box(p4, (153, 110, 290, 125), f": {police_no}", "calibri_b", 10.5, align=0, color=navy)
        p4.draw_line((24, 132), (571, 132), color=navy, width=1.0, overlay=True)

        # Kart 1: Sigorta Ettiren / Borçlu
        p4.draw_rect(pymupdf.Rect(24, 148, 571, 242), color=rule_color, fill=white, width=0.6, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 148, 571, 170), color=rule_color, fill=header_bg, width=0.5, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 148, 26.5, 170), color=None, fill=navy, overlay=True)
        _write_box(p4, (34, 152, 280, 167), "Sigorta Ettiren / Borçlu", "calibri_b", 9.8, align=0, color=navy)
        _write_box(p4, (330, 152, 561, 167), f"Vergi Kimlik No : {vkn or '—'}", "calibri_b", 9.5, align=2, color=navy)
        _write_box(p4, (34, 178, 561, 200), yuklenici or "—", "calibri_b", 10.2, align=0, color=ink)
        _write_box(p4, (34, 204, 561, 236), f"Adres : {yuklenici_adres or '—'}", "calibri", 9.4, align=0, color=slate)

        # Kart 2 (Sol): Vade ve Risk Konumu
        p4.draw_rect(pymupdf.Rect(24, 260, 292, 448), color=rule_color, fill=white, width=0.6, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 260, 292, 282), color=rule_color, fill=header_bg, width=0.5, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 260, 26.5, 282), color=None, fill=navy, overlay=True)
        _write_box(p4, (34, 265, 284, 279), "VADE VE RİSK KONUMU", "arial_b", 8.0, align=0, color=navy)
        il_upper = il.replace("i", "İ").replace("ı", "I").upper() if il else "—"
        left_rows = [
            ("Başlangıç Tarihi", baslangic_tarihi),
            ("Bitiş Tarihi", bitis_tarihi),
            ("Geçerlilik Süresi", gecerlilik),
            ("İl", il_upper),
            ("İlçe", ilce or "—"),
        ]
        for idx, (lbl, val) in enumerate(left_rows):
            ry = 294 + idx * 30
            _write_box(p4, (34, ry, 142, ry + 16), lbl, "calibri_b", 9.4, align=0, color=slate)
            _write_box(p4, (144, ry, 284, ry + 16), f": {val}", "calibri", 9.6, align=0, color=ink)
            if idx < len(left_rows) - 1:
                p4.draw_line((34, ry + 22), (282, ry + 22), color=(0.91, 0.93, 0.96), width=0.4, overlay=True)

        # Kart 2 (Sağ): Düzenleme ve Muhatap Bilgileri
        p4.draw_rect(pymupdf.Rect(303, 260, 571, 448), color=rule_color, fill=white, width=0.6, overlay=True)
        p4.draw_rect(pymupdf.Rect(303, 260, 571, 282), color=rule_color, fill=header_bg, width=0.5, overlay=True)
        p4.draw_rect(pymupdf.Rect(303, 260, 305.5, 282), color=None, fill=navy, overlay=True)
        _write_box(p4, (313, 265, 561, 279), "DÜZENLEME VE MUHATAP BİLGİLERİ", "arial_b", 8.0, align=0, color=navy)
        right_rows = [
            ("Düzenleme Tarihi", duzenleme_tarihi),
            ("Düzenleme Saati", "10:00"),
            ("Düzenleme Yeri", duzenleme_yeri or "—"),
        ]
        for idx, (lbl, val) in enumerate(right_rows):
            ry = 294 + idx * 30
            _write_box(p4, (313, ry, 421, ry + 16), lbl, "calibri_b", 9.4, align=0, color=slate)
            _write_box(p4, (423, ry, 561, ry + 16), f": {val}", "calibri", 9.6, align=0, color=ink)
            p4.draw_line((313, ry + 22), (561, ry + 22), color=(0.91, 0.93, 0.96), width=0.4, overlay=True)
        _write_box(p4, (313, 384, 561, 398), "Muhatap / Lehtar", "calibri_b", 9.0, align=0, color=slate)
        _write_box(p4, (313, 400, 561, 444), muhatap or "—", "calibri_b", 9.0, align=0, color=navy)

        # Kart 3: Teminat Limiti
        p4.draw_rect(pymupdf.Rect(24, 468, 571, 540), color=rule_color, fill=tint_bg, width=0.6, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 468, 27, 540), color=None, fill=navy, overlay=True)
        _write_box(p4, (38, 476, 300, 491), "TEMİNAT LİMİTİ", "arial_b", 8.0, align=0, color=navy)
        _write_box(
            p4,
            (38, 496, 558, 532),
            f"Poliçe Süresince : {tutar_str} (Yalnız / {tutar_yazi})" if tutar_str else "Poliçe Süresince : —",
            "calibri_b",
            10.0,
            align=0,
            color=navy,
        )

        # Kart 4: Prim Bilgileri
        p4.draw_rect(pymupdf.Rect(24, 560, 320, 646), color=rule_color, fill=white, width=0.6, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 560, 320, 580), color=rule_color, fill=header_bg, width=0.5, overlay=True)
        p4.draw_rect(pymupdf.Rect(24, 560, 26.5, 580), color=None, fill=navy, overlay=True)
        _write_box(p4, (34, 564, 310, 578), "PRİM BİLGİLERİ", "arial_b", 8.0, align=0, color=navy)
        _draw_table_cell(p4, (24, 580, 178, 602), "Net Prim", "calibri_b", 9.0, align=0, color=slate, fill=white, border=rule_color, pad_x=10, pad_y=3.5)
        _draw_table_cell(p4, (178, 580, 320, 602), prim_str or "—", "calibri", 9.2, align=2, color=ink, fill=white, border=rule_color, pad_x=10, pad_y=3.5)
        _draw_table_cell(p4, (24, 602, 178, 624), "BSMV / Gider Vergisi", "calibri_b", 9.0, align=0, color=slate, fill=white, border=rule_color, pad_x=10, pad_y=3.5)
        _draw_table_cell(p4, (178, 602, 320, 624), "0,00 TL" if prim_str else "—", "calibri", 9.2, align=2, color=ink, fill=white, border=rule_color, pad_x=10, pad_y=3.5)
        _draw_table_cell(p4, (24, 624, 178, 646), "Toplam Prim", "calibri_b", 9.2, align=0, color=navy, fill=tint_bg, border=rule_color, pad_x=10, pad_y=3.5)
        _draw_table_cell(p4, (178, 624, 320, 646), prim_str or "—", "calibri_b", 9.4, align=2, color=navy, fill=tint_bg, border=rule_color, pad_x=10, pad_y=3.5)

        # Alt Taraf Bilgileri
        p4.draw_line((24, 696), (571, 696), color=rule_color, width=0.6, overlay=True)
        _write_box(p4, (24, 701, 355, 713), "SİGORTALI", "calibri_b", 8.0, align=0, color=navy)
        _write_box(p4, (24, 714, 355, 740), yuklenici or "—", "calibri", 8.5, align=0, color=ink)
        _write_box(p4, (370, 701, 571, 713), "SİGORTACI", "calibri_b", 8.0, align=2, color=navy)
        _write_box(p4, (370, 714, 571, 730), "EULER HERMES SİGORTA A.Ş.", "calibri_b", 8.8, align=2, color=navy)

        # Sayfa 5: Özel Şartlar ve Temiz Genel Şartlar (x = 24..571 dengeli kenar boşluğu)
        p5 = doc[4]
        _redact_zones(p5, [(8, 102, 596, 732)], fill=(1, 1, 1))
        _write_box(p5, (24, 102, 92, 118), "MUHATAP :", "calibri_b", 9.8, color=navy)
        _write_box(p5, (92, 102, 571, 118), muhatap, "calibri_b", 9.8)
        if metin_turu == "ticari":
            m_dat = _dative_muhatap(m_disp)
            m_abl = _ablative_muhatap(m_disp)
            teminat_p5 = (
                f"TEMİNAT: {y_disp}, yukarıda belirtilen ticari alım-satım / tedarik işleminden doğan ödeme ve "
                f"teslim yükümlülüklerini sözleşme ve mevzuatta öngörülen şekilde muhataba yerine getirmemesi "
                f"veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla meydana gelecek zararların "
                f"tamamını Sigortacı EULER HERMES SİGORTA A.Ş. ekli kefalet senedi çerçevesinde ilk talepte muhataba öder."
            )
        else:
            m_dat = f"{m_disp}'na"
            m_abl = f"{m_disp}'ndan"
            teminat_p5 = (
                f"TEMİNAT: {y_disp}, yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta öngörülen şekilde "
                f"muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen yükümlülükleri yerine getirmemesi "
                f"veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla meydana gelecek zararların tamamını "
                f"Sigortacı EULER HERMES SİGORTA A.Ş. ekli kefalet senedi çerçevesinde ilk talepte muhataba öder."
            )
        _write_box(p5, (24, 124, 571, 178), teminat_p5, "calibri", 9.2, color=ink)
        _write_box(p5, (24, 186, 200, 200), "ÖZEL ŞARTLAR", "calibri_b", 9.8, color=navy)
        ozel_sartlar = (
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması "
            f"durumunda, sigorta şirketi ve/veya sigorta ettiren bunu derhal {m_dat} bildirmekle "
            f"yükümlüdür. Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {m_dat} ulaştığı "
            f"tarihten itibaren otuz günlük sürenin dolmasından sonra hüküm ifade eder. {m_dat} "
            f"bildirimde bulunulmadan yapılacak fesihler hükümsüzdür. İşbu sigorta poliçesinde {m_abl} "
            f"yazılı izin alınmadıkça değişiklik yapılamaz. Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür."
        )
        _write_box(p5, (24, 204, 571, 306), ozel_sartlar, "calibri", 9.2, color=ink)
        _write_box(
            p5,
            (24, 314, 571, 328),
            "İşbu poliçede belirtilmeyen garantiler teminat kapsamı dışındadır.",
            "calibri_i",
            8.8,
            color=slate,
        )
        p5.draw_line((24, 338), (571, 338), color=rule_color, width=0.6, overlay=True)
        _write_box(p5, (24, 348, 571, 364), "KEFALET SİGORTASI GENEL ŞARTLARI", "calibri_b", 10.2, color=navy)
        genel_p5 = (
            "A. SİGORTANIN KAPSAMI — A.1- Sigortanın Konusu\n"
            "Bu sigorta sözleşmesi ile sigortacı, borçlunun poliçede tanımlanan borç yükümlülüğünü yerine getirememesi rizikosuna karşı, bu genel şartlarda ve poliçe özel şartlarında belirtilen hüküm ve şartlar çerçevesinde, borçluya kefil olarak poliçede belirtilen muhataba teminat sağlar. Sigortacı bu sigorta sözleşmesi çerçevesinde üstlendiği yükümlülük uyarınca ilgili muhatap veya muhataplara ödeme yapar.\n\n"
            "Sigortacı, muhataba karşı borçluya doğrudan kefalet yoluyla kendisi kefil olabileceği gibi, dolaylı kefalet yoluyla banka, kredi garanti kuruluşları veya diğer finans kuruluşlarının borçlunun yükümlülüğü için muhataba karşı kefil olmalarına bağlı olarak teminat sağlayabilir. Bu sigorta anlamında \"kefalet\", borçlunun borçlarına kefil olunmasını veya bu borçlarla ilgili sair taahhütler altına girilmesini ifade eder. Borçlu, sigorta koruması elde etmek üzere bizzat kendisi sigorta yaptırabileceği gibi, bir başkası da onun lehine sigorta yaptırabilir. Başkası lehine yapılan sigortada, sigorta ettiren için öngörülen yükümlülükler borçlu için de geçerlidir.\n\n"
            "A.2- Teminat Türleri ve Tanımlar\n"
            "Aşağıdakilerle sınırlı olmamak üzere, bu sigorta kapsamında sunulan teminatların tanımları aşağıdaki gibidir:\n"
            "• Geçici / Avans Ödeme Teminatı: Bir ihale, proje ya da mal ve hizmet ticareti kapsamında avans veya ödeme alan tarafın, muhataba karşı yükümlülüklerini yerine getirmemesi ve ödemenin geri ödenmemesi riskine karşı teminat sağlar.\n"
            "• İmalat / Bakım / Onarım Teminatı: İnşaat, mühendislik ya da makine üretimi gibi iş performansının iş teslimi sonrasında değerlendirildiği hallerde, iş teslimini takiben belli bir süre sonra işçilik kusuru sonucu ortaya çıkan zararlara karşı teminat sağlar.\n"
            "• Emniyeti Suistimal Teminatı: Kefalet senedinde ismi belirtilen çalışanların hile, dolandırıcılık, zimmete para geçirme gibi eylemleri nedeniyle işverenin zarar görmesine karşı teminat sağlar.\n"
            "• Gümrük ve Mahkeme Teminatı: Vergi daireleri, gümrük idareleri ve mahkemelerin muhatap olarak yer aldığı; bir dava açılabilmesi, gümrükten malın çekilebilmesi veya gümrükleme işleminden doğan hata nedeniyle doğabilecek kamu alacağının karşılanması için sigorta ettirenden talep edilen kefalet teminatı türüdür."
        )
        _write_box(p5, (24, 368, 571, 748), genel_p5, "calibri", 8.6, color=(0.12, 0.14, 0.18))

        # Sayfalar 6-9: Genel Şartlar (x = 24..571 dengeli kenar boşluğu, yazım düzeltmeleri ve boşluksuz akış)
        for pno in (5, 6, 7, 8):
            _redact_zones(doc[pno], [(8, 84, 596, 758)], fill=white)

        p6_blocks = [
            ("heading", "A.2- Teminat Türleri ve Tanımlar (Devam)"),
            ("body", "• İhaleye Katılım (Geçici Teminat) Teminatı: Sigorta ettirenin ihalenin tamamlanması öncesinde ihaleden ayrılması, ihaleyi kazanması halinde sözleşmeyi imzalamaktan vazgeçmesi, ihale kapsamında sunması gereken teminatları sunamaması riskine karşı teminat sağlar."),
            ("body", "• Ödeme Teminatı: Tüm taşeronlara ve işçilere yapılacak ödemelerin yapılmamasına karşı teminat sağlar."),
            ("body", "• Performans Teminatı: Proje sahibinin yükümlülüklerini sözleşmede belirlenen şartlara uygun şekilde yerine getirmemesi riskine karşı teminat sağlar. Sigorta ettirenin yükümlülüğünü yerine getirememesi durumunda, sigortacı yeni bir yüklenici ile anlaşıp işin tamamlanmasını da sağlayabilir."),
            ("body", "• Sözleşme Teminatı: Borçlunun sözleşmeden kaynaklanan yükümlülükleri gerektiği şekilde yerine getirmemesine karşı teminat sağlar."),
            ("heading", "A.3- Ek Sözleşme İle Teminat Altına Alınabilecek Haller"),
            ("body", "Muhatabın mevzuat hükümlerine uymaması sebebiyle borcun yerine getirilmemesi."),
            ("heading", "A.4- Sigorta Sözleşmesinin Süresi"),
            ("body", "Aksi kararlaştırılmadıkça, sigorta, poliçede başlama ve sona erme tarihleri olarak yazılan günlerde, Türkiye saati ile öğlen 12.00'da başlar ve öğlen saat 12.00'da sona erer."),
            ("heading", "A.5- Sigorta Sözleşmesinin Sona Erdirilmesi"),
            ("body", "Sigorta ettiren, sigorta sözleşmesini herhangi bir zamanda derhal hüküm doğuracak şekilde sona erdirme hakkına sahiptir. Bu durumda sigorta ettiren, B.2. maddesinde belirtilen şartlar saklı kalmak üzere, yürürlükte olan kefalet senetlerini sigortacıya iade edeceği güne kadar tahakkuk edecek olan prim ve poliçede belirtilen her türlü ilave masrafı sigortacıya ödemekle yükümlüdür."),
            ("body", "Aşağıdaki haller dışında kalan diğer tüm hallerde, sigorta sözleşmesi, kararlaştırılan sürenin bitiminde sona erer."),
            ("body", "1) Sigortacı, devam eden sigorta sözleşmesini, muhataba karşı yükümlülükleri saklı kalmak kaydıyla, bir ay önceden yazılı ihbarda bulunmak suretiyle sona erdirebilir."),
            ("body", "2) Sigortacı, vermiş olduğu kefalete ilişkin yükümlülükleri saklı kalmak kaydıyla, aşağıdaki hallerde, sigorta sözleşmesini derhal hüküm doğuracak şekilde sona erdirebilir veya sigorta ettirenden ek güvence ya da ek prim talep edebilir:\na) Sigorta ettirenin, sigortacıya karşı yükümlülüklerini yerine getirmemesi veya sigortacıya yanlış beyanda bulunması,\nb) Sigorta ettirenin, mali durumunun sigorta sözleşmesinin yapılmasından sonra önemli ölçüde bozulmuş olduğunun tespit edilmesi,\nc) Sigorta ettirenin aşağıdaki B.7. maddesi gereğince talep edilen güvenceyi sunamaması; sigortacıya verilen güvencenin, yetersiz kalması, hükümsüz veya değersiz hale gelmesi."),
            ("section", "B. KEFALETE İLİŞKİN KOŞULLAR VE TAZMİNAT"),
            ("heading", "B.1- Beher Kefalet Senedinin Düzenlenmesinden Önce Tarafların Hak ve Yükümlülükleri"),
            ("body", "Sigortacının kefil olması aşağıdaki koşulların yerine getirilmesine bağlıdır. Sigorta ettirenin doğrudan kefalete ilişkin yükümlülükleri dolaylı kefalet için de geçerlidir. Bu kapsamda, sigorta ettiren;"),
            ("body", "a) En son yıla ait hesap özetleri ile varsa bağımsız denetim raporunu, derhal, sigortacıya sunmakla ve sigortacının talebi üzerine, konuya ilişkin gerekli açıklamaları yapmakla yükümlüdür. Ancak, yıllık hesap özetleri öngörülen tarihte tamamlanmaz ise, sigorta ettiren, talep üzerine, bir ön bilanço ile gelir tablosu sunmakla yükümlüdür. Ön bilanço ile gelir tablosunun sunulması, sigorta ettirenin yıllık hesap özetini sunma yükümlülüğünü ortadan kaldırmaz."),
        ]
        _render_clause_blocks(doc[5], p6_blocks, navy)

        p7_blocks = [
            ("body", "b) Nakdi veya gayrinakdi kredi ilişkilerini sigortacıya bildirmekle yükümlüdür.\nc) Sigortacıya bildirmeksizin üçüncü şahıslara aktifleri üzerinde teminat (ipotek, rehin, mülkiyetin teminat olarak (inançlı) nakli, taşınmaz yükümü vb.) vermemekle yükümlüdür.\nç) Teminat verilmesi kararını etkileyebilecek önemli ölçüdeki değişiklikleri sigortacıya bildirmekle yükümlüdür."),
            ("body", "Sigortacı;\na) Borçlunun faaliyetleriyle ilgili gelişmeler, stratejik değişiklikler ve borçlunun kredi değerliliği açısından önemli bulduğu konularla ilgili detaylı bilgi talep edebilir.\nb) Borçlu için bir genel kefalet limiti tahsis etmiş olsa dahi, borçlunun ilettiği müstakil kefalet teminatı taleplerini gerekçe göstererek geri çevirebilir.\nc) Borçlunun kredi değerliliğine yönelik olarak yaptığı değerlendirme neticesinde, yeni bir kefaletin verilmesi için ya da kredi değerliliğinin önemli ölçüde bozulması durumunda, mevcut kefaletin devam ettirilmesi için, borçludan bir güvence isteyebilir.\nç) Kendisine sunulan bilgi ve belgeler çerçevesinde, kefil olmayabilir."),
            ("heading", "B.2- Kefalet Senedinin Düzenlenmesinden Sonra Tarafların Hak ve Yükümlülükleri"),
            ("body", "Kefalet senedinin düzenlenmesi, iptal edilmesi ve kefalet şartlarında değişiklik yapılması hakkında aşağıdaki hükümler uygulanır:"),
            ("body", "B.1. maddesinde yer alan yükümlülüklere ilaveten sigorta ettiren;\na) İletişimde veya talimatların yerine getirilmesinde gecikme yaşanması yahut ihmal olması nedeniyle zararın meydana gelmesinin muhtemel olduğu hallerde sigortacıyı bilgilendirmekle yükümlüdür.\nb) Sözleşme şartlarının kendisi tarafından belirlenmemiş olduğu hallerde, düzenlenen kefalet senedinin içeriğini kabul eder.\nc) Sigortacının asıl kefilden dolaylı kefalet elde edilmesi için üstlendiği borçla ilgili olarak asıl kefile karşı sorumludur.\nç) Muhatabın, düzenlenen kefalet senedine ilişkin hususlar kapsamında sigortacıya bilgi vermesini kabul eder."),
            ("body", "Sigortacı;\na) Doğrudan kendisinin kefil olmadığı ve borçluya kefalet senedi düzenlemesi amacıyla başka bir sigorta şirketini veya bankayı veya finans kurumunu veya kredi garanti kuruluşlarını (asıl kefil) görevlendirdiği (dolaylı kefalet) hallerde, asıl kefilin seçiminde gerekli özeni göstermekle yükümlüdür. Sigortacı, sigorta ettirenin talimatlarına uyduğu takdirde, bu fıkrada öngörülen yükümlülüğünü tam olarak yerine getirmiş sayılması için sigorta şirketinin istemiş olduğu gerekli belgeleri eksiksiz ve tam olarak yerine getirdiği zaman sigorta ettiren veya muhatap tarafından sigorta şirketi kabul edilir.\nb) Sigorta ettiren için bir kefalet hesabı tutar ve bu hesaba, kefalet senedinin düzenlendiği tarih itibariyle doğrudan kefaletleri, asıl kefile başvuru yazısının gönderildiği tarih itibariyle de dolaylı kefaletleri dâhil eder.\nc) Doğrudan kefaletleri, Türk Kanunlarına tabi olması ve kefalet senedinin sona erme tarihine kadar tazminat talebinde bulunulmamış olması kaydıyla hesaptan siler.\nç) Yukarıda bahsedilenler dışında kalan doğrudan kefaletleri ise, aksi belirtilmedikçe, kefalet senetleri kayıtsız şartsız kendisine iade edildikten sonra hesaptan siler. Sigortacı, yargısal ihtilaflar nedeniyle muhatabın iade etmediği kefaletleri, muhataptan açık bir sorumluluktan ibra beyanı alınması kaydıyla hesaptan siler.\nd) Asıl kefilin, sigortacıyı sorumluluktan kayıtsız şartsız ibra etmiş olması kaydıyla dolaylı kefaletlerini hesaptan siler.\ne) Kefalet miktarının azaltılması veya süresinden önce iade edilmesi halinde, fazla ödenen primi iade edebilir.\nf) Üçüncü şahıslara ödenmesi gereken ücretler ile posta ve noter masrafları gibi ilave giderleri sigorta ettirenden talep edebilir."),
        ]
        _render_clause_blocks(doc[6], p7_blocks, navy)

        p8_blocks = [
            ("heading", "B.3- Rizikonun Gerçekleşmesi Halinde Hak ve Yükümlülükler"),
            ("body", "Sigorta ettiren;\na) Borcunu sigortalı değilmişçesine ifa etmek için gerekeni yapar.\nb) Borcun ifa edilmemesi ve kefaletin devreye girmesi halinde, kefaletin paraya çevrilmesi talebinin sebebine, miktarına veya bakiyesine ilişkin sigortacıya karşı herhangi bir savunma ya da itirazda bulunamaz. Sigorta ettiren, ayrıca, kefalet senedi düzenlenmesinin temelini oluşturan, sigorta ettiren ve muhatap arasında kabul edilen kontrgaranti verilmesi anlaşmalarının yerine getirilmemesi sebebiyle ileri sürebileceği savunmalardan da vazgeçmiş sayılır.\nc) Mahkeme yoluyla bir ödeme talebinin gelmesi halinde, ihtilafa konu tutar ve maliyet iştirakine karşılık gelen tutar kadar teminatı sigortacıya talep üzerine sunar."),
            ("body", "Sigortacı;\na) Muhatap tarafından yapılan tazminat talebini sigorta ettirene bildirip gerekli önlemleri almasını isteyebileceği gibi sigorta ettirenin yanıtı beklemeksizin ödemeyi de yapabilir.\nb) Tazminat talebini değerlendirdikten sonra sigorta ettirenin onayını almadan muhataba ödeme yapabilir.\nc) B.2. maddesi uyarınca hesaptan silinmiş doğrudan kefaletlerin paraya çevrilmesinin talep edilmesi durumunda, sigorta ettiren kendisine yetki vermişse veya kendi aleyhine icra edilebilir bir yargı kararı verilmişse ödeme yapar.\nç) Ödediği tüm tazminat, yasal ve idari masraflar ile ek maliyetleri sigorta ettirenden talep eder."),
            ("heading", "B.4- Tazminat Tutarı"),
            ("body", "Sigortacının, sigorta döneminde ödeyeceği azami tazminat tutarı, poliçede belirtilen azami tazminat tutarı ile sınırlıdır."),
            ("heading", "B.5- Halefiyet"),
            ("body", "Sigortacı ödediği tazminat tutarınca hukuken muhatabın yerine geçer ve muhatabın borçluya karşı olan haklarına halef olur."),
            ("heading", "B.6- Rücu"),
            ("body", "Sigorta ettiren, sigortacının ödediği tazminat tutarını tamamen veya kısmen geri almak için yararlanabileceği diğer talep imkânlarından bağımsız olarak, düzenlemiş olduğu kefalet senedi ile ilgili ödediği tutarı, masraflar ve kanuni temerrüt faizinden yüksek olmamak kaydıyla sigortacı ve sigorta ettirenin yapacakları sözleşmede anlaşacakları temerrüt faizi ile birlikte sigortacıya geri öder.\nSigorta ettiren, döviz cinsinden kefalet senedi düzenlenmiş olması durumunda, sigortacının tercihine göre, belirlenmiş olan döviz kuru cinsinden veya kefaletin, sigortacı tarafından belirlenecek Türk Lirası karşılığını öder.\nSigorta ettiren, sigortacıya karşı sahip olduğu alacakları, ancak bu alacaklar çekişmesiz veya yasal olarak kesinleşmişse, sigortacının rücu yoluyla talep ettiği tutarlar ile takas edebilir."),
            ("heading", "B.7- Ek Güvence İstenilmesi"),
            ("body", "Sigortacının talebi üzerine, sigorta ettiren;\na) Sigorta sözleşmesinin sona ermesinden sonra, düzenlemiş olduğu kefalet senedi ile ilgili sigortacıyı sorumlu tutmamakla ve kefaletlerin hesaptan kayıtsız şartsız silinmesine kadar nakit güvence veya sigortacı tarafından kabul edilebilecek başka bir güvence sunmakla,\nb) A.5. Maddesinde sayılan haller söz konusu ise, sigorta sözleşmesi sona erdirilmese dahi, nakit güvence veya uygun görülecek başka bir güvence sunmakla ve güvence talebinin alındığı tarihten, güvencenin fiilen sunulduğu veya mevcut bütün kefaletlerin tasfiye edildiği tarihe kadar olan dönem için ilave prim ödemekle yükümlüdür."),
        ]
        _render_clause_blocks(doc[7], p8_blocks, navy)

        p9_blocks = [
            ("section", "C. ÇEŞİTLİ HÜKÜMLER"),
            ("heading", "C.1- Sigorta Priminin Ödenmesi ve Sigortacının Sorumluluğunun Başlaması"),
            ("body", "Sigorta primi, kefalet tutarı göz önünde bulundurularak, kefaletin hesaba dâhil edildiği tarihten hesaptan silinmesine kadar olan süre için hesaplanır. Prim ödeme koşulları poliçede belirlenir. Ekonomik koşullarda önemli değişiklikler olursa, prim bu koşullara göre yeniden güncellenebilir. Sigorta ettiren; sigorta primini ve faturalanan diğer masrafları poliçede kararlaştırılan şekil ve zamanda öder. Prim ödeme borcunda temerrüde düşülmesi halinde Türk Ticaret Kanunu hükümleri uygulanır."),
            ("heading", "C.2- Sigorta Sözleşmesinde Değişiklik"),
            ("body", "Sigorta sözleşmesinde yapılan değişiklikler, düzenlenecek bir poliçe zeylinde belirtilmedikçe veya sigortacı tarafından yazılı olarak başka şekilde teyit edilmedikçe yürürlüğe girmez. Sözlü olarak yapılan anlaşmalar geçerli olmaz."),
            ("heading", "C.3- Tebliğ ve İhbarlar"),
            ("body", "Sigorta sözleşmesine ilişkin tüm irade beyanları ve bildirimler yazılı olarak yapılır. Sigortalının bildirimleri, sigorta şirketinin merkezine veya sigorta sözleşmesine aracılık eden acenteye yapılır. Sigortacının bildirimleri de, sigortalının bildirilen son adresine noter eliyle ya da taahhütlü mektupla yapılır. Taraflara imza karşılığı elden verilen mektup ya da telgrafla yapılan bildirimler de taahhütlü mektup hükmündedir. Güvenli elektronik imza kullanılarak elektronik ortamda yapılan ve sigortacıya, sigortalıya ve sigorta ettirene ulaştığı kanıtlanabilen bildirimler de geçerli sayılır."),
            ("heading", "C.4- Mesleki Faaliyetin Sona Ermesi"),
            ("body", "Sigorta sözleşmesinde tanımlanan mesleki faaliyetin sona ermesi durumunda, sigorta sözleşmesi, o ana kadar doğmuş hak ve borçlar ile sigortacı tarafından verilmiş kefaletlere ilişkin yükümlülükler saklı kalmak koşuluyla, mesleki faaliyetin sona erme tarihinden itibaren sona erer."),
            ("heading", "C.5- Ticari ve Mesleki Sırların Saklı Tutulması"),
            ("body", "Sigortacı ve sigortacı adına hareket edenler bu sözleşmenin yapılması dolayısıyla, muhataba, sigorta ettirene ve sigortalıya ilişkin öğreneceği ticari ve mesleki sırların saklı tutulmamasından doğacak zararlardan sorumludur."),
            ("heading", "C.6- Yetkili Mahkeme"),
            ("body", "Sigorta sözleşmesinden kaynaklanan anlaşmazlıklarda, İstanbul Avrupa Mahkemeleri ve İcra Daireleri yetkilidir. Sigorta sözleşmesinden doğan anlaşmazlıklar nedeniyle sigortacı aleyhine açılacak davalarda yetkili mahkeme, sigorta şirketinin merkezinin veya sigorta sözleşmesine aracılık yapan acentesinin ikametgâhının bulunduğu yerdeki, sigortalı aleyhine açılacak davalarda ise davalının ikametgâhının bulunduğu yerdeki ticaret davalarına bakmakla görevli mahkemedir. Sigorta sözleşmesinin yorumlanması ve uygulanmasında seçilecek hukuk sözleşmede belirlenir."),
            ("heading", "C.7- Özel Şartlar"),
            ("body", "Taraflar, poliçede işin niteliğine uygun olarak özel şartlar kararlaştırabilir."),
        ]
        y_p9 = _render_clause_blocks(doc[8], p9_blocks, navy)
        _draw_signature_block(doc[8], 371, 571, max(y_p9 + 34, 565), navy, slate, rule_color)

    elif tpl_id == "euler_hermes_bina":
        # Sayfa 1: Teyit
        p1 = doc[0]
        _redact_zones(p1, [
            (40, 232, 560, 300),
            (26, 389, 572, 476),
            (418, 694, 520, 710),
        ])
        _write_box(p1, (40, 232, 560, 300), f"{muhatap}\n{muhatap_adres}".strip(), "arial", 13.5, align=1)
        body1 = (
            f"Müşterilerimizden '{y_disp}' lehine, {hitap.lower()} hitaben yazılan; "
            f"{duzenleme_tarihi} tarihli {police_no} poliçe numaralı {tutar_clause} bu Bina Tamamlama ve Sigorta Poliçesinin "
            f"yetkili kişiler tarafından e-imza ile imzalandığını ve Euler Hermes Sigorta A.Ş. "
            f"tarafından verildiğini teyit ederiz."
        )
        _write_box(p1, (26, 390, 570, 475), body1, "arial", 11.5, align=0)
        _write_box(p1, (420, 695, 515, 709), f"Tarih: {duzenleme_tarihi}", "arial", 9.5)

        # Sayfa 2: Teminat Detay
        p2 = doc[1]
        _redact_zones(p2, [
            (22, 152, 450, 178),
            (22, 205, 570, 266),
            (22, 268, 420, 484),
            (22, 485, 570, 542),
            (22, 546, 350, 622),
            (28, 654, 275, 706),
        ])
        _write_box(p2, (24, 154, 420, 177), f"Teminat Mektubu No: {police_no}", "arial_b", 16)
        _write_box(
            p2,
            (24, 206, 565, 266),
            f"{yuklenici}\nVergi Kimlik Numarası: {vkn}\nAdres: {yuklenici_adres}",
            "arial_b",
            12.5,
        )
        details = (
            f"Başlangıç Tarihi: {baslangic_tarihi}\n"
            f"İl: {il}\n"
            f"İlçe: {ilce}\n"
            f"Geçerlilik Süresi: {gecerlilik}\n"
            f"Bitiş Tarihi: {bitis_tarihi}\n"
            f"Düzenleme Bilgileri\n"
            f"Düzenleme Tarihi: {duzenleme_tarihi}\n"
            f"Düzenleme Saati: 10:00\n"
            f"Düzenleme Yeri: {duzenleme_yeri}"
        )
        _write_box(p2, (24, 268, 360, 484), details, "arial_b", 14)
        _write_box(p2, (24, 494, 560, 540), f"Teminat Limiti:\n{tutar_str} ({tutar_yazi})" if tutar_str else "Teminat Limiti:", "arial_b", 14.5)
        _write_box(p2, (24, 548, 320, 620), f"Komisyon: {prim_str}\nBSMV: (Dahil)\nToplam Prim: {prim_str}", "arial_b", 14)
        _write_box(p2, (30, 656, 265, 704), f"Sigortalı: {yuklenici}", "arial_b", 13)

        # Sayfa 3: Ozel Sartlar icindeki Muhatap/Yuklenici
        p3 = doc[2]
        _cover_and_write(
            p3,
            (30, 160, 562, 336),
            f"İşbu sigorta poliçesinde {m_disp}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
            f"Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür.\n"
            f"MUHATAP: {m_disp}\n"
            f"TEMİNAT: {y_disp}, yukarıda belirtilen yapım veya hizmet işini şartname ve mevzuatta "
            f"öngörülen şekilde muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen "
            f"yükümlülükleri yerine getirmemesi durumlarının vuku bulması dolayısıyla meydana gelecek zararların "
            f"tamamını Sigortacı EULER HERMES SİGORTA A.Ş. ilk yazılı talepte muhataba öder.\n"
            f"ÖZEL ŞARTLAR\n"
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {m_disp}'na bildirmekle yükümlüdür. "
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {m_disp}'na ulaştığı tarihten itibaren "
            f"otuz günlük sürenin dolmasından sonra hüküm ifade eder. Bildirimde bulunulmadan yapılacak fesihler hükümsüzdür.",
            "arial",
            9.7,
        )

    elif tpl_id == "ray_sigorta":
        # Sayfa 1: Kesin Kefalet Senedi
        p1 = doc[0]
        _redact_zones(p1, [
            (136, 189, 262, 244),
            (88, 258, 518, 298),
            (1, 320, 595, 622) if metin_turu == "ihale" else (14, 320, 589, 509),
        ])
        _write_box(p1, (137, 190, 260, 203), police_no, "times_b", 9)
        _write_box(p1, (137, 204, 260, 217), f":{duzenleme_tarihi}", "times_b", 9)
        _write_box(p1, (137, 218, 260, 230), f":{baslangic_tarihi}", "times_b", 9)
        _write_box(p1, (137, 231, 260, 243), f":{bitis_tarihi}", "times_b", 9)
        _write_box(p1, (90, 259, 515, 297), f"{muhatap}\n{muhatap_adres}".strip(), "times_b", 13, align=1)
        if metin_turu in ("ihale", "ticari"):
            builder = _build_ticari_body if metin_turu == "ticari" else _build_ihale_body
            body1 = builder(
                "RAY KEFALET SİGORTA A.Ş.",
                yuklenici,
                muhatap,
                isin_adi,
                sozlesme_tarihi,
                noter_sozlesme,
                tutar_str,
                tutar_yazi,
                bitis_tarihi,
            )
            _write_box(p1, (16, 322, 587, 618), body1, "times", 11.2)
        else:
            body1 = (
                f"6306 Afet Riski Altındaki Alanların Dönüştürülmesi hakkında kanunun 8. maddesine istinaden riskli "
                f"yapının/yapıların bulunduğu parsellerde yapım işini üstlenen '{y_disp}' şirketinin "
                f"{il or '......'} İli {ilce or '......'} İlçesi {ada_parsel or '......'} yere yapı ruhsatı teminatı için yapı müteahhidince "
                f"yapı ruhsatı alınmadan önce yaklaşık maliyet bedelinin %6'sı kadar teminatı olarak idarenize "
                f"vermek zorunda olduğu kesin teminat tutarı olan azami {tutar_str + ' (' + tutar_yazi + ')' if tutar_str else '................ TL'} RAY KEFALET "
                f"SİGORTA A.Ş. garanti ettiğinden, adı geçenin yukarıda belirtilen taahhüdünü kısmen veya tamamen "
                f"yerine getirmediğini bildiren ilk yazılı talebiniz üzerine protesto çekmeye, hüküm ve adı geçenin "
                f"iznini almaya gerek kalmaksızın ve adı geçen ile idareniz arasında ortaya çıkacak herhangi bir "
                f"uyuşmazlık ve bunun akıbet ve kanuni neticeleri nazarı itibara alınmaksızın, yukarıda yazılı tutara "
                f"kadar bir meblağı idarenize nakden ve tamamen ve talep tarihinden ödeme tarihine kadar geçen "
                f"günlere ait kanuni faiziyle birlikte ödeyeceğimizi RAY KEFALET SİGORTA A.Ş.'nin imza atmaya yetkili "
                f"temsilcisi ve sorumlusu sıfatıyla ve RAY KEFALET SİGORTA A.Ş. adına taahhüt ve beyan ederiz."
            )
            _write_box(p1, (16, 322, 587, 507), body1, "times", 11.2)

        # Sayfa 2: Başlıklar ile değerlerin üst üste binmesi giderilir.
        p2 = doc[1]
        _redact_zones(p2, [(14, 100, 588, 136), (156, 287, 580, 400)])
        headers = [
            ((17, 102, 104, 116), "Poliçe No"),
            ((108, 102, 225, 116), "Poliçe Vadesi"),
            ((230, 102, 311, 116), "Yenileme No"),
            ((318, 102, 490, 116), "Düzenleme Tarihi / Yeri"),
            ((495, 102, 587, 116), "Sigorta Süresi"),
        ]
        for rect, label in headers:
            _write_box(p2, rect, label, "times_b", 9, align=1)
        for rect, text in [
            ((17, 118, 104, 134), police_no),
            ((108, 118, 225, 134), f"{baslangic_tarihi} - {bitis_tarihi}"),
            ((230, 118, 311, 134), "—"),
            ((318, 118, 490, 134), f"{duzenleme_yeri} {duzenleme_tarihi} - 10:00"),
            ((495, 118, 587, 134), gecerlilik),
        ]:
            _write_box(p2, rect, text, "times", 10, align=1)
        for rect, text in [
            ((157, 289, 578, 304), f": {yuklenici}"),
            ((157, 310, 578, 324), f": {yuklenici_tel}"),
            ((157, 325, 578, 339), f": {yuklenici_mail}"),
            ((157, 340, 578, 353), ": —"),
            ((157, 354, 578, 368), f": {vergi_dairesi}"),
            ((157, 369, 578, 383), f": {vkn}"),
            ((157, 385, 578, 400), f": {muhatap}"),
        ]:
            _write_box(p2, rect, text, "times", 10)
        _replace_fields(p2, [
            ((157, 432, 580, 447), f": {sozlesme_tarihi + ' tarihli sözleşme' if sozlesme_tarihi else noter_sozlesme}", "times", 9.5),
            ((157, 448, 580, 460), ": —", "times", 9.5),
            ((157, 461, 580, 475), ": —", "times", 9.5),
            ((157, 476, 580, 491), f": {muhatap}", "times", 10),
            ((157, 494, 580, 520), f": {konu_ozeti}", "times", 10),
            ((274, 564, 395, 580), tutar_str, "times", 10),
            ((467, 564, 585, 580), prim_str, "times", 10),
            ((158, 612, 292, 626), duzenleme_tarihi, "times", 10),
            ((297, 612, 397, 626), prim_str, "times", 10),
            ((495, 611, 587, 626), prim_str, "times", 9),
            ((495, 626, 587, 640), "0,00 TL", "times", 9),
            ((495, 640, 587, 656), prim_str, "times", 10),
            ((79, 691, 380, 707), f": {yuklenici}", "times", 9),
        ])

        # Sayfa 3: Daha önce hiç güncellenmeyen teminat detayları.
        p3 = doc[2]
        _redact_zones(p3, [(5, 137, 575, 178)])
        _write_box(p3, (33, 139, 380, 155), "Sigorta Ettiren / Borçlu", "arial_b", 10.5)
        _write_box(p3, (33, 157, 575, 177), yuklenici, "times_b", 12)
        _replace_fields(p3, [
            ((462, 118, 557, 141), vkn, "times", 13),
            ((32, 181, 575, 215), f"Adresi: {yuklenici_adres}", "times", 11),
            ((140, 282, 260, 299), f": {baslangic_tarihi}", "times", 10.5),
            ((140, 299, 260, 313), f": {bitis_tarihi}", "times", 10.5),
            ((140, 313, 260, 329), f": {gecerlilik}", "times", 10.5),
            ((470, 281, 585, 299), f": {duzenleme_tarihi}", "times", 10.5),
            ((470, 299, 585, 313), ": 10:00", "times", 10),
            ((470, 313, 585, 329), f": {duzenleme_yeri}", "times", 10.5),
            ((174, 363, 430, 380), f"İlçe: {ilce}", "arial_b", 10.5),
            ((33, 386, 290, 404), f"İl: {il}", "arial_b", 10.5),
            ((120, 494, 580, 522), f"{tutar_str} (Yalnız / {tutar_yazi})", "times", 10.5),
            ((118, 557, 320, 578), f": {prim_str}", "times", 11),
            ((118, 583, 320, 601), ": 0,00 TL", "times", 11),
            ((118, 604, 320, 624), f": {prim_str}", "times", 11),
            ((92, 717, 405, 733), f": {yuklenici}", "times", 9),
        ])

        # Sayfa 4: Lehtar, yüklenici ve özel şartlar aynı form verisini kullanır.
        p4 = doc[3]
        _redact_zones(p4, [(33, 101, 588, 117), (32, 122, 588, 178), (32, 212.5, 588, 308)])
        _write_box(p4, (35, 102, 585, 117), f"LEHTAR: {muhatap}", "times_b", 10.5)
        _write_box(
            p4, (33, 123, 585, 178),
            f"TEMİNAT: {y_disp}'ın yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta "
            f"öngörülen şekilde muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen "
            f"yükümlülükleri yerine getirmemesi veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla "
            f"meydana gelecek zararların tamamını Sigortacı RAY SİGORTA A.Ş. ekli kefalet senedi çerçevesinde ilk talepte muhataba öder.",
            "times", 10,
        )
        _write_box(
            p4, (33, 213, 585, 308),
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {m_disp}'na bildirmekle yükümlüdür.\n"
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {m_disp}'na ulaştığı tarihten itibaren otuz "
            f"günlük sürenin dolmasından sonra hüküm ifade eder. Bildirimde bulunulmadan yapılacak fesihler hükümsüzdür.\n"
            f"İşbu sigorta poliçesinde {m_disp}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
            f"Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür.",
            "times", 10,
        )

    elif tpl_id == "neova_sigorta":
        # Başlıktaki eski müşteri/acente numaraları yeni bir taslağa taşınmaz.
        for page in doc:
            _redact_zones(page, [(30, 74, 566, 129)], fill=(1, 1, 1), redact_images=True)
            _write_box(page, (35, 76, 150, 91), "POLİÇE / YENİLEME NO :", "arial_b", 8)
            _write_box(page, (151, 76, 214, 90), police_no, "arial_b", 9)
            if page.number == 0:
                header_fields = [
                    ((216, 76, 390, 91), "ÖNCEKİ POLİÇE NO : —"),
                    ((394, 76, 563, 91), "ACENTE KODU : —"),
                    ((35, 96, 213, 111), "ZEYİL NO : —"),
                    ((216, 96, 390, 111), "MÜŞTERİ NO : —"),
                    ((394, 96, 563, 111), "ACENTE LEVHA NO : —"),
                    ((35, 115, 213, 129), f"BAŞLAMA TARİHİ : {baslangic_tarihi}"),
                    ((216, 115, 390, 129), f"BİTİŞ TARİHİ : {bitis_tarihi}"),
                    ((394, 115, 563, 129), f"POLİÇE SÜRESİ : {gecerlilik}"),
                ]
            else:
                header_fields = [
                    ((216, 76, 390, 91), "ZEYİL NO : —"),
                    ((394, 76, 563, 91), f"BAŞLAMA TARİHİ : {baslangic_tarihi}"),
                    ((35, 96, 213, 111), "ÖNCEKİ POLİÇE NO : —"),
                    ((216, 96, 390, 111), "MÜŞTERİ NO : —"),
                    ((394, 96, 563, 111), f"BİTİŞ TARİHİ : {bitis_tarihi}"),
                    ((35, 115, 213, 129), "ACENTE KODU : —"),
                    ((216, 115, 390, 129), "ACENTE LEVHA NO : —"),
                    ((394, 115, 563, 129), f"POLİÇE SÜRESİ : {gecerlilik}"),
                ]
            for rect, text in header_fields:
                _write_box(page, rect, text, "arial_b", 8)

        # Sayfa 1: Her değer kendi satırına, etiket ve tablo çizgilerinin içine yazılır.
        p1 = doc[0]
        neova_alt_konu = (isin_adi or "İhale / Sözleşme Kesin Teminatı") if metin_turu in ("ihale", "ticari") else f"{ada_parsel} Yapı Ruhsatı Teminatı"
        _replace_fields(p1, [
            ((119, 250, 332, 281), ": —", "arial", 9),
            ((119, 282, 305, 297), ": —", "arial", 9),
            ((119, 298, 305, 312), ": —", "arial", 9),
            ((28, 330, 330, 345), yuklenici, "arial_b", 9.5),
            ((118, 346, 330, 360), f": {yuklenici_tel}", "arial", 9),
            ((118, 361, 330, 375), f": {yuklenici_mail}", "arial", 9),
            ((118, 376, 330, 390), f": {vkn}", "arial", 9),
            ((28, 405, 330, 428), muhatap, "arial_b", 9),
            ((339, 330, 590, 345), yuklenici, "arial_b", 9.5),
            ((429, 346, 590, 360), f": {yuklenici_tel}", "arial", 9),
            ((429, 361, 590, 375), f": {yuklenici_mail}", "arial", 9),
            ((429, 376, 590, 390), f": {vkn}", "arial", 9),
            ((429, 391, 590, 405), f": {vergi_dairesi}", "arial", 9),
            ((429, 406, 590, 435), f": {yuklenici_adres}", "arial", 9),
            ((120, 463, 565, 488), f": {sozlesme_tarihi + ' tarihli sözleşme' if sozlesme_tarihi else noter_sozlesme}", "arial", 9),
            ((120, 490, 565, 505), f": {il} / {ilce}" if metin_turu in ("ihale", "ticari") else f": {ada_parsel}", "arial", 9),
            ((120, 505, 565, 521), f": {neova_alt_konu}", "arial", 9),
            ((310, 565, 435, 582), tutar_str, "arial", 9.5, 2),
            ((485, 565, 570, 582), prim_str, "arial", 9.5, 2),
            ((123, 655, 220, 672), duzenleme_tarihi, "arial", 9.5),
            ((245, 655, 320, 672), prim_str, "arial", 9.5, 2),
            ((475, 625, 575, 640), f": {prim_str}", "arial", 9),
            ((475, 640, 575, 655), ": 0,00 TL", "arial", 9),
            ((475, 655, 575, 672), f": {prim_str}", "arial_b", 9),
        ], redact_images=True)

        # Sayfa 2: Metnin son satırı da temizlenir; eski cümle parçası kalmaz.
        p2 = doc[1]
        _replace_fields(p2, [
            ((45, 165, 550, 186), muhatap, "arial_b", 10.5, 1),
            ((28, 190, 567, 209), muhatap_adres, "arial_b", 10.5, 1),
        ], redact_images=True)
        if metin_turu in ("ihale", "ticari"):
            builder = _build_ticari_body if metin_turu == "ticari" else _build_ihale_body
            body2 = builder(
                "NEOVA KATILIM SİGORTA A.Ş.",
                yuklenici,
                muhatap,
                isin_adi,
                sozlesme_tarihi,
                noter_sozlesme,
                tutar_str,
                tutar_yazi,
                bitis_tarihi,
            )
        else:
            body2 = (
                f"6306 sayılı Afet Riski Altındaki Alanların Dönüştürülmesi Hakkında Kanun ve bu Kanunun Uygulama "
                f"Yönetmeliği kapsamında gerçekleştirilecek kentsel dönüşüm projesinin yapımını üstlenen {y_disp}'ın; "
                f"{il or '......'} İli {ilce or '......'} İlçesi {ada_parsel or '......'}'de bulunan taşınmaz üzerindeki yapı ruhsatı alınmadan önce "
                f"İdareniz {m_disp}'na vermesi gereken teminat tutarı olan {tutar_str + ' (Yalnız ' + tutar_yazi + ')' if tutar_str else '................ TL'}, "
                f"NEOVA KATILIM SİGORTA A.Ş. tarafından garanti edildiğinden, projenin veya yapım işinin sözleşme ve "
                f"şartname hükümlerine uygun biçimde tamamlanmaması durumunda; Protesto çekmeye, hüküm ve adı geçenin "
                f"iznini almaya gerek kalmaksızın ve {y_disp} ile İdareniz arasında ortaya çıkacak herhangi bir "
                f"uyuşmazlık dikkate alınmaksızın, yukarıda yazılı tutarı ilk yazılı talebiniz üzerine derhal ve "
                f"gecikmeksizin İdarenize nakden ve tamamen ve talep tarihinden ödeme tarihine kadar geçen günlere ait "
                f"kanuni faiziyle birlikte ödeyeceğimizi, NEOVA KATILIM SİGORTA A.Ş. adına ve hesabına imza atmaya yetkili "
                f"temsilcisi ve sorumlusu sıfatıyla taahhüt ve beyan ederiz. İşbu kefalet senedi süresiz olup, "
                f"aslı tarafımıza iade edilinceye veya yazılı olarak ibra edilinceye kadar geçerli kalacaktır. Teminat olarak "
                f"4734 sayılı Kanunda belirtilen değerler kabul edilir. Teminat mektuplarının süresi, işin bitiş tarihi "
                f"dikkate alınmak suretiyle Başkanlık veya İdare tarafından belirlenir. Teminat ile ilgili olarak "
                f"Yönetmelikte düzenlenmeyen hususlarda 4734 sayılı Kanunun teminat ile ilgili hükümlerine uyulur."
            )
        _cover_and_write(p2, (28, 216, 567, 478), body2, "arial", 11.2, pad=0, redact_images=True)

        # Sayfa 3: Borçlu, adres, tarihler, teminat ve prim detayları.
        p3 = doc[2]
        _replace_fields(p3, [
            ((489, 143, 568, 163), vkn, "arial_b", 11),
            ((28, 164, 568, 182), yuklenici, "arial_b", 11),
            ((28, 183, 568, 204), f"Adresi: {yuklenici_adres}", "arial", 11),
            ((28, 283, 290, 320), f"Başlangıç Tarihi: {baslangic_tarihi}", "arial_b", 11.5),
            ((28, 325, 290, 343), f"Bitiş Tarihi: {bitis_tarihi}", "arial_b", 11.5),
            ((28, 350, 290, 367), f"Geçerlilik Süresi: {gecerlilik}", "arial_b", 11.5),
            ((311, 283, 568, 303), f"Düzenleme Tarihi: {duzenleme_tarihi}", "arial_b", 11.5),
            ((311, 304, 568, 324), "Düzenleme Saati: 10:00", "arial_b", 11.5),
            ((311, 325, 568, 345), f"Düzenleme Yeri: {duzenleme_yeri}", "arial_b", 11.5),
            ((28, 469, 290, 487), f"İl: {il}", "arial_b", 11.5),
            ((298, 469, 565, 487), f"İlçe: {ilce}", "arial_b", 11.5),
            ((28, 585, 565, 617), f"Poliçe süresince: {tutar_str} (Yalnız / {tutar_yazi})" if tutar_str else "Poliçe süresince:", "arial", 11),
            ((149, 705, 365, 724), f": {prim_str}" if prim_str else ":", "arial", 11),
            ((149, 727, 365, 746), ": 0,00 TL" if prim_str else ":", "arial", 11),
            ((149, 748, 365, 766), f": {prim_str}" if prim_str else ":", "arial", 11),
        ], redact_images=True)

        # Sayfa 4: Eski lehtar ve yüklenici özel şartlar bölümünde de değiştirilir.
        body4 = (
            f"Muhatap: {m_disp}\n"
            f"Teminat: {y_disp}'ın yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta öngörülen "
            f"şekilde muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen yükümlülükleri yerine "
            f"getirmemesi veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla meydana gelecek zararların "
            f"tamamını sigortacı Neova Katılım Sigorta A.Ş., ekli kefalet senedi çerçevesinde ilk talepte muhataba öder.\n"
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {m_disp}'na bildirmekle yükümlüdür.\n"
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {m_disp}'na ulaştığı tarihten itibaren otuz "
            f"günlük sürenin dolmasından sonra hüküm ifade eder. Bildirimde bulunulmadan yapılacak fesihler hükümsüzdür.\n"
            f"İşbu sigorta poliçesinde {m_disp}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
            f"Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür.\n"
            f"İşbu poliçede belirtilmeyen garantiler teminat kapsamı dışındadır."
        )
        _cover_and_write(doc[3], (28, 171, 568, 403), body4, "arial", 10.5, pad=0, redact_images=True)
