import { getDocument, GlobalWorkerOptions } from "./vendor/pdfjs/pdf.mjs";

const asset = (path) => new URL(`./vendor/pdfjs/${path}`, import.meta.url).href;
GlobalWorkerOptions.workerSrc = asset("pdf.worker.mjs");

export class PdfViewer {
  constructor(onError) {
    this.onError = onError;
    this.viewport = document.getElementById("pdf_viewport");
    this.canvas = document.getElementById("pdf_canvas");
    this.pageInput = document.getElementById("page_number");
    this.pageCount = document.getElementById("page_count");
    this.previousButton = document.getElementById("previous_page");
    this.nextButton = document.getElementById("next_page");
    this.zoom = document.getElementById("pdf_zoom");
    this.document = null;
    this.currentPage = 1;
    this.requestedPage = 1;
    this.lastWidth = this.viewport.clientWidth;
    this.loadSequence = 0;
    this.renderSequence = 0;
    this.loadingTask = null;
    this.renderTask = null;
    this.loading = false;
    this.resizeTimer = null;
    this.previousButton.addEventListener("click", () => this.showPage(this.currentPage - 1));
    this.nextButton.addEventListener("click", () => this.showPage(this.currentPage + 1));
    this.pageInput.addEventListener("change", () => this.showPage(Number(this.pageInput.value)));
    this.zoom.addEventListener("change", () => this.showPage(this.currentPage));
    this.resizeObserver = new ResizeObserver(() => {
      const width = this.viewport.clientWidth;
      if (Math.abs(width - this.lastWidth) < 1) return;
      this.lastWidth = width;
      clearTimeout(this.resizeTimer);
      if (this.document && !this.loading && this.zoom.value === "fit") {
        this.resizeTimer = setTimeout(() => this.showPage(this.requestedPage, false), 150);
      }
    });
    this.resizeObserver.observe(this.viewport);
    this.updateControls();
  }

  updateControls() {
    const count = this.document?.numPages || 0;
    const disabled = this.loading || !count;
    this.previousButton.disabled = disabled || this.currentPage <= 1;
    this.nextButton.disabled = disabled || this.currentPage >= count;
    this.pageInput.disabled = disabled;
    this.zoom.disabled = disabled;
    this.pageInput.value = String(this.currentPage);
    this.pageInput.max = String(count || 1);
    this.pageCount.textContent = String(count || "—");
  }

  cancelLoad() {
    clearTimeout(this.resizeTimer);
    this.requestedPage = this.currentPage;
    this.loadSequence += 1;
    this.renderSequence += 1;
    if (this.loadingTask) this.loadingTask.destroy().catch(() => {});
    this.loadingTask = null;
    if (this.renderTask) this.renderTask.cancel();
    this.loading = false;
    this.viewport.setAttribute("aria-busy", "false");
    this.updateControls();
  }

  async load(blob) {
    this.cancelLoad();
    const sequence = ++this.loadSequence;
    this.loading = true;
    this.updateControls();
    let document = null;
    try {
      const data = new Uint8Array(await blob.arrayBuffer());
      if (sequence !== this.loadSequence) return false;
      const task = getDocument({
        data,
        cMapUrl: asset("cmaps/"),
        cMapPacked: true,
        standardFontDataUrl: asset("standard_fonts/"),
        wasmUrl: asset("wasm/"),
        isEvalSupported: false,
        enableXfa: false,
      });
      this.loadingTask = task;
      document = await task.promise;
      if (sequence !== this.loadSequence) {
        await document.destroy();
        return false;
      }
      this.loadingTask = null;
      const rendered = await this.renderDocument(document, 1);
      if (!rendered || sequence !== this.loadSequence) {
        await document.destroy();
        return false;
      }
      const previous = this.document;
      this.document = document;
      this.currentPage = 1;
      this.requestedPage = 1;
      if (previous) await previous.destroy();
      this.viewport.scrollTop = 0;
      return true;
    } catch (error) {
      if (document && document !== this.document) await document.destroy().catch(() => {});
      if (sequence !== this.loadSequence) return false;
      throw error;
    } finally {
      if (sequence === this.loadSequence) {
        this.loadingTask = null;
        this.loading = false;
        this.updateControls();
      }
    }
  }

  async renderDocument(document, number) {
    const sequence = ++this.renderSequence;
    if (this.renderTask) this.renderTask.cancel();
    this.viewport.setAttribute("aria-busy", "true");
    try {
      const page = await document.getPage(number);
      if (sequence !== this.renderSequence) return false;
      const natural = page.getViewport({ scale: 1 });
      const availableWidth = Math.max(200, this.viewport.clientWidth - 40);
      const scale = this.zoom.value === "fit" ? Math.min(1.8, availableWidth / natural.width) : Number(this.zoom.value);
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = page.getViewport({ scale: scale * ratio });
      const buffer = window.document.createElement("canvas");
      buffer.width = Math.ceil(viewport.width);
      buffer.height = Math.ceil(viewport.height);
      this.renderTask = page.render({ canvasContext: buffer.getContext("2d"), viewport, background: "white" });
      await this.renderTask.promise;
      if (sequence !== this.renderSequence) return false;
      this.canvas.width = buffer.width;
      this.canvas.height = buffer.height;
      this.canvas.style.width = `${viewport.width / ratio}px`;
      this.canvas.style.height = `${viewport.height / ratio}px`;
      this.canvas.getContext("2d").drawImage(buffer, 0, 0);
      this.canvas.hidden = false;
      this.canvas.dataset.page = String(number);
      this.canvas.dataset.rendered = "true";
      this.canvas.setAttribute("aria-label", `PDF taslağı, ${number}. sayfa / ${document.numPages}`);
      return true;
    } catch (error) {
      if (error.name === "RenderingCancelledException" || sequence !== this.renderSequence) return false;
      throw error;
    } finally {
      if (sequence === this.renderSequence) {
        this.renderTask = null;
        this.viewport.setAttribute("aria-busy", "false");
      }
    }
  }

  async showPage(number, scroll = true) {
    if (!this.document || this.loading) return;
    if (!Number.isInteger(number) || number < 1 || number > this.document.numPages) {
      this.pageInput.value = String(this.currentPage);
      return;
    }
    clearTimeout(this.resizeTimer);
    this.requestedPage = number;
    try {
      if (await this.renderDocument(this.document, number)) {
        this.currentPage = number;
        if (scroll) this.viewport.scrollTop = 0;
        this.updateControls();
      }
    } catch (error) {
      this.onError("PDF sayfası görüntülenemedi: " + error.message);
    }
  }

  destroy() {
    this.cancelLoad();
    clearTimeout(this.resizeTimer);
    this.resizeObserver.disconnect();
    if (this.document) this.document.destroy().catch(() => {});
  }
}
