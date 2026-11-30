import argparse
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import DraftRequest
from pdf_engine import generate_policy_pdf


OLD_VALUES = [
    "TERCAN", "MUSTAFA", "GÜNGÖREN", "35060092016", "0930557928", "89793002",
    "5.200.000", "416.000", "395.200", "20.800", "04.11.2026", "BR477-24011", "14-5-0534060",
]


def main():
    parser = argparse.ArgumentParser(description="Neova'nın taranmış sayfalarında eski örnek alanlarını denetler; Tesseract Türkçe dil verisi gerektirir.")
    parser.add_argument("--dpi", type=int, default=180, choices=range(100, 301), metavar="100–300")
    args = parser.parse_args()
    data = DraftRequest(
        template_id="neova_sigorta", taslak_damgasi=False,
        yuklenici="ÇINAR ÖRNEK YAPI LTD. ŞTİ.", vkn="9876543210",
        muhatap="T.C. ÖRNEK BELEDİYESİ", yuklenici_adres="Deneme Mah. Çınar Sok. No:9",
        muhatap_adres="Örnek Mah. Deneme Sok. No:5", il="İzmir", ilce="Çeşme",
        ada_parsel="987 Ada 654 Parsel", tutar="3456789,25", prim="172839,46",
        duzenleme_tarihi="02/12/2026", baslangic_tarihi="03/12/2026",
    ).model_dump()
    content = generate_policy_pdf(data)
    failures = []
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        for index, page in enumerate(doc):
            textpage = page.get_textpage_ocr(language="tur", dpi=args.dpi, full=True)
            text = page.get_text(textpage=textpage).replace("i", "İ").upper()
            found = [value for value in OLD_VALUES if value in text]
            if found:
                failures.append((index + 1, found))
            print(f"Sayfa {index + 1}: {'HATA ' + ', '.join(found) if found else 'eski örnek alanı bulunmadı'}")
    if failures:
        raise SystemExit(f"OCR denetimi başarısız: {failures}")
    print("9 sayfanın OCR kontrolü geçti. Bu kontrol hukuki doğruluk veya tüm olası kişisel verilerin yokluğu garantisi değildir.")


if __name__ == "__main__":
    main()
