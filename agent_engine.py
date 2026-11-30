import re
from decimal import Decimal

from money import calculate_premium, decimal_string, format_tutar, parse_money, parse_rate

NUMBER = r"[-+]?(?:[0-9]{1,3}(?: [0-9]{3})+|[0-9]+)(?:[.,][0-9]+)*"
AMOUNT = rf"{NUMBER}(?:\s*(?:milyar|milyon|bin)(?:\s+{NUMBER}\s*bin)?)?"
CURRENCY = r"(?:TL|TRY|₺|Türk\s+lirası|lira)"
DEFAULT_NUMBERS = {
    "euler_hermes_kefalet": "DRAFT",
    "euler_hermes_bina": "DRAFT",
    "ray_sigorta": "DRAFT",
    "neova_sigorta": "DRAFT",
}


def _tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def _scaled_amount(text: str) -> Decimal:
    match = re.fullmatch(
        rf"({NUMBER})\s*(milyar|milyon|bin)(?:\s+({NUMBER})\s*bin)?",
        text.strip(),
        re.IGNORECASE,
    )
    if not match:
        return parse_money(text)
    scale = {"milyar": 1_000_000_000, "milyon": 1_000_000, "bin": 1_000}[match.group(2).lower()]
    amount = parse_money(match.group(1)) * scale
    if match.group(3):
        amount += parse_money(match.group(3)) * 1000
    return parse_money(amount)


def _parse_amount(text: str) -> Decimal | None:
    # Kimlik, poliçe, parsel ve tarih numaraları para olarak yorumlanmaz.
    labeled = re.search(rf"\b(?:teminat(?:\s+tutarı)?|tutar)\s*[:=]?\s*({AMOUNT})(?![\w.,/])", text, re.IGNORECASE)
    if labeled:
        return _scaled_amount(labeled.group(1))
    scaled = re.search(
        rf"(?<![\w.,/])({NUMBER}\s*(?:milyar|milyon|bin)(?:\s+{NUMBER}\s*bin)?)(?!\w)",
        text,
        re.IGNORECASE,
    )
    if scaled:
        return _scaled_amount(scaled.group(1))
    currency = re.search(rf"(?<![\w.,/])({NUMBER})\s*{CURRENCY}(?!\w)", text, re.IGNORECASE)
    if currency:
        return parse_money(currency.group(1))
    if re.fullmatch(NUMBER, text.strip()):
        return parse_money(text)
    return None


