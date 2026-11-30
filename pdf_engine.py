import os
from datetime import date, datetime
from threading import RLock

import pymupdf

from money import format_tutar, sayi_yaziya

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
FONTS_DIR = os.path.join(BASE_DIR, "assets", "fonts")
EULER_LOGO_PATH = os.path.join(BASE_DIR, "assets", "euler_hermes_logo.png")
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
    isin_ifadesi = f"“{isin_adi}” işini" if isin_adi else "sözleşme konusu işi"
    if sozlesme_tarihi:
        sozlesme_ifadesi = f"{sozlesme_tarihi} tarihli sözleşme"
    elif noter_sozlesme:
        sozlesme_ifadesi = noter_sozlesme
    else:
        sozlesme_ifadesi = "akdedilen sözleşme"
    p_main = (
        f"Şirketinizce yapılan ihale sonucunda, {isin_ifadesi} taahhüt eden yüklenici "
        f"{yuklenici} ile Şirketiniz {muhatap} arasında akdedilen {sozlesme_ifadesi} hükümlerine göre "
        f"vermek zorunda olduğu kesin teminat tutarı olan {tutar_str} (Yalnız / {tutar_yazi})'yi "
        f"{sigortaci_adi} garanti ettiğinden, {yuklenici}'nin taahhüdünü ilgili sözleşme hükümlerine göre "
        f"kısmen veya tamamen yerine getirmediğini bildiren ilk yazılı talebiniz üzerine, protesto çekmeye, "
        f"hüküm ve {yuklenici}'nin iznini almaya gerek kalmaksızın ve {yuklenici} ile Şirketiniz arasında "
        f"ortaya çıkacak herhangi bir uyuşmazlık ve bunun akıbet ve kanuni neticeleri nazarı itibara "
        f"alınmaksızın, yukarıda yazılı tutara kadar talep edilen bir meblağı derhal ve gecikmeksizin "
        f"Şirketinize nakden ve tamamen ve talep tarihinden ödeme tarihine kadar geçen günlere ait kanuni "
        f"faiziyle birlikte ödeyeceğimizi {sigortaci_adi}'nin imza atmaya yetkili temsilcisi ve sorumlusu "
        f"sıfatıyla ve {sigortaci_adi} ad ve hesabına gayri kabili rücu olarak taahhüt ve beyan ederiz."
    )
    if bitis_tarihi == "SÜRESİZ":
        p_sure = (
            f"İşbu kefalet senedimiz Kesin ve Süresiz olup, ilgili sözleşme hükümleri çerçevesinde "
            f"elimize geçecek şekilde tarafınızdan yazılı tazmin talebinde bulunulmadığı takdirde "
            f"{sigortaci_adi} sorumluluğu yürürlükte kalacaktır."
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


def _add_draft_watermark(doc):
    fontfile = _get_font("arial_b")
    mat = pymupdf.Matrix(45)
    for page in doc:
        w, h = page.rect.width, page.rect.height
        pt = pymupdf.Point(w * 0.16, h * 0.62)
        page.insert_text(
            pt,
            "TASLAK / DRAFT",
            fontsize=56,
            fontname="F_wm",
            fontfile=fontfile,
            color=(0.82, 0.15, 0.15),
            fill_opacity=0.14,
            morph=(pt, mat),
            overlay=True,
        )


def _fix_euler_hermes_branding(doc):
    logo_exists = os.path.isfile(EULER_LOGO_PATH)
    for page in list(doc)[:9]:
        # Alttaki Online SBM / KEP doğrulama satırlarını ve çerçevesini kaldır.
        page.add_redact_annot(pymupdf.Rect(70, 730, 535, 832), fill=(1, 1, 1))
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )
        # Sol üstteki kaymış/bozuk Euler Hermes logosunu temizleyip düzgün PNG logoyu yerleştir.
        if logo_exists:
            page.add_redact_annot(pymupdf.Rect(19, 13, 155, 56), fill=(1, 1, 1))
            page.apply_redactions(
                images=pymupdf.PDF_REDACT_IMAGE_NONE,
                graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            )
            page.insert_image(
                pymupdf.Rect(20, 14, 132, 55),
                filename=EULER_LOGO_PATH,
                keep_proportion=True,
                overlay=True,
            )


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
            if tpl_id == "euler_hermes_kefalet":
                _fix_euler_hermes_branding(doc)
            _fill_policy(doc, data, tpl_id)
            if data.get("taslak_damgasi", True):
                _add_draft_watermark(doc)
            doc.subset_fonts()
            return doc.tobytes(garbage=4, deflate=True)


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
    duzenleme_yeri = (data.get("duzenleme_yeri") or "İSTANBUL").strip()
    yuklenici = (data.get("yuklenici") or "ÖRNEK İNŞAAT SANAYİ VE TİCARET LTD. ŞTİ.").strip()
    vkn = (data.get("vkn") or "1234567890").strip()
    vergi_dairesi = (data.get("vergi_dairesi") or "MARMARA KURUMLAR").strip()
    yuklenici_adres = (data.get("yuklenici_adres") or "İstanbul").strip()
    yuklenici_tel = str(data.get("yuklenici_tel", "")).strip()
    yuklenici_mail = str(data.get("yuklenici_mail", "")).strip()
    muhatap = (data.get("muhatap") or "T.C. BELEDİYE BAŞKANLIĞI İMAR MÜDÜRLÜĞÜ").strip()
    muhatap_adres = (data.get("muhatap_adres") or "İstanbul").strip()
    il = (data.get("il") or "İstanbul").strip()
    ilce = (data.get("ilce") or "Avcılar").strip()
    ada_parsel = (data.get("ada_parsel") or "100 Ada 1 Parsel").strip()
    noter_sozlesme = (data.get("noter_sozlesme") or "Üsküdar Noterliği sözleşmesi").strip()
    tutar_str, tutar_yazi = format_tutar(data.get("tutar", "2500000"))
    if data.get("tutar_yazi") and data["tutar_yazi"].strip().casefold() != tutar_yazi.casefold():
        raise ValueError("Yazıyla tutar, rakamsal tutarla uyuşmuyor.")
    prim_str, _ = format_tutar(data.get("prim", "125000"))
    hitap = "Şirketinize" if metin_turu == "ihale" else "İdarenize"
    suresiz_ad = "Kesin ve Süresiz Kefalet Senedinin" if bitis_tarihi == "SÜRESİZ" else "Kesin Kefalet Senedinin"
    if metin_turu == "ihale":
        soz_kisa = f"{sozlesme_tarihi} tarihli sözleşme" if sozlesme_tarihi else noter_sozlesme
        konu_ozeti = f"{soz_kisa} kapsamında {isin_adi + ' ' if isin_adi else ''}kesin teminatı."
    else:
        konu_ozeti = f"{noter_sozlesme} ile {il} İli {ilce} İlçesi {ada_parsel} taşınmazın teminatı."

    if tpl_id == "euler_hermes_kefalet":
        # Sayfa 1: Orijinal Teyit Yazisi (antet, alt imza/QR bloklari korunur)
        p1 = doc[0]
        _redact_zones(p1, [
            (90, 230, 510, 253),
            (70, 253, 530, 295),
            (40, 384, 576, 462),
        ])
        _write_box(p1, (90, 231, 510, 253), muhatap, "times_b", 12, align=1)
        _write_box(p1, (70, 254, 530, 294), muhatap_adres, "times_i", 11, align=1)
        body1 = (
            f"Müşterilerimizden '{yuklenici}' Lehine, İdarenize hitaben yazılan; "
            f"{duzenleme_tarihi} tarihli {police_no} poliçe nolu {tutar_str} "
            f"(Yalnız / {tutar_yazi}) tutarındaki bu {suresiz_ad} "
            f"yetkili kişiler tarafından e-imza ile imzalandığını ve Euler Hermes Sigorta A.Ş. "
            f"tarafından verildiğini teyit ederiz."
        )
        _write_box(p1, (42, 384, 574, 462), body1, "calibri_i", 11.5, align=0)

        # Sayfa 2: Kesin Kefalet Senedi
        p2 = doc[1]
        p2_zones = [
            (120, 128, 250, 147),
            (120, 150, 250, 169),
            (90, 226, 510, 249),
            (30, 297, 578, 595) if metin_turu == "ihale" else (30, 297, 578, 506),
        ]
        if bitis_tarihi != "SÜRESİZ":
            p2_zones.append((130, 62, 470, 92))
        _redact_zones(p2, p2_zones)
        if bitis_tarihi != "SÜRESİZ":
            _write_box(p2, (130, 64, 470, 90), "KESİN KEFALET SENEDİ", "times_b", 15, align=1)
        _write_box(p2, (120, 129, 250, 146), police_no, "calibri_i", 11)
        _write_box(p2, (120, 151, 250, 168), duzenleme_tarihi, "calibri_i", 11)
        _write_box(p2, (90, 227, 510, 248), muhatap, "times_i", 12, align=1)
        if metin_turu == "ihale":
            p2_main, p2_sure = _build_ihale_paragraphs(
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
            _write_box(p2, (31, 298, 576, 502), p2_main, "calibri_i", 11.2, align=0)
            _write_box(p2, (31, 510, 576, 592), p2_sure, "calibri_i", 11.2, align=0)
        else:
            body2 = (
                f"İdarenizce yapı ruhsatı düzenlenecek olan {noter_sozlesme} ile {il} İli {ilce} İlçesi "
                f"{ada_parsel} bulunan taşınmazın müteahhidi olan {vkn} Vergi kimlik numaralı "
                f"{yuklenici}'ın 6306 sayılı Kanunun Yönetmeliği'nin 13. maddesi 9. fıkrası (b) bendi gereği "
                f"vermekle yükümlü olduğu, yapı yaklaşık maliyet bedelinin %6'sına karşılık gelen ve teminat tutarı "
                f"olan {tutar_str} (Yalnız / {tutar_yazi}) EULER HERMES SİGORTA A.Ş. tarafından garanti edilmiştir. "
                f"İlgili yönetmelik hükümleri çerçevesinde, teminatın gelir kaydedileceği hallerin ortaya çıkması "
                f"halinde, hüküm ve adı geçenin iznini almaya gerek kalmaksızın ve {yuklenici} ile aranızda ortaya "
                f"çıkacak herhangi bir uyuşmazlık dikkate alınmaksızın, yukarıda belirtilen tutarı ilk yazılı "
                f"talebiniz üzerine derhal ve gecikmeksizin idarenize nakden ve tamamen ödeyeceğimizi, "
                f"EULER HERMES SİGORTA A.Ş. adına imza atmaya yetkili temsilci sıfatıyla taahhüt ve beyan ederiz."
            )
            _write_box(p2, (31, 298, 576, 505), body2, "calibri_i", 11.0, align=0)

        # Sayfa 3: Police Ozeti (Tum degiskenler)
        p3 = doc[2]
        _redact_zones(p3, [
            (34, 110, 102, 129),
            (108, 110, 226, 129),
            (332, 110, 392, 129),
            (393, 110, 502, 129),
            (515, 110, 575, 129),
            (160, 316, 570, 425),
            (160, 482, 588, 543),
            (274, 590, 380, 603),
            (466, 590, 575, 603),
            (305, 637, 385, 652),
            (494, 637, 576, 681),
            (62, 712, 355, 731),
        ])
        _write_box(p3, (35, 111, 102, 128), police_no, "calibri_i", 10.5)
        _write_box(p3, (108, 111, 225, 128), f"{baslangic_tarihi} - {bitis_tarihi}", "calibri_i", 10.5)
        _write_box(p3, (332, 111, 392, 128), duzenleme_yeri, "calibri_i", 10.5)
        _write_box(p3, (393, 111, 502, 128), f"{duzenleme_tarihi} - 10:00", "calibri_i", 10.5)
        _write_box(p3, (515, 111, 575, 128), bitis_tarihi, "calibri_i", 10.5)
        _write_box(p3, (161, 317, 565, 333), f": {yuklenici}", "calibri_i", 10)
        _write_box(p3, (161, 333, 565, 348), f": {yuklenici_tel}", "calibri_i", 10)
        _write_box(p3, (161, 347, 565, 362), f": {yuklenici_mail}", "calibri_i", 10)
        _write_box(p3, (161, 361, 565, 376), ": -----------------", "calibri_i", 10)
        _write_box(p3, (161, 375, 565, 390), f": {vergi_dairesi}", "calibri_i", 10)
        _write_box(p3, (161, 390, 565, 405), f": {vkn}", "calibri_i", 10)
        _write_box(p3, (161, 408, 565, 424), f": {muhatap}", "calibri_i", 10)
        _write_box(p3, (161, 483, 565, 498), ": -----------------", "calibri_i", 10)
        _write_box(p3, (161, 498, 565, 513), f": {muhatap}", "calibri_i", 10)
        _write_box(p3, (161, 514, 585, 542), f": {konu_ozeti}", "calibri_i", 9.5)
        _write_box(p3, (275, 591, 398, 604), tutar_str, "calibri_i", 9.5)
        _write_box(p3, (468, 591, 589, 604), prim_str, "calibri_i", 9.5)
        _write_box(p3, (161, 638, 282, 651), duzenleme_tarihi, "calibri_i", 9.5)
        _write_box(p3, (288, 638, 398, 651), prim_str, "calibri_i", 9.5)
        _write_box(p3, (496, 638, 589, 651), prim_str, "calibri_i", 9)
        _write_box(p3, (496, 652.5, 589, 665.5), "0,00 TL", "calibri_i", 9)
        _write_box(p3, (496, 667, 589, 680), prim_str, "calibri_i", 9.5)
        _write_box(p3, (63, 713, 355, 730), f": {yuklenici}", "calibri_i", 9.5)

        # Sayfa 4: Teminat Mektubu Detayi
        p4 = doc[3]
        _redact_zones(p4, [
            (152, 108, 250, 126),
            (493, 170, 580, 189),
            (42, 194, 560, 232),
            (125, 319, 210, 336),
            (122, 352, 210, 369),
            (127, 383, 210, 401),
            (56, 449, 200, 467),
            (66, 482, 200, 501),
            (467, 299, 560, 315),
            (473, 322, 560, 339),
            (473, 345, 560, 362),
            (130, 553, 555, 571),
            (132, 622, 260, 684),
            (91, 705, 340, 721),
        ])
        _write_box(p4, (153, 109, 245, 125), police_no, "calibri_i", 11)
        _write_box(p4, (494, 171, 575, 188), vkn, "calibri_i", 11)
        _write_box(p4, (43, 195, 555, 212), yuklenici, "calibri_i", 11)
        _write_box(p4, (43, 214, 555, 230), f"Adresi : {yuklenici_adres}", "calibri_i", 10.5)
        _write_box(p4, (126, 320, 205, 335), baslangic_tarihi, "calibri_i", 10)
        _write_box(p4, (124, 353, 205, 368), bitis_tarihi, "calibri_i", 10)
        _write_box(p4, (128, 384, 205, 400), gecerlilik, "calibri_i", 11)
        _write_box(p4, (57, 450, 195, 466), il.replace("i", "İ").replace("ı", "I").upper(), "calibri_i", 11)
        _write_box(p4, (67, 483, 195, 500), ilce, "calibri_i", 11)
        _write_box(p4, (468, 300, 555, 314), f": {duzenleme_tarihi}", "calibri_i", 10)
        _write_box(p4, (474, 323, 555, 338), "10:00", "calibri_i", 10)
        _write_box(p4, (474, 346, 555, 361), duzenleme_yeri, "calibri_i", 10)
        _write_box(p4, (131, 554, 550, 570), f"{tutar_str} ( Yalnız / {tutar_yazi} )", "calibri_i", 10.5)
        _write_box(p4, (134, 623, 255, 638), f": {prim_str}", "calibri_i", 10.5)
        _write_box(p4, (134, 645, 255, 661), ": 0,00 TL", "calibri_i", 10.5)
        _write_box(p4, (134, 667, 255, 683), f": {prim_str}", "calibri_i", 10.5)
        _write_box(p4, (92, 706, 335, 720), yuklenici, "calibri_i", 10)

        # Sayfa 5: Ozel Sartlar baslangici
        p5 = doc[4]
        _redact_zones(p5, [
            (62, 104, 480, 121),
            (8, 125, 585, 182),
            (8, 204, 570, 322),
        ])
        _write_box(p5, (63, 105, 475, 120), muhatap, "calibri", 10)
        _write_box(
            p5, (10, 126, 580, 181),
            f"TEMİNAT: {yuklenici}, yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta öngörülen şekilde "
            f"muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen yükümlülükleri yerine getirmemesi "
            f"veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla meydana gelecek zararların tamamını "
            f"Sigortacı EULER HERMES SİGORTA A.Ş. ekli kefalet senedi çerçevesinde ilk talepte muhataba öder.",
            "calibri", 9.5,
        )
        ozel_sartlar = (
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması "
            f"durumunda, sigorta şirketi ve/veya sigorta ettiren bunu derhal {muhatap}'na bildirmekle "
            f"yükümlüdür. Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {muhatap}'na ulaştığı "
            f"tarihten itibaren otuz günlük sürenin dolmasından sonra hüküm ifade eder. {muhatap}'na "
            f"bildirimde bulunulmadan yapılacak fesihler hükümsüzdür. İşbu sigorta poliçesinde {muhatap}'ndan "
            f"yazılı izin alınmadıkça değişiklik yapılamaz. Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür."
        )
        _write_box(p5, (10, 205, 565, 320), ozel_sartlar, "calibri", 9.8)

    elif tpl_id == "euler_hermes_bina":
        # Sayfa 1: Teyit
        p1 = doc[0]
        _redact_zones(p1, [
            (40, 232, 560, 300),
            (26, 389, 572, 476),
            (418, 694, 520, 710),
        ])
        _write_box(p1, (40, 232, 560, 300), f"{muhatap}\n{muhatap_adres}", "arial", 13.5, align=1)
        body1 = (
            f"Müşterilerimizden '{yuklenici}' lehine, {hitap.lower()} hitaben yazılan; "
            f"{duzenleme_tarihi} tarihli {police_no} poliçe numaralı {tutar_str} "
            f"(Yalnız / {tutar_yazi}) tutarındaki bu Bina Tamamlama ve Sigorta Poliçesinin "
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
        _write_box(p2, (24, 494, 560, 540), f"Teminat Limiti:\n{tutar_str} ({tutar_yazi})", "arial_b", 14.5)
        _write_box(p2, (24, 548, 320, 620), f"Komisyon: {prim_str}\nBSMV: (Dahil)\nToplam Prim: {prim_str}", "arial_b", 14)
        _write_box(p2, (30, 656, 265, 704), f"Sigortalı: {yuklenici}", "arial_b", 13)

        # Sayfa 3: Ozel Sartlar icindeki Muhatap/Yuklenici
        p3 = doc[2]
        _cover_and_write(
            p3,
            (30, 160, 562, 336),
            f"İşbu sigorta poliçesinde {muhatap}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
            f"Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür.\n"
            f"MUHATAP: {muhatap}\n"
            f"TEMİNAT: {yuklenici}, yukarıda belirtilen yapım veya hizmet işini şartname ve mevzuatta "
            f"öngörülen şekilde muhataba teslim edilmemesi veya kanunda ve ikincil düzenlemelerde öngörülen "
            f"yükümlülükleri yerine getirmemesi durumlarının vuku bulması dolayısıyla meydana gelecek zararların "
            f"tamamını Sigortacı EULER HERMES SİGORTA A.Ş. talepte muhataba öder.\n"
            f"ÖZEL ŞARTLAR\n"
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {muhatap}'na bildirmekle yükümlüdür. "
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {muhatap}'na ulaştığı tarihten itibaren "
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
        _write_box(p1, (90, 259, 515, 297), f"{muhatap}\n{muhatap_adres}", "times_b", 13, align=1)
        if metin_turu == "ihale":
            body1 = _build_ihale_body(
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
        else:
            body1 = (
                f"6306 Afet Riski Altındaki Alanların Dönüştürülmesi hakkında kanunun 8. maddesine istinaden riskli "
                f"yapının/yapıların bulunduğu parsellerde yapım işini üstlenen '{yuklenici}' şirketinin "
                f"{il} İli {ilce} İlçesi {ada_parsel} yere yapı ruhsatı teminatı için yapı müteahhidince "
                f"yapı ruhsatı alınmadan önce yaklaşık maliyet bedelinin %6'sı kadar teminatı olarak idarenize "
                f"vermek zorunda olduğu kesin teminat tutarı olan azami {tutar_str} ({tutar_yazi}) RAY KEFALET "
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
            f"TEMİNAT: {yuklenici}'ın yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta "
            f"öngörülen şekilde muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen "
            f"yükümlülükleri yerine getirmemesi veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla "
            f"meydana gelecek zararların tamamını Sigortacı RAY SİGORTA A.Ş. ekli kefalet senedi çerçevesinde ilk talepte muhataba öder.",
            "times", 10,
        )
        _write_box(
            p4, (33, 213, 585, 308),
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {muhatap}'na bildirmekle yükümlüdür.\n"
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {muhatap}'na ulaştığı tarihten itibaren otuz "
            f"günlük sürenin dolmasından sonra hüküm ifade eder. Bildirimde bulunulmadan yapılacak fesihler hükümsüzdür.\n"
            f"İşbu sigorta poliçesinde {muhatap}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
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
        neova_alt_konu = isin_adi or "İhale / Sözleşme Kesin Teminatı" if metin_turu == "ihale" else f"{ada_parsel} Yapı Ruhsatı Teminatı"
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
            ((120, 490, 565, 505), f": {il} / {ilce}" if metin_turu == "ihale" else f": {ada_parsel}", "arial", 9),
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
        if metin_turu == "ihale":
            body2 = _build_ihale_body(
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
                f"Yönetmeliği kapsamında gerçekleştirilecek kentsel dönüşüm projesinin yapımını üstlenen {yuklenici}'ın; "
                f"{il} İli {ilce} İlçesi {ada_parsel}'de bulunan taşınmaz üzerindeki yapı ruhsatı alınmadan önce "
                f"İdareniz {muhatap}'na vermesi gereken teminat tutarı olan {tutar_str} (Yalnız {tutar_yazi}), "
                f"NEOVA SİGORTA A.Ş. tarafından garanti edildiğinden, projenin veya yapım işinin sözleşme ve "
                f"şartname hükümlerine uygun biçimde tamamlanmaması durumunda; Protesto çekmeye, hüküm ve adı geçenin "
                f"iznini almaya gerek kalmaksızın ve {yuklenici} ile İdareniz arasında ortaya çıkacak herhangi bir "
                f"uyuşmazlık dikkate alınmaksızın, yukarıda yazılı tutarı ilk yazılı talebiniz üzerine derhal ve "
                f"gecikmeksizin İdarenize nakden ve tamamen ve talep tarihinden ödeme tarihine kadar geçen günlere ait "
                f"kanuni faiziyle birlikte ödeyeceğimizi, NEOVA SİGORTA A.Ş. adına ve hesabına imza atmaya yetkili "
                f"temsilcisi ve sorumlusu sıfatıyla taahhüt ve beyan ederiz. İşbu kefalet senedi süresiz olup, "
                f"tarafınızdan yazılı tazmin talebinde bulunulmadığı takdirde hükümsüz olacaktır. Teminat olarak "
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
            ((28, 585, 565, 617), f"Poliçe süresince: {tutar_str} (Yalnız / {tutar_yazi})", "arial", 11),
            ((149, 705, 365, 724), f": {prim_str}", "arial", 11),
            ((149, 727, 365, 746), ": 0,00 TL", "arial", 11),
            ((149, 748, 365, 766), f": {prim_str}", "arial", 11),
        ], redact_images=True)

        # Sayfa 4: Eski lehtar ve yüklenici özel şartlar bölümünde de değiştirilir.
        body4 = (
            f"Muhatap: {muhatap}\n"
            f"Teminat: {yuklenici}'ın yukarıda belirtilen yapım veya hizmet işini, şartname ve mevzuatta öngörülen "
            f"şekilde muhataba teslim etmemesi veya kanunda ve ikincil düzenlemelerde öngörülen yükümlülükleri yerine "
            f"getirmemesi veya kefalet senedinde yer alan durumların vuku bulması dolayısıyla meydana gelecek zararların "
            f"tamamını sigortacı Neova Katılım Sigorta A.Ş., ekli kefalet senedi çerçevesinde ilk talepte muhataba öder.\n"
            f"İşbu sigorta poliçesinin feshedilmesi sonucunu doğuracak herhangi bir nedenin ortaya çıkması durumunda, "
            f"sigorta şirketi ve/veya sigorta ettiren bunu derhal {muhatap}'na bildirmekle yükümlüdür.\n"
            f"Sigorta sözleşmesinin feshi, ancak söz konusu bildirimin {muhatap}'na ulaştığı tarihten itibaren otuz "
            f"günlük sürenin dolmasından sonra hüküm ifade eder. Bildirimde bulunulmadan yapılacak fesihler hükümsüzdür.\n"
            f"İşbu sigorta poliçesinde {muhatap}'ndan yazılı izin alınmadıkça değişiklik yapılamaz. "
            f"Taraflarca izin almadan yapılacak değişiklikler hükümsüzdür.\n"
            f"İşbu poliçede belirtilmeyen garantiler teminat kapsamı dışındadır."
        )
        _cover_and_write(doc[3], (28, 171, 568, 403), body4, "arial", 10.5, pad=0, redact_images=True)
