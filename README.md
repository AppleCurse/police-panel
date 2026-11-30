# Poliçe & Kefalet Taslak Stüdyosu

Yerel FastAPI uygulaması. Dört PDF şablonundaki form alanlarını doldurur; Türkçe fontları gömer, tarayıcıda sayfa sayfa önizler ve PDF indirir.

**Bu uygulama yalnızca çalışma taslağı üretir. Resmi poliçe, sigortacı onayı, elektronik imza veya geçerli bir doğrulama kodu oluşturmaz.** Şablonların hukuki doğruluğu, kullanım hakkı, güncelliği ve sigortacı yetkisi doğrulanmamıştır.

## Şablonlar ve kapsam

| Şablon | Sayfa | Güncellenen alanlar |
| --- | ---: | --- |
| Euler Hermes / Allianz Trade — Kesin Kefalet | 42 | 1–5. sayfaların form alanları. 6–9 genel şart; **10–42 sabit kaynak eki**, değiştirilmez veya doğrulanmaz. |
| Euler Hermes — Bina Tamamlama | 4 | 1–3. sayfaların form alanları; 4. sayfa sabit genel şart. |
| Ray Sigorta — Kesin ve Süresiz Kefalet | 8 | 1–4. sayfaların form alanları; 5–8 sabit genel şart. |
| Neova — Kefalet | 9 | 1–4. sayfaların form alanları ve dokuz sayfanın poliçe/tarih başlıkları. |

- Poliçe numarasının varsayılanı tüm şablonlarda **DRAFT**. Şablon değiştirmek örnek bir gerçek numara atamaz.
- Büyük filigran isteğe bağlıdır; **her sayfadaki kalıcı TASLAK uyarısı kapatılamaz**.
- Kaynak PDF’ler değiştirilmez. Aktif bağlantılar ve e-imza nesneleri kopyalanmaz. Ana poliçe sayfalarındaki eski doğrulama metinleri, Neova’nın QR alanları ve Bina Tamamlama teyit sayfasındaki QR/imza görüntüsü temizlenir. Teyit metinleri yalnızca taslak olduklarını açıklar. **Sabit kaynak eklerindeki metin ve görseller aynen kalır.**
- Neova taranmış bir PDF’dir. Değişen alanların eski pikselleri temizlendiği için bu bölgelerde arka plan beyazlaşabilir. Bu, kaynak dosyayı değiştirmez; kusursuz zemin koruması için gerçek, boş ve düzenlenebilir bir şablon gerekir.
- Şablonlardaki sabit kurum bilgileri, genel şartlar ve ekler için ayrı içerik incelemesi gerekir. Uygulama bu bilgileri resmi kaynaktan doğrulamaz.

## Kurulum

Python **3.10+** gerekir. Node.js, bulut yapay zekâ hesabı veya API anahtarı çalışma sırasında gerekmez. PDF.js ve fontlar `assets/` içinde yereldir.

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 3001
```

### Windows / PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 3001
```

Tarayıcıdan `http://localhost:3001` adresini açın. `index.html` dosyasını doğrudan açmak yerine uygulama sunucusunu çalıştırın.

Geliştirme sırasında otomatik yenileme için `--reload` eklenebilir. Arena gibi bir önizleme ortamında dışarıdan erişim gerekiyorsa `--host 0.0.0.0` kullanılır. Varsayılan yerel kullanım için `127.0.0.1` tercih edilmelidir.

## Kullanım

1. Şablonu seçin; poliçe numarası varsayılan olarak **DRAFT** gelir.
2. Firma, muhatap, taşınmaz ve tarih bilgilerini düzenleyin.
3. Teminat ve toplam primi girin veya bir örnek prim oranı seçin.
4. **Önizlemeyi Güncelle** ile PDF oluşturun. Sağdaki sayfa kutusu, önceki/sonraki düğmeleri ve yakınlaştırma menüsünü kullanın.
5. **PDF İndir** ile o andaki form verilerinin PDF çıktısını indirin.

Form değiştirilince eski önizleme güncelmiş gibi gösterilmez. Güncelleme başarısızsa hata ayrıntısı görünür; eski PDF’nin görüntüsü yeni belge yerine sessizce kullanılmaz.

### Tutar ve prim kuralları

- Kabul edilen örnekler: `2500000`, `2.500.000,50`, `2500000.50`, `1 234,56 TL`.
- Noktalı `1.234`, Türkçe binlik gruplama olarak **1234 TL** kabul edilir; ondalık için `1,23` veya `1.23` kullanın.
- Negatif, bozuk veya belirsiz girişler sıfıra çevrilmez; hata döndürür.
- En yüksek tutar `999.999.999.999,99 TL`; en fazla iki kuruş basamağı kabul edilir.
- Para hesabı `Decimal` ile yapılır. Prim, kuruşa **ROUND_HALF_UP** kuralıyla yuvarlanır.
- Prim oranı 0–100 arasında, en fazla dört ondalıklı olabilir. Oranlar örnektir, sigortacı teklifi değildir.
- Elle prim girilince otomatik oran hesabı durur. Yeni teminat girişi manuel primi ezmez.
- Girilen prim **toplam primdir**. Net prim, BSMV ve komisyon hesaplanmaz; ilgili PDF alanlarına **Belirtilmedi** yazılır. Sıfır vergi veya komisyon varsayılmaz.

