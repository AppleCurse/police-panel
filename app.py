import logging
import os
import re
from datetime import date, datetime
from typing import Annotated, Optional
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agent_engine import DEFAULT_NUMBERS, run_policy_agent
from money import calculate_premium, decimal_string, format_tutar, parse_money, parse_rate
from pdf_engine import TEMPLATES_META, generate_policy_pdf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
logger = logging.getLogger(__name__)
app = FastAPI(title="Poliçe & Kefalet Taslak Stüdyosu")
app.mount("/assets", StaticFiles(directory=os.path.join(BASE_DIR, "assets")), name="assets")
OptionalShortText = Annotated[str, Field(default="", max_length=120)]


def today_text() -> str:
    return date.today().strftime("%d/%m/%Y")


def validate_date(value: str) -> str:
    try:
        if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
            raise ValueError
        datetime.strptime(value, "%d/%m/%Y")
    except ValueError:
        raise ValueError("Geçerli bir tarih girin (GG/AA/YYYY).") from None
    return value


class DraftRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", validate_default=True)

    template_id: str = "euler_hermes_kefalet"
    metin_turu: str = Field(default="ihale", max_length=20)
    isin_adi: str = Field(default="", max_length=200)
    sozlesme_tarihi: str = Field(default="", max_length=10)
    police_no: str = Field(default="DRAFT", min_length=1, max_length=40)
    duzenleme_tarihi: str = Field(default_factory=today_text, max_length=10)
    baslangic_tarihi: str = Field(default_factory=today_text, max_length=10)
    bitis_tarihi: str = Field(default="SÜRESİZ", min_length=1, max_length=10)
    duzenleme_yeri: OptionalShortText = ""
    yuklenici: OptionalShortText = ""
    vkn: str = Field(default="", max_length=11)
    vergi_dairesi: OptionalShortText = ""
    yuklenici_adres: str = Field(default="", max_length=200)
    yuklenici_tel: str = Field(default="", max_length=30)
    yuklenici_mail: str = Field(default="", max_length=100)
    muhatap: OptionalShortText = ""
    muhatap_adres: str = Field(default="", max_length=200)
    il: OptionalShortText = ""
    ilce: OptionalShortText = ""
    ada_parsel: str = Field(default="", max_length=120)
    noter_sozlesme: str = Field(default="", max_length=200)
    tutar: str = Field(default="", max_length=40)
    tutar_yazi: Optional[str] = Field(default=None, max_length=300)
    prim: str = Field(default="", max_length=40)
    oran: Optional[str] = Field(default="5", max_length=12)
    taslak_damgasi: bool = True
    ekler_dahil: bool = False
    mevzuat_eki: bool = False

    @field_validator("metin_turu")
    @classmethod
    def valid_metin_turu(cls, value):
        if value not in ("ihale", "kentsel", "ticari"):
            raise ValueError("Metin türü 'ihale', 'kentsel' veya 'ticari' olmalıdır.")
        return value

    @field_validator("sozlesme_tarihi")
    @classmethod
    def valid_optional_contract_date(cls, value):
        if not value:
            return ""
        return validate_date(value)

    @field_validator("template_id")
    @classmethod
    def known_template(cls, value):
        if value not in TEMPLATES_META:
            raise ValueError("Geçerli bir şablon seçin.")
        return value

    @field_validator("*")
    @classmethod
    def no_control_characters(cls, value):
        if isinstance(value, str) and any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("Alanlar satır sonu veya kontrol karakteri içeremez.")
        return value

    @field_validator("vkn")
    @classmethod
    def valid_tax_number(cls, value):
        if not value:
            return ""
        if not re.fullmatch(r"[0-9]{10,11}", value):
            raise ValueError("Vergi No / TCKN yalnızca 10 veya 11 rakamdan oluşmalıdır.")
        return value

    @field_validator("duzenleme_tarihi", "baslangic_tarihi")
    @classmethod
    def valid_date(cls, value):
        return validate_date(value)

    @field_validator("bitis_tarihi")
    @classmethod
    def valid_end_date(cls, value):
        if value.replace("i", "İ").replace("ı", "I").upper() in ("SÜRESİZ", "SURESIZ"):
            return "SÜRESİZ"
        return validate_date(value)

    @field_validator("tutar", "prim")
    @classmethod
    def valid_money(cls, value):
        if not value:
            return ""
        return decimal_string(parse_money(value))

    @field_validator("oran")
    @classmethod
    def valid_rate(cls, value):
        if value is None or not str(value).strip():
            return None
        return decimal_string(parse_rate(value))

    @model_validator(mode="after")
    def consistent_fields(self):
        if self.bitis_tarihi != "SÜRESİZ":
            if not TEMPLATES_META[self.template_id]["allows_end_date"]:
                raise ValueError("Seçilen şablon süresiz kefalet içindir; bitiş tarihi SÜRESİZ olmalıdır.")
            if datetime.strptime(self.bitis_tarihi, "%d/%m/%Y") < datetime.strptime(self.baslangic_tarihi, "%d/%m/%Y"):
                raise ValueError("Bitiş tarihi başlangıç tarihinden önce olamaz.")
        if self.tutar_yazi and self.tutar:
            if self.tutar_yazi.casefold() != format_tutar(self.tutar)[1].casefold():
                raise ValueError("Yazıyla tutar, rakamsal tutarla uyuşmuyor. Yazıyla tutar otomatik hesaplanır.")
        elif self.tutar_yazi and not self.tutar:
            raise ValueError("Yazıyla tutar belirtildiğinde rakamsal tutar da girilmelidir.")
        return self


class AgentRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    prompt: str = Field(min_length=1, max_length=3000)
    current_data: dict = Field(default_factory=lambda: DraftRequest().model_dump())
    history: list[dict] = Field(default_factory=list, max_length=12)

    @field_validator("current_data", mode="before")
    @classmethod
    def bounded_partial_form(cls, value):
        if not isinstance(value, dict) or len(value) > len(DraftRequest.model_fields):
            raise ValueError("Geçerli bir form nesnesi gönderin.")
        cleaned = {}
        for key, item in value.items():
            if key not in DraftRequest.model_fields:
                raise ValueError("Formda tanınmayan bir alan var.")
            if key in ("taslak_damgasi", "ekler_dahil"):
                if not isinstance(item, bool):
                    raise ValueError("Onay kutusu alanı açık veya kapalı olmalıdır.")
            elif item is None and key in ("oran", "tutar_yazi"):
                pass
            elif not isinstance(item, str) or len(item) > 300:
                raise ValueError("Form alanları en fazla 300 karakterlik metin olmalıdır.")
            if isinstance(item, str):
                if any(ord(char) < 32 or ord(char) == 127 for char in item):
                    raise ValueError("Form alanları kontrol karakteri içeremez.")
                item = item.strip()
            cleaned[key] = item
        return cleaned


@app.get("/")
def home():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/api/templates")
def get_templates():
    return {"templates": [{**meta, "default_police_no": DEFAULT_NUMBERS[key]} for key, meta in TEMPLATES_META.items()]}


@app.get("/api/defaults")
def get_defaults():
    return DraftRequest().model_dump()


@app.get("/api/format-tutar")
def api_format_tutar(tutar: str = Query(default="", max_length=40), oran: Optional[str] = Query(default=None, max_length=12)):
    if not tutar.strip():
        return {"formatted": "", "yazi": "Teminat tutarı girilmedi", "amount": "", "prim": ""}
    try:
        amount = parse_money(tutar)
        formatted, words = format_tutar(amount)
        result = {"formatted": formatted, "yazi": words, "amount": decimal_string(amount)}
        if oran is not None and oran.strip():
            rate = parse_rate(oran)
            premium = calculate_premium(amount, rate)
            result.update(prim=decimal_string(premium), prim_formatted=format_tutar(premium)[0], oran=decimal_string(rate))
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/agent")
def api_agent(req: AgentRequest):
    return run_policy_agent(req.prompt, req.current_data, history=req.history)


def create_pdf(req: DraftRequest) -> bytes:
    try:
        return generate_policy_pdf(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("PDF üretimi başarısız")
        raise HTTPException(status_code=500, detail="PDF üretilemedi. Şablon ve font dosyalarını kontrol edin; ayrıntılar sunucu günlüğünde.") from None


def pdf_headers(disposition: str) -> dict:
    return {
        "Content-Disposition": disposition,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }


@app.post("/api/preview")
def preview_pdf(req: DraftRequest):
    return Response(
        content=create_pdf(req),
        media_type="application/pdf",
        headers=pdf_headers('inline; filename="taslak_onizleme.pdf"'),
    )


@app.post("/api/download")
def download_pdf(req: DraftRequest):
    safe_no = "".join(char for char in req.police_no if char.isalnum() or char in "-_") or "taslak"
    filename = f"{req.template_id}_{safe_no}.pdf"
    ascii_no = safe_no.encode("ascii", "ignore").decode() or "taslak"
    fallback = f"{req.template_id}_{ascii_no}.pdf"
    disposition = f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
    return Response(content=create_pdf(req), media_type="application/pdf", headers=pdf_headers(disposition))
