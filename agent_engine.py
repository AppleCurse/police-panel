import re
from pdf_engine import format_tutar


def _parse_amount(text: str) -> int | None:
    # Ornekler: "4,5 milyon", "12 milyon", "500 bin", "4.500.000 TL", "2500000"
    m_mil = re.search(r"(\d+(?:[.,]\d+)?)\s*milyon", text, re.IGNORECASE)
    if m_mil:
        val = float(m_mil.group(1).replace(",", "."))
        extra = 0
        m_bin = re.search(r"milyon\s+(\d+(?:[.,]\d+)?)\s*bin", text, re.IGNORECASE)
        if m_bin:
            extra = int(float(m_bin.group(1).replace(",", ".")) * 1000)
        return int(val * 1_000_000) + extra

    m_bin = re.search(r"(\d+(?:[.,]\d+)?)\s*bin", text, re.IGNORECASE)
    if m_bin:
        val = float(m_bin.group(1).replace(",", "."))
        return int(val * 1_000)

    m_tl = re.search(r"(\d{1,3}(?:[.\s]\d{3})+|\d{5,})\s*(?:tl|try|lira)?", text, re.IGNORECASE)
    if m_tl:
        digits = re.sub(r"\D", "", m_tl.group(1))
        if digits and len(digits) not in (10, 11):  # VKN/TCKN ile karistirma
            return int(digits)
    return None


def _tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def _suggest_rate(tutar: int) -> int:
    if tutar >= 10_000_000:
        return 3
    if tutar >= 3_000_000:
        return 8
    return 10


