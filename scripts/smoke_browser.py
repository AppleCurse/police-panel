import argparse
import json
import tempfile
from pathlib import Path

import pymupdf
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description="Çalışan poliçe panelinin tarayıcı testleri")
    parser.add_argument("--url", default="http://127.0.0.1:3001")
    parser.add_argument("--artifacts", type=Path, default=Path("test-results"))
    args = parser.parse_args()
    args.artifacts.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="browser-", dir=args.artifacts))
    checks = []

    def passed(name):
        checks.append(name)
        print("OK:", name, flush=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, channel="chromium", args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1050}, base_url=args.url)
        errors = []
        missing_assets = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda response: missing_assets.append(response.url) if "/assets/" in response.url and response.status >= 400 else None)

        def ready():
            expect(page.locator("#status_txt")).to_have_text("Önizleme güncel", timeout=60000)
            expect(page.locator("#pdf_canvas")).to_have_attribute("data-rendered", "true")
            expect(page.locator("#pdf_viewport")).to_have_attribute("aria-busy", "false")

        try:
            page.goto("/")
            ready()
            initial_date = page.locator("#duzenleme_tarihi").input_value()
            expect(page.locator("#police_no")).to_have_value("DRAFT")
            expect(page.locator("#page_count")).to_have_text("42")
            pixels = page.locator("#pdf_canvas").evaluate("""canvas => {
                const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
                let nonWhite = 0;
                for (let i = 0; i < data.length; i += 400) {
                    if (data[i] < 235 || data[i+1] < 235 || data[i+2] < 235) nonWhite++;
                }
                return nonWhite;
            }""")
            assert pixels > 25, "PDF tuvali boş"
            passed("İlk PDF gerçekten çiziliyor; DRAFT ve 42 sayfa görünüyor")

            page.locator("#next_page").click()
            expect(page.locator("#pdf_canvas")).to_have_attribute("data-page", "2", timeout=30000)
            page.locator("#page_number").fill("42")
            page.locator("#page_number").press("Tab")
            expect(page.locator("#pdf_canvas")).to_have_attribute("data-page", "42", timeout=30000)
            expect(page.locator("#next_page")).to_be_disabled()
            page.locator("#pdf_zoom").select_option("1.25")
            expect(page.locator("#pdf_viewport")).to_have_attribute("aria-busy", "false", timeout=30000)
            passed("Sayfa geçişi, son sayfa ve yakınlaştırma çalışıyor")
            page.locator("#pdf_zoom").select_option("fit")

            for template, count in [("ray_sigorta", "8"), ("neova_sigorta", "9"), ("euler_hermes_bina", "4"), ("euler_hermes_kefalet", "42")]:
                page.locator("#template_id").select_option(template)
                ready()
                expect(page.locator("#police_no")).to_have_value("DRAFT")
                expect(page.locator("#page_count")).to_have_text(count)
                expect(page.locator("#pdf_canvas")).to_have_attribute("data-page", "1")
                readonly = page.locator("#bitis_tarihi").evaluate("input => input.readOnly")
                assert readonly == (template != "euler_hermes_bina")
                passed(f"{template}: DRAFT, sayfa sayısı ve süre kuralı doğru")

            page.locator("#tutar").fill("2.500.000,50")
            page.locator("#oran_sec").select_option("4")
            expect(page.locator("#prim")).to_have_value("100000.02", timeout=10000)
            expect(page.locator("#yazi_preview")).to_contain_text("Elli Kuruş")
            page.locator("#prim").fill("1234,56")
            page.locator("#tutar").fill("3000000")
            expect(page.locator("#yazi_preview")).to_contain_text("3.000.000,00 TL", timeout=10000)
            expect(page.locator("#oran_sec")).to_have_value("custom")
            expect(page.locator("#prim")).to_have_value("1234,56")
            passed("Kuruşlu prim hesabı ve manuel primin korunması doğru")

            page.locator("#agent_prompt").fill("Avcılar Belediyesi için ABC İnşaat Ltd. Şti. adına 4.500.000 TL %4 primle Ray Sigorta taslağı hazırla, VKN 1234567890")
            page.locator("#agent_button").click()
            expect(page.locator("#agent_reply")).to_contain_text("Güncellendi", timeout=10000)
            ready()
            expect(page.locator("#yuklenici")).to_have_value("ABC İNŞAAT LTD. ŞTİ.")
            expect(page.locator("#oran_sec")).to_have_value("4")
            expect(page.locator("#prim")).to_have_value("180000")
            expect(page.locator("#police_no")).to_have_value("DRAFT")
            passed("Komut yardımcısı tam unvanı ve %4 oranını doğru uyguluyor")

            page.locator("#vkn").fill("")
            page.locator("#agent_prompt").fill("VKN 9876543210")
            page.locator("#agent_button").click()
            expect(page.locator("#vkn")).to_have_value("9876543210", timeout=10000)
            ready()
            passed("Eksik form, komut yardımcısıyla tamamlanabiliyor")

            page.locator("#duzenleme_tarihi").fill("31/02/2026")
            page.locator("#preview_button").click()
            expect(page.locator("#error_banner")).to_contain_text("Geçerli bir tarih", timeout=10000)
            expect(page.locator("#status_txt")).to_have_attribute("data-state", "error")
            page.locator("#duzenleme_tarihi").fill(initial_date)
            page.locator("#preview_button").click()
            ready()
            passed("Hatalı tarihin ayrıntısı gösteriliyor ve form düzeltilebiliyor")

            with page.expect_download(timeout=60000) as download_info:
                page.locator("#download_button").click()
            download = download_info.value
            assert download.suggested_filename == "ray_sigorta_DRAFT.pdf"
            pdf_path = output / download.suggested_filename
            download.save_as(pdf_path)
            with pymupdf.open(pdf_path) as doc:
                assert len(doc) == 8
                assert "DRAFT" in doc[0].get_text()
                assert "ABC İNŞAAT LTD. ŞTİ." in doc[2].get_text()
            passed("PDF indirme adı, sayfa sayısı ve güncel içerik doğru")

            page.route("**/api/preview", lambda route: route.fulfill(status=400, content_type="application/json", body=json.dumps({"detail": "Örnek alan taşması: firma unvanını kısaltın."})))
            page.locator("#preview_button").click()
            expect(page.locator("#error_banner")).to_contain_text("firma unvanını kısaltın", timeout=10000)
            page.unroute("**/api/preview")
            page.locator("#preview_button").click()
            ready()
            passed("Sunucunun hata açıklaması kaybolmadan gösteriliyor")

            page.locator("#next_page").click()
            expect(page.locator("#pdf_canvas")).to_have_attribute("data-page", "2", timeout=30000)
            page.locator(".left").evaluate("element => element.scrollTop = 0")
            page.screenshot(path=str(output / "desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#pdf_zoom").select_option("fit")
            page.wait_for_function("document.getElementById('pdf_canvas').getBoundingClientRect().width <= 350", timeout=30000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            expect(page.locator("#pdf_canvas")).to_have_attribute("data-page", "2")
            page.screenshot(path=str(output / "mobile.png"), full_page=True)
            passed("Mobil görünümde yatay taşma yok; PDF genişliğe sığıyor")
            assert not errors, errors
            assert not missing_assets, missing_assets
            passed("Yakalanmamış JavaScript hatası ve eksik yerel varlık yok")
            (output / "results.json").write_text(json.dumps({"passed": len(checks), "checks": checks, "javascript_errors": errors, "missing_assets": missing_assets}, ensure_ascii=False, indent=2))
            print(f"\n{len(checks)} tarayıcı kontrolü geçti. Görseller: {output}")
        except Exception:
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            print("STATUS:", page.locator("#status_txt").inner_text())
            print("BANNER:", page.locator("#error_banner").inner_text())
            print("JAVASCRIPT:", errors)
            print("FAILURE_ARTIFACTS:", output)
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
