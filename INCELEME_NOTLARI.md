# Teknik inceleme ve düzeltme notları

**Tarih:** 30 Kasım 2026  
**Kaynak:** https://github.com/AppleCurse/police-panel  
**Başlangıç commit’i:** `94a41bc`  
**Durum:** Yerel çalışma kopyası düzeltildi. GitHub’a commit/push yapılmadı.

## Tamamlanan düzeltmeler

1. **PDF üretiminin Linux’ta durması:** Windows’a sabit font yolları kaldırıldı. Türkçe destekli Liberation fontları, lisanslarıyla birlikte projeye eklendi ve PDF’lere gömülüyor.
2. **Tutarın 100 kat büyümesi / kuruş kaybı:** Rakam dışındaki her karakteri silen işlem yerine doğrulanmış `Decimal` ayrıştırması kullanılıyor. Negatif/bozuk girdiler reddediliyor; prim kuruşa doğru yuvarlanıyor. Yazıyla tutar kuruşu da içeriyor.
3. **Komut ayrıştırma hataları:** Poliçe/parsel/kimlik numaraları teminat sanılmıyor. Firma unvanının şirket türü korunuyor. `%4` oranı `4.0` nedeniyle manuel seçeneğe düşmüyor. Yeni bir sigorta tarifesi kendiliğinden atanmaz; mevcut veya açıkça verilen oran kullanılır.
4. **DRAFT numarası:** Dört şablonun varsayılanı DRAFT; şablon değişiminde korunuyor. PDF’nin poliçe numarası alanları ayrıca test edildi; yalnız filigranda DRAFT bulunması yeterli sayılmadı.
5. **Eksik PDF alanları:** Ray’in 3–4. ve Neova’nın 3–4. sayfaları dolduruluyor. Neova’nın dokuz başlığında numara ve tarihler güncelleniyor. Eski müşteri, teminat ve prim değerlerinin kalması giderildi.
6. **Kaybolan yazılar / tablo çizgileri:** Kutuya sığmayan metin artık sessizce atlanmıyor. Vektör metin silerken tablo görselleri korunuyor; taranmış Neova’da ise eski pikseller gerçekten temizleniyor. Alan hizalamaları ve Ray’in üst üste binen tablo başlıkları düzeltildi.
7. **Boş tarayıcı önizlemesi:** Yerleşik iframe görüntüleyicisi yerine yerel PDF.js tuvali kullanılıyor. Sayfa seçimi, önceki/sonraki, yakınlaştırma ve mobil genişliğe sığdırma eklendi. Sayfa değiştirme ile yeniden boyutlandırma arasındaki yarış durumu giderildi.
8. **Form ve HTTP hataları:** Tarih, süre, kimlik numarası biçimi, tutar, alan uzunlukları ve komut isteği doğrulanıyor. Eksik form komut yardımcısıyla tamamlanabiliyor. API hata ayrıntıları görünür; beklenmeyen sunucu hataları iç dosya yollarını açıklamıyor.
9. **Geciken istekler / indirme:** Eski önizleme ve tutar yanıtları yeni formu ezmiyor. Manuel prim korunuyor. Blob URL’leri indirme başlamadan iptal edilmiyor. Türkçe poliçe numaraları için UTF-8 dosya adı başlığı kullanılıyor.
10. **Yanıltıcı sabit bilgiler:** Geçerli e-imza/QR üretildiği iddiası kaldırıldı. Ana doğrulama blokları temizlendi; her sayfaya kalıcı taslak açıklaması eklendi. BSMV, net prim ve komisyon hesaplanmadığında sıfır varsayılmak yerine “Belirtilmedi” yazılıyor. Bina Tamamlama süresi gerçek tarih farkından hesaplanıyor.

## Doğrulanmış sonuçlar

| Kontrol | Sonuç |
| --- | --- |
| Python birim / API / PDF testleri | **113 geçti**, 1 bağımlılık geçiş uyarısı |
| Chromium tarayıcı kontrolleri | **14 geçti** |
| Neova OCR denetimi | **9/9 sayfa** — aranan eski örnek alanları bulunmadı |
| Kaynak PDF bütünlüğü | **4/4 değişmedi**; Git blob kimlikleri başlangıç sürümüyle aynı |
| JavaScript sözdizimi | `app.js` ve `pdf-viewer.js` geçti |
| Paket bağımlılıkları | `pip check`: sorun yok |
| Değişiklik biçimi | `git diff --check`: sorun yok |

Tarayıcı denetimi, gerçekten çizilmiş PDF piksellerini, dört şablonu, DRAFT numarasını, 42. sayfaya geçişi, yakınlaştırmayı, kuruş hesabını, manuel primi, komutla doldurmayı, hata mesajlarını, gerçek PDF indirmeyi ve 390 piksel mobil görünümü kapsar. Gerçek iOS/Android cihazlarda ayrı test yapılmadı.

Test ortamı: Python 3.11.2; FastAPI 0.165.0; PyMuPDF 1.28.2; Pydantic 2.14.4; Playwright 1.65.2; Chromium 159.0.8154.6. Testlerde Starlette’ın `httpx` → `httpx2` geçişine ilişkin bir kullanım dışı bırakma uyarısı var; test başarısızlığı değil. Test komutları README’de yer alıyor.

## Sınırlar ve takip gereken konular

- **Resmi poliçe değildir.** Sigortacı yetkisi, metinlerin hukuki doğruluğu, şablonların kullanım hakkı ve eklerin güncelliği doğrulanmadı.
- Euler 42 sayfalık paketin **10–42. sayfaları sabit kaynak ekidir**. Mevcut ekler değiştirilmez; yeni kişiye/projeye aitmiş gibi yeniden düzenlenmez. Çıktıda bu durum işaretlenir.
- Sabit genel şartlar ve kurum/acente bilgileri bütünüyle yeniden yazılmadı. Alanlı taslak bloklarının güncellenmesi, tüm belgenin hukuki incelemeden geçtiği anlamına gelmez.
- Neova tarama görüntüsü olduğu için eski pikseller temizlenince bazı alanlarda beyaz zemin oluşabilir. Tam görsel eşleşme için düzenlenebilir boş kaynak şablon gerekir.
- OCR kontrolü bilinen eski alanları arar; bütün olası kişisel verileri tespit ettiğine dair güvence veya belge denetim sertifikası değildir.
- Kimlik/vergisel kayıt doğrulaması, aktüeryal fiyatlama, vergi/komisyon hesabı, e-imza ve resmi sigortacı servisleri yoktur.
- Bu yerel taslak sürümünde kullanıcı girişi, rol yönetimi ve üretim erişim/yük sınırları yoktur. Hassas verilerle genel internete açık kullanım için ayrıca çalışma gerekir.