### Tarih ve metin kuralları

- Tarihler `GG/AA/YYYY` biçimindedir; geçersiz günler ve başlangıçtan önceki bitiş tarihleri reddedilir.
- Kesin/süresiz kefalet şablonlarında bitiş **SÜRESİZ** olmalıdır. Bina Tamamlama şablonunda tarihli bitiş kullanılabilir; gün sayısı tarihlerden hesaplanır.
- VKN/TCKN için 10–11 rakam biçim kontrolü yapılır; kimlik, vergi kaydı veya gerçeklik doğrulaması yapılmaz.
- Metin kutuya sığmıyorsa alanı sessizce boş bırakmak yerine açıklayıcı hata döndürülür. Unvan veya adresi kısaltmanız gerekebilir.

## Komutla doldurma

Yardımcı **kural tabanlıdır**, dışarıya veri göndermez ve genel amaçlı bir dil modeli değildir. Örnek:

> Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890

Poliçe, VKN, tarih ve parsel numaraları para tutarı olarak yorumlanmaz. Firma unvanının `Ltd. Şti.` bölümü korunur. Prim oranı verilmezse mevcut form oranı kullanılır; yeni bir sigorta tarifesi uydurulmaz. Muhatap değişince adres ve il/ilçe otomatik tahmin edilmez; kontrol uyarısı gösterilir. Eksik bir form da komutla tamamlanabilir; PDF üretimindeki tam doğrulama ayrıca uygulanır.

## API

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| GET | `/api/defaults` | Güncel tarihli örnek form, DRAFT numarası |
| GET | `/api/templates` | Şablonlar, sayfa sayısı, süre kuralı ve kapsam notu |
| GET | `/api/format-tutar?tutar=2500000,50&oran=4` | Biçimlendirilmiş tutar, yazıyla tutar, isteğe bağlı prim hesabı |
| POST | `/api/agent` | `prompt` ve isteğe bağlı kısmi `current_data` |
| POST | `/api/preview` | PDF önizlemesi |
| POST | `/api/download` | PDF indirme; Türkçe dosya adı desteği |

Giriş doğrulama hatası `422`, alana sığmama gibi PDF veri hatası `400`, beklenmeyen motor/dosya hatası `500` döner. Sunucu iç yolları kullanıcıya açıklanmaz. PDF yanıtları `Cache-Control: no-store` taşır.

## Testler

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Uygulama çalışırken gerçek Chromium akışları:

```bash
python -m playwright install chromium
# Linux'ta eksik sistem kitaplıkları varsa:
python -m playwright install-deps chromium
python scripts/smoke_browser.py --url http://127.0.0.1:3001
```

Sonuçlar ve masaüstü/mobil ekran görüntüleri `test-results/browser-.../` klasörüne yazılır. Sayfa çizimi, DRAFT korunması, dört şablon, sayfa/zoom kontrolleri, kuruş hesabı, manuel prim, komutla doldurma, hata mesajları ve gerçek indirme denetlenir.

Taranmış Neova çıktısının ilave OCR kontrolü (isteğe bağlı; Tesseract + Türkçe dil verisi gerekir):

```bash
python scripts/audit_neova.py
```

OCR denetimi bilinen eski örnek alanlarını arar; hukuki doğruluk veya her türlü kişisel verinin yokluğuna dair sertifika değildir.

## Dosyalar ve yerel bağımlılıklar

- `app.py`: API, form doğrulama ve yanıt başlıkları.
- `money.py`: kuruş hassasiyetinde tutar/prim hesabı ve yazıyla tutar.
- `agent_engine.py`: sınırlı Türkçe komut ayrıştırma.
- `pdf_engine.py`: şablon alanları, metin/piksel temizleme, font gömme ve taslak işaretleme.
- `assets/app.js`, `assets/app.css`: form ve kullanıcı arayüzü.
- `assets/pdf-viewer.js`: PDF.js tabanlı yerel sayfa görüntüleme.
- `assets/vendor/pdfjs/`: PDF.js **5.7.284**, gerekli font/CMap/WASM dosyaları ve Apache-2.0 lisansı.
- `assets/fonts/`: Liberation fontları; SIL Open Font License dosyası yanlarındadır.

## Yayına almadan önce

Bu sürüm yerel taslak çalışması içindir. Kimlik doğrulama, kullanıcı/rol yönetimi, işlem geçmişi, üretim yük sınırları ve resmi sigortacı entegrasyonu içermez. Hassas müşteri verileriyle genel internete açık biçimde çalıştırmayın. Üretim kullanımı öncesinde erişim kontrolü, şablon/eklerin hukuki incelemesi ve bağımlılık lisanslarının değerlendirilmesi gerekir.
