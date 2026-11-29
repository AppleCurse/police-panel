import io
import os
import pymupdf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

FONTS = {
    "arial": r"C:\Windows\Fonts\arial.ttf",
    "arial_b": r"C:\Windows\Fonts\arialbd.ttf",
    "times": r"C:\Windows\Fonts\times.ttf",
    "times_b": r"C:\Windows\Fonts\timesbd.ttf",
    "times_i": r"C:\Windows\Fonts\timesi.ttf",
    "calibri": r"C:\Windows\Fonts\calibri.ttf",
    "calibri_b": r"C:\Windows\Fonts\calibrib.ttf",
    "calibri_i": r"C:\Windows\Fonts\calibrii.ttf",
    "calibri_bi": r"C:\Windows\Fonts\calibriz.ttf",
}

TEMPLATES_META = {
    "euler_hermes_kefalet": {
        "id": "euler_hermes_kefalet",
        "name": "Euler Hermes / Allianz Trade — Kesin Kefalet Senedi (42 Sayfa Tam Paket)",
        "subtitle": "42 Sayfa (Teyit + Kefalet + Poliçe Özeti + Teminat + Genel Şartlar + Ekler)",
        "file": "euler_hermes_kefalet.pdf",
        "pages": 42,
    },
    "euler_hermes_bina": {
        "id": "euler_hermes_bina",
        "name": "Euler Hermes — Bina Tamamlama Sigortası (4 Sayfa)",
        "subtitle": "4 Sayfa (Teyit + Teminat Detayı + Özel/Genel Şartlar)",
        "file": "euler_hermes_bina.pdf",
        "pages": 4,
    },
    "ray_sigorta": {
        "id": "ray_sigorta",
        "name": "Ray Sigorta — Kesin ve Süresiz Kefalet Senedi (8 Sayfa)",
        "subtitle": "8 Sayfa (Kefalet Senedi + Poliçe Özeti + Özel/Genel Şartlar)",
        "file": "ray_sigorta.pdf",
        "pages": 8,
    },
    "neova_sigorta": {
        "id": "neova_sigorta",
        "name": "Neova Katılım Sigorta — Kefalet Taslağı (9 Sayfa)",
        "subtitle": "9 Sayfa (Poliçe Özeti + Kesin Kefalet Senedi + Genel Şartlar)",
        "file": "neova_sigorta.pdf",
        "pages": 9,
    },
}


def sayi_yaziya(n: int) -> str:
    if n == 0:
        return "Sıfır"
    birler = ["", "Bir", "İki", "Üç", "Dört", "Beş", "Altı", "Yedi", "Sekiz", "Dokuz"]
    onlar = ["", "On", "Yirmi", "Otuz", "Kırk", "Elli", "Altmış", "Yetmiş", "Seksen", "Doksan"]
    binler = ["", "Bin", "Milyon", "Milyar", "Trilyon"]

    def uclu(val: int) -> str:
        y, o, b = val // 100, (val % 100) // 10, val % 10
        parts = []
        if y == 1:
            parts.append("Yüz")
        elif y > 1:
            parts.append(birler[y] + " Yüz")
        if o > 0:
            parts.append(onlar[o])
        if b > 0:
            parts.append(birler[b])
        return " ".join(parts)

    gruplar = []
    idx = 0
    while n > 0:
        g = n % 1000
        if g > 0:
            if idx == 1 and g == 1:
                gruplar.append("Bin")
            else:
                txt = uclu(g)
                if binler[idx]:
                    txt += " " + binler[idx]
                gruplar.append(txt)
        n //= 1000
        idx += 1
    return " ".join(reversed(gruplar)).strip()


def format_tutar(val_str: str) -> tuple[str, str]:
    cleaned = "".join(ch for ch in str(val_str or "0") if ch.isdigit())
    num = int(cleaned) if cleaned else 0
    formatted = f"{num:,}".replace(",", ".") + ",00 TL"
    yazi = sayi_yaziya(num) + " Türk Lirası"
    return formatted, yazi


def _get_font(key: str) -> str:
    p = FONTS.get(key)
    if p and os.path.exists(p):
        return p
    return FONTS["arial"]


def _redact_zones(page, rects, fill=(1, 1, 1)):
    for coords in rects:
        x0, y0, x1, y1 = coords
        page.add_redact_annot(pymupdf.Rect(x0, y0, x1, y1), fill=fill)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)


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
    fs = fontsize
    while fs >= 6.5:
        rc = page.insert_textbox(
            pymupdf.Rect(x0, y0, x1, y1),
            text,
            fontsize=fs,
            fontname=fontname,
            fontfile=fontfile,
            color=color,
            align=align,
            overlay=True,
        )
        if rc >= 0:
            break
        fs -= 0.7


