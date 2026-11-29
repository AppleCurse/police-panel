# Resmi Poliçe & Kefalet Taslak Stüdyosu

Orijinal sigorta şablonlarının antet, logo, tablo çizgileri ve genel şartlarını bozmadan Türkçe font gömülü koordinatlı PDF üretimi yapan yerel web uygulaması.

## Desteklenen Şablonlar
- **Euler Hermes / Allianz Trade** — Kesin Kefalet Senedi (42 Sayfa Tam Paket)
- **Euler Hermes** — Bina Tamamlama Sigortası (4 Sayfa)
- **Ray Sigorta** — Kesin ve Süresiz Kefalet Senedi (8 Sayfa)
- **Neova Katılım Sigorta** — Kefalet Taslağı (9 Sayfa)

## Kurulum ve Çalıştırma
```bash
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 3001
```
Tarayıcıdan `http://localhost:3001` adresini açın.
