import json
import os
import re
import urllib.error
import urllib.request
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

DEFAULT_CF_AI_AGENT_URL = "https://kefaletim-talep.vercel.app/api/ai-fill"
VALID_TEMPLATES = set(DEFAULT_NUMBERS.keys())
VALID_METIN_TURLERI = {"ihale", "kentsel"}
ALLOWED_UPDATE_FIELDS = {
    "template_id",
    "metin_turu",
    "isin_adi",
    "sozlesme_tarihi",
    "police_no",
    "duzenleme_tarihi",
    "baslangic_tarihi",
    "bitis_tarihi",
    "duzenleme_yeri",
    "yuklenici",
    "vkn",
    "vergi_dairesi",
    "yuklenici_adres",
    "yuklenici_tel",
    "yuklenici_mail",
    "muhatap",
    "muhatap_adres",
    "il",
    "ilce",
    "ada_parsel",
    "noter_sozlesme",
    "tutar",
    "oran",
    "prim",
    "taslak_damgasi",
    "ekler_dahil",
}
CRITICAL_FIELDS = [
    ("yuklenici", "Yüklenici / Firma Unvanı"),
    ("vkn", "Vergi No / TCKN"),
    ("muhatap", "Muhatap Kurum / İşveren"),
    ("isin_adi", "İhale / İşin Adı"),
    ("tutar", "Teminat Tutarı"),
]

POLICE_SYSTEM_PROMPT = (
    "Sen Türkiye kefalet sigortası ve teminat mektubu taslak ajansısın. "
    "Kullanıcının serbest Türkçe metninden yalnızca açıkça belirtilen poliçe/kefalet alanlarını çıkar. "
    "ASLA uydurma VKN, adres, telefon, tutar veya tarih üretme. "
    "Şablonlar (template_id): euler_hermes_kefalet, euler_hermes_bina, ray_sigorta, neova_sigorta. "
    "Metin türü (metin_turu): 'ihale' veya 'kentsel'. "
    "Alanlar: template_id, metin_turu, isin_adi, sozlesme_tarihi (GG/AA/YYYY), police_no, duzenleme_tarihi (GG/AA/YYYY), "
    "baslangic_tarihi (GG/AA/YYYY), bitis_tarihi (GG/AA/YYYY veya SÜRESİZ), duzenleme_yeri, yuklenici, vkn, vergi_dairesi, "
    "yuklenici_adres, yuklenici_tel, yuklenici_mail, muhatap, muhatap_adres, il, ilce, ada_parsel, noter_sozlesme, "
    "tutar (rakam), oran (yüzde sayısı), prim (rakam). "
    "Yalnızca geçerli JSON nesnesi döndür: "
    '{"updates":{"alan":"değer"},"reply":"Doldurulan alanların kısa Türkçe özeti ve varsa eksik kritik alan sorusu."}'
)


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


def _is_empty(value) -> bool:
    if value is None:
        return True
    s = str(value).strip()
    if not s:
        return True
    return s.lower() in {"—", "-", "yok", "belirtilmemiş", "belirtilmemis", "null", "none", "n/a"}


def _compute_warnings_and_missing(merged: dict) -> tuple[list[str], list[dict]]:
    warnings = []
    missing = []
    vkn_val = str(merged.get("vkn") or "").strip()
    if not re.fullmatch(r"[0-9]{10,11}", vkn_val):
        warnings.append("Vergi No / TCKN 10 veya 11 haneli olmalıdır.")
    for key, label in CRITICAL_FIELDS:
        if _is_empty(merged.get(key)):
            missing.append({"key": key, "label": label})
            if key == "muhatap":
                warnings.append("Muhatap kurum/belediye alanı boş.")
            elif key == "yuklenici":
                warnings.append("Yüklenici firma unvanı boş.")
    return warnings, missing


def _extract_json_from_text(raw: str) -> dict | None:
    text = re.sub(r"<think>[\s\S]*?</think>", "", raw or "", flags=re.IGNORECASE).strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"```\s*$", "", text, flags=re.IGNORECASE).strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_str = False
    escaped = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start : idx + 1])
                    if isinstance(obj, dict):
                        return obj
                except ValueError:
                    return None
    return None


def _http_post_json(url: str, body: dict, headers: dict | None = None, timeout: float = 25.0) -> dict:
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req_headers = {"Content-Type": "application/json", "User-Agent": "PolicePanelAgent/2.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=payload, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def _call_openai_backup(base_url: str, api_key: str, model: str, messages: list[dict]) -> dict | None:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    data = _http_post_json(
        endpoint,
        {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
        },
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=20.0,
    )
    choices = data.get("choices") or []
    if not choices:
        return None
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        return _extract_json_from_text(content)
    return None