def _cover_and_write(
    page,
    rect_coords,
    text: str,
    font_key: str = "arial",
    fontsize: float = 11.0,
    align: int = 0,
    color=(0, 0, 0),
    fill=(1, 1, 1),
    pad: float = 1.0,
):
    x0, y0, x1, y1 = rect_coords
    r = pymupdf.Rect(x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    page.add_redact_annot(r, fill=fill)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    _write_box(page, rect_coords, text, font_key, fontsize, align, color)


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


def generate_policy_pdf(data: dict) -> bytes:
    tpl_id = data.get("template_id", "euler_hermes_kefalet")
    meta = TEMPLATES_META.get(tpl_id)
    if not meta:
        raise ValueError(f"Bilinmeyen şablon: {tpl_id}")

    src_path = os.path.join(TEMPLATES_DIR, meta["file"])
    src_doc = pymupdf.open(src_path)
    doc = pymupdf.open()
    max_pages = min(meta["pages"], len(src_doc))
    doc.insert_pdf(src_doc, from_page=0, to_page=max_pages - 1)
    src_doc.close()

    police_no = (data.get("police_no") or "HE612600").strip()
    duzenleme_tarihi = (data.get("duzenleme_tarihi") or "29/11/2026").strip()
    baslangic_tarihi = (data.get("baslangic_tarihi") or duzenleme_tarihi).strip()
    bitis_tarihi = (data.get("bitis_tarihi") or "SÜRESİZ").strip()
    duzenleme_yeri = (data.get("duzenleme_yeri") or "İSTANBUL").strip()
    yuklenici = (data.get("yuklenici") or "ÖRNEK İNŞAAT SANAYİ VE TİCARET LTD. ŞTİ.").strip()
    vkn = (data.get("vkn") or "1234567890").strip()
    vergi_dairesi = (data.get("vergi_dairesi") or "MARMARA KURUMLAR").strip()
    yuklenici_adres = (data.get("yuklenici_adres") or "İstanbul").strip()
    yuklenici_tel = (data.get("yuklenici_tel") or "0212 000 00 00").strip()
    yuklenici_mail = (data.get("yuklenici_mail") or "info@ornekfirma.com").strip()
    muhatap = (data.get("muhatap") or "T.C. BELEDİYE BAŞKANLIĞI İMAR MÜDÜRLÜĞÜ").strip()
    muhatap_adres = (data.get("muhatap_adres") or "İstanbul").strip()
    il = (data.get("il") or "İstanbul").strip()
    ilce = (data.get("ilce") or "Avcılar").strip()
    ada_parsel = (data.get("ada_parsel") or "100 Ada 1 Parsel").strip()
    noter_sozlesme = (data.get("noter_sozlesme") or "Üsküdar Noterliği sözleşmesi").strip()
    tutar_str, tutar_yazi = format_tutar(data.get("tutar") or "2500000")
    if data.get("tutar_yazi"):
        tutar_yazi = data["tutar_yazi"].strip()
    prim_str, _ = format_tutar(data.get("prim") or "125000")

    if tpl_id == "euler_hermes_kefalet":
        # Sayfa 1: Teyit Yazisi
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
            f"(Yalnız / {tutar_yazi}) tutarındaki bu Kesin ve Süresiz Kefalet Senedinin "
            f"yetkili kişiler tarafından e-imza ile imzalandığını ve Euler Hermes Sigorta A.Ş. "
            f"tarafından verildiğini teyit ederiz."
        )
        _write_box(p1, (42, 384, 574, 462), body1, "calibri_i", 11.5, align=0)

        # Sayfa 2: Kesin ve Suresiz Kefalet Senedi
        p2 = doc[1]
        _redact_zones(p2, [
            (120, 128, 250, 147),
            (120, 150, 250, 169),
            (90, 226, 510, 249),
            (30, 297, 578, 506),
        ])
        _write_box(p2, (120, 129, 250, 146), police_no, "calibri_i", 11)
        _write_box(p2, (120, 151, 250, 168), duzenleme_tarihi, "calibri_i", 11)
        _write_box(p2, (90, 227, 510, 248), muhatap, "times_i", 12, align=1)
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
        _write_box(p2, (31, 298, 576, 505), body2, "calibri_i", 11.3, align=0)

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
            (274, 588, 380, 606),
            (466, 588, 575, 606),
            (305, 635, 385, 653),
            (494, 635, 576, 682),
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
        _write_box(p3, (161, 514, 585, 542), f": {noter_sozlesme} ile {il} İli {ilce} İlçesi {ada_parsel} taşınmazın teminatı.", "calibri_i", 9.5)
        _write_box(p3, (275, 589, 378, 605), tutar_str, "calibri_i", 10.5)
        _write_box(p3, (468, 589, 570, 605), prim_str, "calibri_i", 10.5)
        _write_box(p3, (308, 636, 382, 652), prim_str, "calibri_i", 10.5)
        _write_box(p3, (496, 636, 574, 651), prim_str, "calibri_i", 10.5)
        _write_box(p3, (496, 651, 574, 666), "0,00 TL", "calibri_i", 10.5)
        _write_box(p3, (496, 666, 574, 681), prim_str, "calibri_i", 10.5)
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
        _write_box(p4, (128, 384, 205, 400), bitis_tarihi, "calibri_i", 11)
        _write_box(p4, (57, 450, 195, 466), il.upper(), "calibri_i", 11)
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
            (52, 126, 198, 142),
            (8, 204, 570, 322),
        ])
        _write_box(p5, (63, 105, 475, 120), muhatap, "calibri", 10)
        _write_box(p5, (53, 126, 197, 141), f"{yuklenici} '", "calibri", 9.5)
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
            f"Müşterilerimizden '{yuklenici}' lehine, idarenize hitaben yazılan; "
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
            f"Geçerlilik Süresi: 365 gün\n"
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
        # Sayfa 1: Kesin ve Suresiz Kefalet Senedi
        p1 = doc[0]
        _redact_zones(p1, [
            (136, 189, 262, 244),
            (88, 258, 518, 298),
            (14, 337, 589, 408),
        ])
        _write_box(p1, (137, 190, 260, 203), police_no, "times_b", 9)
        _write_box(p1, (137, 204, 260, 217), f":{duzenleme_tarihi}", "times_b", 9)
        _write_box(p1, (137, 218, 260, 230), f":{baslangic_tarihi}", "times_b", 9)
        _write_box(p1, (137, 231, 260, 243), f":{bitis_tarihi}", "times_b", 9)
        _write_box(p1, (90, 259, 515, 297), f"{muhatap}\n{muhatap_adres}", "times_b", 13, align=1)
        body1 = (
            f"yapının/yapıların bulunduğu parsellerde yapım işini üstlenen '{yuklenici}' şirketinin "
            f"{il} İli {ilce} İlçesi {ada_parsel} yere yapı ruhsatı teminatı için yapı müteahhidince "
            f"yapı ruhsatı alınmadan önce yaklaşık maliyet bedelinin %6'sı kadar teminatı olarak idarenize "
            f"vermek zorunda olduğu kesin teminat tutarı olan azami {tutar_str} ({tutar_yazi}) RAY KEFALET "
            f"SİGORTA A.Ş. garanti"
        )
        _write_box(p1, (15, 338, 588, 407), body1, "times", 11, align=0)

        # Sayfa 2: Police Ozeti
        p2 = doc[1]
        _redact_zones(p2, [
            (27, 105, 116, 124),
            (331, 105, 492, 124),
            (156, 288, 572, 400),
            (156, 473, 572, 492),
            (274, 561, 366, 581),
            (467, 563, 552, 580),
            (501, 639, 566, 656),
        ])
        _write_box(p2, (28, 106, 115, 123), police_no, "times", 10.5)
        _write_box(p2, (332, 106, 490, 123), f"{duzenleme_yeri} {duzenleme_tarihi} - 10:00", "times", 10.5)
        _write_box(p2, (157, 289, 570, 303), f": {yuklenici}", "times", 10.5)
        _write_box(p2, (157, 310, 570, 324), f": {yuklenici_tel}", "times", 10.5)
        _write_box(p2, (157, 325, 570, 339), f": {yuklenici_mail}", "times", 10.5)
        _write_box(p2, (157, 353, 570, 367), f": {vergi_dairesi}", "times", 10.5)
        _write_box(p2, (157, 368, 570, 382), f": {vkn}", "times", 10.5)
        _write_box(p2, (157, 385, 570, 399), f": {muhatap}", "times", 10.5)
        _write_box(p2, (157, 474, 570, 490), f": {muhatap}", "times", 10.5)
        _write_box(p2, (275, 562, 365, 580), tutar_str, "times", 10.5)
        _write_box(p2, (468, 564, 550, 579), prim_str, "times", 10.5)
        _write_box(p2, (502, 640, 565, 655), prim_str, "times", 10.5)

    elif tpl_id == "neova_sigorta":
        p1 = doc[0]
        _cover_and_write(p1, (140, 76, 212, 91), police_no, "arial_b", 8.5)
        _cover_and_write(p1, (122, 111, 200, 124), baslangic_tarihi, "arial_b", 8.5)
        _cover_and_write(p1, (274, 111, 355, 124), bitis_tarihi, "arial_b", 8.5)
        _cover_and_write(p1, (24, 323, 295, 340), yuklenici, "arial_b", 9)
        _cover_and_write(p1, (115, 339, 295, 384), f": {yuklenici_tel}\n: {yuklenici_mail}\n: {vkn}", "arial", 8.5)
        _cover_and_write(p1, (24, 408, 305, 426), muhatap, "arial_b", 9)
        _cover_and_write(p1, (335, 323, 575, 340), yuklenici, "arial_b", 9)
        _cover_and_write(
            p1,
            (410, 339, 575, 434),
            f": {yuklenici_tel}\n: {yuklenici_mail}\n: {vkn}\n: {vergi_dairesi}\n: {yuklenici_adres}",
            "arial",
            8.5,
        )
        _cover_and_write(p1, (112, 480, 480, 520), f": {ada_parsel}\n: {ada_parsel} Yapı Ruhsatı Teminatı", "arial", 9)
        _cover_and_write(p1, (310, 564, 435, 583), tutar_str, "arial", 9.5, align=2)
        _cover_and_write(p1, (485, 564, 570, 583), prim_str, "arial", 9.5, align=2)
        _cover_and_write(p1, (118, 652, 345, 670), f"{duzenleme_tarihi}                {prim_str}", "arial", 9)
        _cover_and_write(p1, (475, 625, 570, 673), f": {prim_str}\n: 0,00 TL\n: {prim_str}", "arial_b", 9)

        p2 = doc[1]
        _cover_and_write(p2, (132, 76, 208, 91), police_no, "arial_b", 8.5)
        _cover_and_write(p2, (482, 76, 560, 91), baslangic_tarihi, "arial_b", 8.5)
        _cover_and_write(p2, (45, 165, 550, 208), f"{muhatap}\n{muhatap_adres}", "arial_b", 10.5, align=1)
        body2 = (
            f"6306 sayılı Afet Riski Altındaki Alanların Dönüştürülmesi Hakkında Kanun ve bu Kanunun Uygulama "
            f"Yönetmeliği kapsamında gerçekleştirilecek kentsel dönüşüm projesinin yapımını üstlenen {yuklenici}'ın; "
            f"{il} İli {ilce} İlçesi {ada_parsel}'de bulunan taşınmaz üzerindeki yapı ruhsatı alınmadan önce "
            f"İdareniz {muhatap}'na vermesi gereken teminat tutarı olan {tutar_str} (Yalnız {tutar_yazi}), "
            f"NEOVA SİGORTA A.Ş. tarafından garanti edildiğinden, projenin veya yapım işinin sözleşme ve "
            f"şartname hükümlerine uygun biçimde tamamlanmaması durumunda; Protesto çekmeye, hüküm ve adı geçenin "
            f"iznini almaya gerek kalmaksızın ve {yuklenici} ile İdareniz arasında ortaya çıkacak herhangi bir "
            f"uyuşmazlık dikkate alınmaksızın, yukarıda yazılı tutarı ilk yazılı talebiniz üzerine derhal ve "
            f"gecikmeksizin İdarenize nakden ve tamamen ödeyeceğimizi, NEOVA SİGORTA A.Ş. adına ve hesabına "
            f"imza atmaya yetkili temsilcisi ve sorumlusu sıfatıyla taahhüt ve beyan ederiz. İşbu kefalet senedi "
            f"süresiz olup, tarafınızdan yazılı tazmin talebinde bulunulmadığı takdirde hükümsüz olacaktır."
        )
        _cover_and_write(p2, (24, 214, 572, 460), body2, "arial", 10.2, align=0)

    if data.get("taslak_damgasi", True):
        _add_draft_watermark(doc)

    buf = io.BytesIO()
    doc.save(buf, garbage=4, deflate=True)
    doc.close()
    return buf.getvalue()