def run_policy_agent(prompt: str, current_data: dict) -> dict:
    text = (prompt or "").strip()
    low = text.replace("İ", "i").replace("I", "ı").lower()
    updates = {}
    notes = []
    warnings = []

    # 1. Şablon seçimi; kullanıcının kendi poliçe numarası korunur.
    template = None
    if re.search(r"\bray\s+sigorta\b|\bray\s+(?:şablon|tasla[ğk])|^ray$", low):
        template = "ray_sigorta"
    elif re.search(r"\bneova\b", low):
        template = "neova_sigorta"
    elif re.search(r"\bbina\s+tamamlama\b|^bina$", low):
        template = "euler_hermes_bina"
    elif re.search(r"\beuler\b|\ballianz\b", low):
        template = "euler_hermes_kefalet"
    if template:
        updates["template_id"] = template
        if not current_data.get("police_no") or current_data["police_no"] in DEFAULT_NUMBERS.values():
            updates["police_no"] = DEFAULT_NUMBERS[template]
        notes.append("Şablon seçimi güncellendi")

    # 2. Poliçe numarası; adreslerdeki 'No:' ifadeleri eşleşmez.
    m_pol = re.search(
        r"\b(?:poli[çc]e\s*(?:no(?:su)?|numarası)|teminat\s*no)\s*[:\-]?\s*([A-ZÇĞİÖŞÜ0-9_\-]{1,40})(?!\w)",
        text,
        re.IGNORECASE,
    )
    if m_pol:
        updates["police_no"] = _tr_upper(m_pol.group(1))
        notes.append(f"Poliçe No: {updates['police_no']}")

    # 3. VKN / TCKN
    m_vkn = re.search(r"\b(?:vkn|vergi\s*no|tckn|tc(?:\s*kimlik)?)\s*[:\-]?\s*([0-9]{10,11})(?![0-9])", text, re.IGNORECASE)
    if m_vkn:
        updates["vkn"] = m_vkn.group(1)
        notes.append(f"VKN/TCKN: {updates['vkn']}")

    # 4. Muhatap / belediye
    m_bel = re.search(
        r"(?:T\.?\s*C\.?\s*)?((?:[0-9]+\s+)?[A-ZÇĞİÖŞÜa-zçğıöşü][\w-]*(?:\s+Büyükşehir)?\s+"
        r"(?:Belediyesi|Belediye\s+Başkanlığı)(?:\s+İmar(?:\s+ve\s+Şehircilik)?\s+Müdürlüğü)?)",
        text,
        re.IGNORECASE,
    )
    if m_bel:
        updates["muhatap"] = f"T.C. {_tr_upper(m_bel.group(1))}"
        notes.append(f"Muhatap: {updates['muhatap']}")
        if updates["muhatap"] != current_data.get("muhatap"):
            warnings.append("Muhatap adresini ve taşınmazın il/ilçe bilgisini ayrıca kontrol edin; otomatik değiştirilmedi.")

    # 5. Önce tam şirket unvanı aranır; 'İnşaat' sözcüğünde kesilmez.
    company_text = text[:m_bel.start()] + " " + text[m_bel.end():] if m_bel else text
    segments = re.split(r"\b(?:için|adına|yüklenici|firma|firması)\b|[,;\n:]", company_text, flags=re.IGNORECASE)
    legal_suffix = r"(?:LTD\.?\s*ŞTİ\.?|LİMİTED\s+ŞİRKETİ|A\.\s*Ş\.|ANONİM\s+ŞİRKETİ)"
    name = r"([A-ZÇĞİÖŞÜ0-9][A-ZÇĞİÖŞÜa-zçğıöşü0-9\s.\-&]{1,110}?"
    company = None
    for suffix in [legal_suffix, r"İNŞAAT\b"]:
        for segment in segments:
            match = re.search(name + suffix + ")", segment.strip(), re.IGNORECASE)
            if match:
                company = match.group(1).strip(" ,'\"")
                break
        if company:
            break
    if company:
        updates["yuklenici"] = _tr_upper(company)
        notes.append(f"Yüklenici: {updates['yuklenici']}")

    # 6. Ada / parsel
    m_ap = re.search(r"\b([0-9]+\s*ada(?:\s*[-,/]?\s*[0-9]+\s*parsel)?|[0-9]+\s*parsel)\b", text, re.IGNORECASE)
    if m_ap:
        updates["ada_parsel"] = m_ap.group(1).strip().title()
        notes.append(f"Ada/Parsel: {updates['ada_parsel']}")

    # 7. Tutar ve prim; para işlemleri kuruş hassasiyetinde yapılır.
    premium_match = re.search(rf"\b(?:toplam\s+)?prim(?:\s+tutarı)?\s*[:=]?\s*({AMOUNT})(?:\s*{CURRENCY})?(?![\w.,/])", text, re.IGNORECASE)
    amount_text = text
    if premium_match:
        amount_text = text[:premium_match.start()] + " " + text[premium_match.end():]
    for pattern in [
        r"\b(?:vkn|tckn|vergi\s*no|tc(?:\s*kimlik)?)\s*[:\-]?\s*[0-9]+",
        r"\b(?:poli[çc]e\s*(?:no(?:su)?|numarası)|teminat\s*no)\s*[:\-]?\s*[\w-]+",
    ]:
        amount_text = re.sub(pattern, " ", amount_text, flags=re.IGNORECASE)
    amount = None
    try:
        amount = _parse_amount(amount_text)
        if amount is not None:
            updates["tutar"] = decimal_string(amount)
            fmt, words = format_tutar(amount)
            notes.append(f"Teminat: {fmt} ({words})")
        else:
            amount = parse_money(current_data.get("tutar") or "0")
    except ValueError as exc:
        warnings.append(str(exc))

    rate_match = re.search(r"(?:%\s*|yüzde\s*)([-+]?[0-9]+(?:[.,][0-9]+)?)", text, re.IGNORECASE)
    try:
        if premium_match:
            premium = _scaled_amount(premium_match.group(1))
            updates["prim"] = decimal_string(premium)
            updates["oran"] = None
            notes.append(f"Manuel prim: {format_tutar(premium)[0]}")
        elif amount is not None and (rate_match or "tutar" in updates or re.search(r"\bprim\b|\boran\b", low)):
            rate_text = rate_match.group(1) if rate_match else current_data.get("oran")
            if rate_text is not None:
                rate = parse_rate(rate_text)
                premium = calculate_premium(amount, rate)
                updates["prim"] = decimal_string(premium)
                updates["oran"] = decimal_string(rate)
                notes.append(f"Prim (%{decimal_string(rate)}): {format_tutar(premium)[0]}")
            elif "tutar" in updates:
                warnings.append("Manuel prim korunmuştur. Yeni teminat tutarı için primi kontrol edin veya bir oran belirtin.")
    except ValueError as exc:
        warnings.append(str(exc))

    # 8. Büyük filigran isteğe bağlıdır; kalıcı taslak uyarısı kaldırılamaz.
    if any(word in low for word in ["damgasız", "damgayı kaldır", "damgasını kaldır", "filigransız"]):
        updates["taslak_damgasi"] = False
        notes.append("Büyük filigran kapatıldı; kalıcı TASLAK uyarısı korunur")
    elif any(word in low for word in ["taslak olsun", "damga ekle", "filigran ekle"]):
        updates["taslak_damgasi"] = True
        notes.append("Taslak filigranı açıldı")
    if "asıl olsun" in low:
        warnings.append("Bu uygulama yalnızca taslak üretir; resmi poliçe veya geçerli e-imza oluşturmaz.")

    # 9. Doğrulama uyarıları
    merged = {**current_data, **updates}
    if not re.fullmatch(r"[0-9]{10,11}", str(merged.get("vkn") or "")):
        warnings.append("Vergi No / TCKN 10 veya 11 haneli olmalıdır.")
    if not str(merged.get("muhatap") or "").strip():
        warnings.append("Muhatap kurum/belediye alanı boş.")
    if not str(merged.get("yuklenici") or "").strip():
        warnings.append("Yüklenici firma unvanı boş.")
    if not notes:
        reply = (
            "Güncellenecek alan bulunamadı. Örnek: "
            "'Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890'"
        )
    else:
        reply = "Güncellendi: " + " • ".join(notes)
    if warnings:
        reply += "\nKontrol Uyarıları: " + " | ".join(warnings)
    return {"updates": updates, "warnings": warnings, "reply": reply}