def _apply_control_directives(text: str, low: str, updates: dict, notes: list[str], warnings: list[str]):
    if any(word in low for word in ["damgasız", "damgayı kaldır", "damgasını kaldır", "filigransız"]):
        updates["taslak_damgasi"] = False
        notes.append("Büyük filigran kapatıldı")
    elif any(word in low for word in ["taslak olsun", "damga ekle", "filigran ekle"]):
        updates["taslak_damgasi"] = True
        notes.append("Taslak filigranı açıldı")
    if any(phrase in low for phrase in ["ekleri ekle", "ekler dahil", "42 sayfa"]):
        updates["ekler_dahil"] = True
        notes.append("Ekler (10–42. sayfalar) dahil edildi")
    elif any(phrase in low for phrase in ["ekleri çıkar", "ekler hariç", "sadece taslak", "9 sayfa"]):
        updates["ekler_dahil"] = False
        notes.append("Yalnızca ana 9 sayfa seçildi")
    if "asıl olsun" in low:
        warnings.append("Bu uygulama yalnızca taslak üretir; resmi poliçe veya geçerli e-imza oluşturmaz.")


def _sanitize_ai_updates(raw_updates: dict, current_data: dict, prompt: str) -> tuple[dict, list[str]]:
    updates: dict = {}
    warnings: list[str] = []
    if not isinstance(raw_updates, dict):
        return updates, warnings

    for key, val in raw_updates.items():
        if key not in ALLOWED_UPDATE_FIELDS or _is_empty(val):
            continue
        if key in ("taslak_damgasi", "ekler_dahil"):
            if isinstance(val, bool):
                updates[key] = val
            continue
        sval = str(val).strip()
        if key == "template_id":
            if sval in VALID_TEMPLATES:
                updates[key] = sval
        elif key == "metin_turu":
            if sval.lower() in VALID_METIN_TURLERI:
                updates[key] = sval.lower()
        elif key == "vkn":
            digits = re.sub(r"\D", "", sval)
            if re.fullmatch(r"[0-9]{10,11}", digits):
                updates[key] = digits
        elif key in ("tutar", "prim"):
            try:
                updates[key] = decimal_string(parse_money(sval))
            except ValueError:
                pass
        elif key == "oran":
            try:
                updates[key] = decimal_string(parse_rate(sval))
            except ValueError:
                pass
        else:
            updates[key] = sval

    # Manuel prim veya oran tutarlılığını Decimal hassasiyetiyle garantile.
    low = prompt.replace("İ", "i").replace("I", "ı").lower()
    explicit_rate = "oran" in updates or bool(re.search(r"(?:%\s*|yüzde\s*)[-+]?[0-9]+", low))
    explicit_prim = bool(re.search(r"\b(?:toplam\s+)?prim(?:\s+tutarı)?\s*[:=]?", low))

    if explicit_prim and not explicit_rate and "prim" in updates:
        updates["oran"] = None
    else:
        tutar_raw = updates.get("tutar", current_data.get("tutar"))
        oran_raw = updates.get("oran", current_data.get("oran"))
        if not _is_empty(tutar_raw) and oran_raw is not None and not _is_empty(oran_raw):
            try:
                amt = parse_money(str(tutar_raw))
                rate = parse_rate(str(oran_raw))
                if ("tutar" in updates or "oran" in updates) and amt >= 0:
                    updates["prim"] = decimal_string(calculate_premium(amt, rate))
            except ValueError as exc:
                warnings.append(str(exc))

    if "template_id" in updates and not current_data.get("police_no") and "police_no" not in updates:
        updates["police_no"] = DEFAULT_NUMBERS[updates["template_id"]]

    return updates, warnings


def _run_local_regex_agent(prompt: str, current_data: dict) -> dict:
    text = (prompt or "").strip()
    low = text.replace("İ", "i").replace("I", "ı").lower()
    updates: dict = {}
    notes: list[str] = []
    warnings: list[str] = []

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
    company_text = text[: m_bel.start()] + " " + text[m_bel.end() :] if m_bel else text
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
        amount_text = text[: premium_match.start()] + " " + text[premium_match.end() :]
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
            raw_cur = str(current_data.get("tutar") or "").strip()
            amount = parse_money(raw_cur) if raw_cur else None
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
            if rate_text is not None and str(rate_text).strip():
                rate = parse_rate(rate_text)
                premium = calculate_premium(amount, rate)
                updates["prim"] = decimal_string(premium)
                updates["oran"] = decimal_string(rate)
                notes.append(f"Prim (%{decimal_string(rate)}): {format_tutar(premium)[0]}")
            elif "tutar" in updates:
                warnings.append("Manuel prim korunmuştur. Yeni teminat tutarı için primi kontrol edin veya bir oran belirtin.")
    except ValueError as exc:
        warnings.append(str(exc))

    _apply_control_directives(text, low, updates, notes, warnings)

    merged = {**current_data, **updates}
    extra_warnings, missing_fields = _compute_warnings_and_missing(merged)
    for w in extra_warnings:
        if w not in warnings:
            warnings.append(w)

    if not notes:
        reply = (
            "Güncellenecek alan bulunamadı. Örnek: "
            "'Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890'"
        )
    else:
        reply = "Güncellendi: " + " • ".join(notes)
    if warnings:
        reply += "\nKontrol Uyarıları: " + " | ".join(warnings)
    return {
        "updates": updates,
        "warnings": warnings,
        "missing_fields": missing_fields,
        "reply": reply,
        "provider": "local-regex",
        "model": "deterministic",
        "fallback_used": True,
    }


