import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from typing import Optional

from pdf_engine import TEMPLATES_META, generate_policy_pdf, format_tutar
from agent_engine import run_policy_agent

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = FastAPI(title="Resmi Poliçe & Kefalet Taslak Stüdyosu")


class DraftRequest(BaseModel):
    template_id: str = "euler_hermes_kefalet"
    police_no: str = "HE612600"
    duzenleme_tarihi: str = "29/11/2026"
    baslangic_tarihi: str = "29/11/2026"
    bitis_tarihi: str = "SÜRESİZ"
    duzenleme_yeri: str = "İSTANBUL"
    yuklenici: str = "ÖRNEK İNŞAAT SANAYİ VE TİCARET LTD. ŞTİ."
    vkn: str = "1234567890"
    vergi_dairesi: str = "MARMARA KURUMLAR"
    yuklenici_adres: str = "Merkez Mah. Atatürk Cad. No:10 İstanbul"
    yuklenici_tel: str = "0212 555 00 00"
    yuklenici_mail: str = "info@ornekinsaat.com.tr"
    muhatap: str = "T.C. AVCILAR BELEDİYE BAŞKANLIĞI İMAR MÜDÜRLÜĞÜ"
    muhatap_adres: str = "Merkez Mah. Marmara Cad. No:1 Avcılar / İSTANBUL"
    il: str = "İstanbul"
    ilce: str = "Avcılar"
    ada_parsel: str = "120 Ada 5 Parsel"
    noter_sozlesme: str = "Üsküdar 24. Noterliği 2026/1234 yevmiye nolu sözleşme"
    tutar: str = "2500000"
    tutar_yazi: Optional[str] = None
    prim: str = "125000"
    taslak_damgasi: bool = True


class AgentRequest(BaseModel):
    prompt: str
    current_data: dict = {}


@app.get("/")
def home():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/api/templates")
def get_templates():
    return {"templates": list(TEMPLATES_META.values())}


@app.get("/api/format-tutar")
def api_format_tutar(tutar: str = "0"):
    formatted, yazi = format_tutar(tutar)
    return {"formatted": formatted, "yazi": yazi}


@app.post("/api/agent")
def api_agent(req: AgentRequest):
    return run_policy_agent(req.prompt, req.current_data)


@app.post("/api/preview")
def preview_pdf(req: DraftRequest):
    try:
        pdf_bytes = generate_policy_pdf(req.model_dump())
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline; filename=taslak_onizleme.pdf"},
    )


@app.post("/api/download")
def download_pdf(req: DraftRequest):
    try:
        pdf_bytes = generate_policy_pdf(req.model_dump())
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    safe_no = "".join(c for c in req.police_no if c.isalnum() or c in "-_") or "taslak"
    fname = f"{req.template_id}_{safe_no}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