def run_policy_agent(prompt: str, current_data: dict) -> dict:
    text = (prompt or "").strip()
    low = text.lower()
    updates = {}
    notes = []

    # 1. Sablon secimi
    if "ray" in low:
        updates["template_id"] = "ray_sigorta"
        if not current_data.get("police_no", "").startswith("RAYK"):
            updates["police_no"] = "RAYK186600"
        notes.append("Şablon: Ray Sigorta (8 Sayfa)")
    elif "neova" in low:
        updates["template_id"] = "neova_sigorta"
        updates["police_no"] = "0930558001"
        notes.append("Şablon: Neova Katılım Sigorta (9 Sayfa)")
    elif "bina" in low:
        updates["template_id"] = "euler_hermes_bina"
        if not current_data.get("police_no", "").startswith("HE"):
            updates["police_no"] = "HE353500"
        notes.append("Şablon: Euler Hermes Bina Tamamlama (4 Sayfa)")
    elif "euler" in low or "allianz" in low:
        updates["template_id"] = "euler_hermes_kefalet"
        if not current_data.get("police_no", "").startswith("HE"):
            updates["police_no"] = "HE612600"
        notes.append("Şablon: Euler Hermes Kesin Kefalet (42 Sayfa)")

    # 2. Police No
    m_pol = re.search(r"(?:poliçe\s*no|police\s*no|no[:\s]+)\s*([A-Z0-9\-]{4,20})", text, re.IGNORECASE)
    if m_pol:
        updates["police_no"] = m_pol.group(1).upper()
        notes.append(f"Poliçe No: {updates['police_no']}")

    # 3. VKN / TCKN
    m_vkn = re.search(r"(?:vkn|vergi\s*no|tc(?:kn)?)\s*[:\-]?\s*(\d{10,11})", text, re.IGNORECASE)
    if m_vkn:
        updates["vkn"] = m_vkn.group(1)
        notes.append(f"VKN/TCKN: {updates['vkn']}")

    # 4. Muhatap / Belediye
    m_bel = re.search(
        r"([A-ZÇĞİÖŞÜa-zçğıöşü\s]+?(?:Belediyesi|Belediye\s+Başkanlığı)(?:\s+İmar(?:\s+ve\s+Şehircilik)?\s+Müdürlüğü)?)",
        text,
        re.IGNORECASE,
    )
    if m_bel:
        bel = m_bel.group(1).strip()
        bel = re.sub(r"^(?:t\.?c\.?\s+)", "", bel, flags=re.IGNORECASE)
        updates["muhatap"] = f"T.C. {_tr_upper(bel)}"
        notes.append(f"Muhatap: {updates['muhatap']}")

    # 5. Yuklenici firma
    text_no_bel = re.sub(
        r"[A-ZÇĞİÖŞÜa-zçğıöşü\s]+?(?:Belediyesi|Belediye\s+Başkanlığı)(?:\s+İmar(?:\s+ve\s+Şehircilik)?\s+Müdürlüğü)?(?:\s+için)?",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    m_firma = re.search(
        r"([A-ZÇĞİÖŞÜ0-9][A-ZÇĞİÖŞÜa-zçğıöşü0-9\s\.\-&]{1,60}?(?:LTD\.?\s*ŞTİ\.?|LİMİTED\s+ŞİRKETİ|A\.Ş\.|ANONİM\s+ŞİRKETİ|İNŞAAT))",
        text_no_bel,
        re.IGNORECASE,
    )
    if m_firma:
        firma = m_firma.group(1).strip(" ,'\"")
        updates["yuklenici"] = _tr_upper(firma)
        notes.append(f"Yüklenici: {updates['yuklenici']}")

    # 6. Ada / Parsel
    m_ap = re.search(r"(\d+\s*ada(?:\s*[-,/]?\s*\d+\s*parsel)?|\d+\s*parsel)", text, re.IGNORECASE)
    if m_ap:
        updates["ada_parsel"] = m_ap.group(1).strip().title()
        notes.append(f"Ada/Parsel: {updates['ada_parsel']}")

    # 7. Tutar ve Oran (%)
    tutar = _parse_amount(text)
    if tutar and tutar > 0:
        updates["tutar"] = str(tutar)
        fmt, yazi = format_tutar(str(tutar))
        notes.append(f"Teminat: {fmt} ({yazi})")
    else:
        tutar_str = str(current_data.get("tutar") or "0")
        digits = re.sub(r"\D", "", tutar_str)
        tutar = int(digits) if digits else 0

    m_oran = re.search(r"(?:%|yüzde\s*)(\d+(?:[.,]\d+)?)", text, re.IGNORECASE)
    if m_oran and tutar > 0:
        oran = float(m_oran.group(1).replace(",", "."))
        prim = int(tutar * oran / 100)
        updates["prim"] = str(prim)
        updates["oran"] = str(oran)
        prim_fmt, _ = format_tutar(str(prim))
        notes.append(f"Prim (%{oran:g}): {prim_fmt}")
    elif tutar > 0 and ("tutar" in updates or "oran" in low or "prim" in low):
        s_oran = _suggest_rate(tutar)
        prim = int(tutar * s_oran / 100)
        updates["prim"] = str(prim)
        updates["oran"] = str(s_oran)
        prim_fmt, _ = format_tutar(str(prim))
        notes.append(f"Önerilen Oran %{s_oran} → Prim: {prim_fmt}")

    # 8. Taslak damgasi
    if any(w in low for w in ["damgasız", "damgayı kaldır", "damgasını kaldır", "asıl olsun", "filigransız"]):
        updates["taslak_damgasi"] = False
        notes.append("Taslak filigranı kapatıldı")
    elif any(w in low for w in ["taslak olsun", "damga ekle", "filigran ekle"]):
        updates["taslak_damgasi"] = True
        notes.append("Taslak filigranı açıldı")

    # 9. Dogrulama uyarilari
    merged = {**current_data, **updates}
    warnings = []
    vkn_val = re.sub(r"\D", "", str(merged.get("vkn", "")))
    if len(vkn_val) not in (10, 11):
        warnings.append("Vergi No / TCKN 10 veya 11 haneli olmalıdır.")
    if not merged.get("muhatap", "").strip():
        warnings.append("Muhatap kurum/belediye alanı boş.")
    if not merged.get("yuklenici", "").strip():
        warnings.append("Yüklenici firma unvanı boş.")

    if not notes:
        reply = (
            "Komutunuzdan güncellenecek alan yakalayamadım. Örnek komut: "
            "'Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890'"
        )
    else:
        reply = "Güncellendi: " + " • ".join(notes)

    if warnings:
        reply += "\nKontrol Uyarıları: " + " | ".join(warnings)

    return {
        "updates": updates,
        "warnings": warnings,
        "reply": reply,
    }