def run_policy_agent(prompt: str, current_data: dict, history: list | None = None) -> dict:
    text = (prompt or "").strip()
    if not text:
        return {
            "updates": {},
            "warnings": [],
            "missing_fields": [],
            "reply": "Lütfen doldurulacak taslak bilgilerini yazın.",
            "provider": "none",
            "model": "none",
            "fallback_used": False,
        }

    # Test ortamında veya çevrimdışı modda hızlı yerel çözümleyici kullan.
    if os.getenv("AGENT_OFFLINE_ONLY") == "1":
        return _run_local_regex_agent(text, current_data)

    clean_history = []
    for item in (history or [])[-6:]:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            clean_history.append({"role": item["role"], "content": item["content"][:1500]})

    # 1) Birincil: Cloudflare Workers AI Ağ Geçidi
    cf_url = os.getenv("CF_AI_AGENT_URL", DEFAULT_CF_AI_AGENT_URL).strip()
    if cf_url:
        try:
            res = _http_post_json(
                cf_url,
                {
                    "mode": "police_panel",
                    "message": text,
                    "history": clean_history,
                    "current_state": current_data,
                },
                timeout=25.0,
            )
            if res.get("ok") and isinstance(res.get("updates"), dict):
                updates, extra_w = _sanitize_ai_updates(res["updates"], current_data, text)
                notes: list[str] = []
                low = text.replace("İ", "i").replace("I", "ı").lower()
                _apply_control_directives(text, low, updates, notes, extra_w)
                merged = {**current_data, **updates}
                warnings, missing = _compute_warnings_and_missing(merged)
                for w in extra_w:
                    if w not in warnings:
                        warnings.append(w)
                reply = str(res.get("reply") or "").strip() or (
                    f"{len(updates)} taslak alanı güncellendi." if updates else "Metinden yeni alan bulunamadı."
                )
                return {
                    "updates": updates,
                    "warnings": warnings,
                    "missing_fields": missing,
                    "reply": reply,
                    "provider": str(res.get("provider") or "cloudflare-ai"),
                    "model": str(res.get("model") or "@cf/mistralai/mistral-small-3.1-24b-instruct"),
                    "fallback_used": bool(res.get("fallback_used", False)),
                }
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            pass

    # 2) Yedek OpenAI uyumlu API'ler (ortam değişkeni tanımlıysa)
    compact_state = {k: v for k, v in current_data.items() if not _is_empty(v)}
    messages = [
        {"role": "system", "content": POLICE_SYSTEM_PROMPT + f"\nMevcut dolu alanlar: {json.dumps(compact_state, ensure_ascii=False)}"},
        *clean_history,
        {"role": "user", "content": text},
    ]
    backup_candidates: list[tuple[str, str, str, str]] = []
    if os.getenv("BACKUP_LLM_BASE_URL") and os.getenv("BACKUP_LLM_API_KEY"):
        backup_candidates.append(
            ("backup-custom", os.environ["BACKUP_LLM_BASE_URL"], os.environ["BACKUP_LLM_API_KEY"], os.getenv("BACKUP_LLM_MODEL", "gpt-4o-mini"))
        )
    if os.getenv("GROQ_API_KEY"):
        backup_candidates.append(
            ("groq-backup", "https://api.groq.com/openai/v1", os.environ["GROQ_API_KEY"], os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
        )
    if os.getenv("OPENROUTER_API_KEY"):
        backup_candidates.append(
            ("openrouter-backup", "https://openrouter.ai/api/v1", os.environ["OPENROUTER_API_KEY"], os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"))
        )
    if os.getenv("OPENAI_API_KEY"):
        backup_candidates.append(
            ("openai-backup", "https://api.openai.com/v1", os.environ["OPENAI_API_KEY"], os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
        )

    for prov_name, base_url, api_key, model_name in backup_candidates:
        try:
            parsed = _call_openai_backup(base_url, api_key, model_name, messages)
            if parsed and isinstance(parsed.get("updates"), dict):
                updates, extra_w = _sanitize_ai_updates(parsed["updates"], current_data, text)
                notes = []
                low = text.replace("İ", "i").replace("I", "ı").lower()
                _apply_control_directives(text, low, updates, notes, extra_w)
                merged = {**current_data, **updates}
                warnings, missing = _compute_warnings_and_missing(merged)
                for w in extra_w:
                    if w not in warnings:
                        warnings.append(w)
                reply = str(parsed.get("reply") or "").strip() or f"{len(updates)} taslak alanı güncellendi."
                return {
                    "updates": updates,
                    "warnings": warnings,
                    "missing_fields": missing,
                    "reply": reply,
                    "provider": prov_name,
                    "model": model_name,
                    "fallback_used": True,
                }
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            continue

    # 3) Son güvenlik ağı: yerel kural tabanlı çözümleyici
    return _run_local_regex_agent(text, current_data)
