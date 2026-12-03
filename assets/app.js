import { PdfViewer } from "./pdf-viewer.js";

const TEXT_FIELDS = [
  "template_id", "metin_turu", "isin_adi", "sozlesme_tarihi",
  "police_no", "duzenleme_tarihi", "baslangic_tarihi", "bitis_tarihi",
  "duzenleme_yeri", "yuklenici", "vkn", "vergi_dairesi", "yuklenici_adres",
  "yuklenici_tel", "yuklenici_mail", "muhatap", "muhatap_adres", "il", "ilce",
  "ada_parsel", "noter_sozlesme", "tutar", "prim",
];
const $ = (id) => document.getElementById(id);
let templates = [];
let previousTemplate = "";
let currentBlobUrl = null;
let previewController = null;
let previewSequence = 0;
let amountController = null;
let amountSequence = 0;
let amountTimer = null;
let formRevision = 0;
let initialized = false;
let viewer = null;
let downloadInProgress = false;
let agentHistory = [];

function setStatus(text, state = "ready") {
  $("status_txt").textContent = text;
  $("status_txt").dataset.state = state;
}

function showError(message) {
  $("error_banner").textContent = message;
  $("error_banner").hidden = false;
  setStatus("Önizleme güncellenemedi", "error");
}

function fieldLabel(name) {
  const label = document.querySelector(`label[for="${name}"]`);
  return label ? label.textContent : "Form";
}

async function responseError(response) {
  let detail;
  try { detail = (await response.json()).detail; } catch (_) { /* JSON olmayan sunucu hatası. */ }
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((error) => {
      const name = (error.loc || []).at(-1);
      let message = (error.msg || "Geçersiz değer").replace(/^Value error,\s*/, "");
      if (error.type === "string_too_long") message = `En fazla ${error.ctx.max_length} karakter girin.`;
      if (error.type === "string_too_short" || error.type === "missing") message = "Bu alanı doldurun.";
      return `${fieldLabel(name)}: ${message}`;
    }).join(" • ");
  }
  return `İstek tamamlanamadı (HTTP ${response.status}). Sunucuyu ve bağlantınızı kontrol edin.`;
}

async function getJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(await responseError(response));
  return response.json();
}

function getPayload() {
  const payload = Object.fromEntries(TEXT_FIELDS.map((id) => [id, $(id).value.trim()]));
  payload.taslak_damgasi = $("taslak_damgasi").checked;
  payload.ekler_dahil = $("ekler_dahil").checked;
  payload.oran = $("oran_sec").value === "custom" ? null : $("oran_sec").value;
  return payload;
}

function setRate(value) {
  const select = $("oran_sec");
  if (value === null || value === undefined) {
    select.value = "custom";
    return;
  }
  const rate = String(Number(String(value).replace(",", ".")));
  if (!Array.from(select.options).some((option) => option.value === rate)) {
    const option = new Option(`%${rate} (komuttan)`, rate);
    select.add(option, select.options[select.options.length - 1]);
  }
  select.value = rate;
}

function applyFields(data) {
  for (const [key, value] of Object.entries(data)) {
    if (key === "oran") {
      setRate(value);
    } else if (key === "taslak_damgasi" || key === "ekler_dahil") {
      $(key).checked = value === true;
    } else if (TEXT_FIELDS.includes(key)) {
      $(key).value = value ?? "";
    }
  }
  previousTemplate = $("template_id").value;
  updateTemplateLabel();
}

function updateTemplateLabel() {
  const template = templates.find((item) => item.id === $("template_id").value);
  $("template_note").textContent = template?.note || "";
  const unlimited = template && !template.allows_end_date;
  $("bitis_tarihi").readOnly = Boolean(unlimited);
  if (unlimited) $("bitis_tarihi").value = "SÜRESİZ";
  $("duration_hint").textContent = unlimited ? "Bu şablon süresiz kefalet içindir." : "GG/AA/YYYY biçiminde tarih veya SÜRESİZ yazabilirsiniz.";
}

function markDirty() {
  if (!initialized) return;
  formRevision += 1;
  previewSequence += 1;
  if (previewController) previewController.abort();
  if (viewer) viewer.cancelLoad();
  $("preview_button").disabled = downloadInProgress;
  $("download_button").disabled = downloadInProgress;
  setStatus("Değişiklikler henüz PDF’ye uygulanmadı", "dirty");
}

async function updateTutarYazi(calculate = true) {
  clearTimeout(amountTimer);
  if (amountController) amountController.abort();
  const raw = $("tutar").value.trim();
  if (!raw) {
    $("yazi_preview").textContent = "Teminat tutarı girilmedi — yapay zekaya yazabilir veya elle girebilirsiniz.";
    $("yazi_preview").dataset.state = "ready";
    if (calculate && $("oran_sec").value !== "custom") $("prim").value = "";
    return true;
  }
  amountController = new AbortController();
  const sequence = ++amountSequence;
  const query = new URLSearchParams({ tutar: raw });
  if (calculate && $("oran_sec").value !== "custom") query.set("oran", $("oran_sec").value);
  try {
    const data = await getJson(`/api/format-tutar?${query}`, { signal: amountController.signal });
    if (sequence !== amountSequence) return false;
    $("yazi_preview").textContent = `${data.formatted} — ${data.yazi}`;
    $("yazi_preview").dataset.state = "ready";
    if (calculate && data.prim !== undefined) $("prim").value = data.prim;
    return true;
  } catch (error) {
    if (error.name === "AbortError" || sequence !== amountSequence) return false;
    $("yazi_preview").textContent = error.message;
    $("yazi_preview").dataset.state = "error";
    return false;
  }
}

function onTutarOrRateChange() {
  markDirty();
  // Geciken yanıt, kullanıcının yeni tutarını veya manuel primini ezemez.
  amountSequence += 1;
  if (amountController) amountController.abort();
  clearTimeout(amountTimer);
  amountTimer = setTimeout(() => updateTutarYazi(), 250);
}

async function onTemplateChange() {
  const oldTemplate = templates.find((item) => item.id === previousTemplate);
  const newTemplate = templates.find((item) => item.id === $("template_id").value);
  if (newTemplate && (!$("police_no").value || $("police_no").value === oldTemplate?.default_police_no)) {
    $("police_no").value = newTemplate.default_police_no;
  }
  previousTemplate = $("template_id").value;
  updateTemplateLabel();
  markDirty();
  await renderPreview();
}

async function renderPreview() {
  if (!initialized || downloadInProgress) return;
  const sequence = ++previewSequence;
  if (previewController) previewController.abort();
  viewer.cancelLoad();
  const controller = new AbortController();
  previewController = controller;
  $("preview_button").disabled = true;
  $("download_button").disabled = true;
  $("error_banner").hidden = true;
  setStatus("PDF hazırlanıyor…", "loading");
  try {
    const validAmount = await updateTutarYazi();
    if (sequence !== previewSequence) return;
    if (!validAmount) throw new Error($("yazi_preview").textContent);
    const payload = getPayload();
    const response = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(await responseError(response));
    const blob = await response.blob();
    if (sequence !== previewSequence) return;
    const rendered = await viewer.load(blob);
    if (!rendered || sequence !== previewSequence) return;
    const previousUrl = currentBlobUrl;
    currentBlobUrl = URL.createObjectURL(blob);
    $("open_pdf").href = currentBlobUrl;
    $("open_pdf").hidden = false;
    $("preview_empty").hidden = true;
    const template = templates.find((item) => item.id === payload.template_id);
    const renderedPages = payload.template_id === "euler_hermes_kefalet" && !payload.ekler_dahil ? 9 : template.pages;
    $("tpl_label").textContent = `${template.name.split(" — ")[0]} · ${renderedPages} sayfa`;
    if (previousUrl) setTimeout(() => URL.revokeObjectURL(previousUrl), 1000);
    setStatus("Önizleme güncel");
  } catch (error) {
    if (error.name !== "AbortError" && sequence === previewSequence) showError(error.message);
  } finally {
    if (sequence === previewSequence && !downloadInProgress) {
      $("preview_button").disabled = false;
      $("download_button").disabled = false;
    }
  }
}

async function runAgent() {
  const prompt = $("agent_prompt").value.trim();
  const box = $("agent_reply");
  const missingBox = $("agent_missing");
  box.hidden = false;
  missingBox.hidden = true;
  missingBox.replaceChildren();
  if (!prompt) {
    box.textContent = "Önce doldurulacak taslak bilgilerini yazın veya yapıştırın.";
    $("agent_prompt").focus();
    return;
  }
  $("agent_button").disabled = true;
  box.textContent = "Yapay zeka (Cloudflare AI) metni analiz ediyor…";
  const revision = formRevision;
  try {
    const data = await getJson("/api/agent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, current_data: getPayload(), history: agentHistory.slice(-6) }),
    });
    if (revision !== formRevision) {
      box.textContent = "Komut işlenirken form değişti. Değişikliklerinizi korumak için yanıt uygulanmadı; tekrar deneyin.";
      return;
    }
    applyFields(data.updates || {});
    const provTag = data.provider === "cloudflare-ai" ? "[Cloudflare AI]" : data.provider ? `[${data.provider}]` : "";
    const replyText = data.reply || "Güncellenecek alan bulunamadı.";
    box.textContent = provTag ? `${provTag} ${replyText}` : replyText;
    agentHistory = [...agentHistory, { role: "user", content: prompt }, { role: "assistant", content: replyText }].slice(-6);
    if (Array.isArray(data.missing_fields) && data.missing_fields.length) {
      missingBox.hidden = false;
      for (const item of data.missing_fields) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "missing-chip";
        chip.textContent = `Eksik: ${item.label}`;
        chip.addEventListener("click", () => {
          const el = $(item.key);
          if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" }); el.focus(); }
        });
        missingBox.appendChild(chip);
      }
    }
    if (Object.keys(data.updates || {}).length) {
      markDirty();
      await renderPreview();
    }
  } catch (error) {
    box.textContent = "Komut uygulanamadı: " + error.message;
  } finally {
    $("agent_button").disabled = false;
  }
}

async function clearFormToBlank() {
  try {
    const defaults = await getJson("/api/defaults");
    agentHistory = [];
    $("agent_prompt").value = "";
    $("agent_reply").hidden = true;
    $("agent_missing").hidden = true;
    $("agent_missing").replaceChildren();
    applyFields(defaults);
    markDirty();
    await renderPreview();
  } catch (error) {
    showError("Form sıfırlanamadı: " + error.message);
  }
}

async function downloadPdf() {
  if (downloadInProgress) return;
  downloadInProgress = true;
  $("download_button").disabled = true;
  $("preview_button").disabled = true;
  $("error_banner").hidden = true;
  setStatus("PDF hazırlanıyor…", "loading");
  try {
    if (!await updateTutarYazi()) throw new Error($("yazi_preview").textContent);
    const payload = getPayload();
    const revision = formRevision;
    const response = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(await responseError(response));
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    const encodedName = /filename\*=UTF-8''([^;]+)/i.exec(response.headers.get("Content-Disposition") || "");
    anchor.download = encodedName ? decodeURIComponent(encodedName[1]) : `${payload.template_id}_taslak.pdf`;
    anchor.href = url;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    // İndirme başlatılmadan Blob URL’sini iptal etme.
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    if (revision === formRevision) {
      setStatus("PDF indirildi · Önizleme için Güncelle’ye basın");
    } else {
      setStatus("PDF indirildi; sonraki form değişiklikleri dosyaya dahil değil", "dirty");
    }
  } catch (error) {
    showError(error.message);
  } finally {
    downloadInProgress = false;
    $("download_button").disabled = false;
    $("preview_button").disabled = false;
  }
}

async function initialize() {
  viewer = new PdfViewer(showError);
  $("preview_button").addEventListener("click", renderPreview);
  $("download_button").addEventListener("click", downloadPdf);
  $("clear_button").addEventListener("click", clearFormToBlank);
  $("agent_button").addEventListener("click", runAgent);
  $("template_id").addEventListener("change", onTemplateChange);
  $("metin_turu").addEventListener("change", () => { markDirty(); renderPreview(); });
  $("ekler_dahil").addEventListener("change", () => { markDirty(); renderPreview(); });
  $("tutar").addEventListener("input", onTutarOrRateChange);
  $("oran_sec").addEventListener("change", onTutarOrRateChange);
  $("prim").addEventListener("input", () => {
    $("oran_sec").value = "custom";
    amountSequence += 1;
    if (amountController) amountController.abort();
    clearTimeout(amountTimer);
    markDirty();
    amountTimer = setTimeout(() => updateTutarYazi(false), 150);
  });
  for (const id of [...TEXT_FIELDS.filter((name) => !["template_id", "tutar", "prim"].includes(name)), "taslak_damgasi", "ekler_dahil"]) {
    $(id).addEventListener("input", markDirty);
  }
  $("draft_form").addEventListener("submit", (event) => { event.preventDefault(); renderPreview(); });
  $("agent_prompt").addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); runAgent(); }
  });
  try {
    const [catalog, defaults] = await Promise.all([getJson("/api/templates"), getJson("/api/defaults")]);
    templates = catalog.templates;
    $("template_id").replaceChildren(...templates.map((item) => new Option(item.name, item.id)));
    applyFields(defaults);
    $("form_fields").disabled = false;
    initialized = true;
    await renderPreview();
  } catch (error) {
    showError("Başlangıç verileri yüklenemedi: " + error.message + " Sayfayı yenileyerek tekrar deneyin.");
  }
}

window.addEventListener("beforeunload", () => {
  if (viewer) viewer.destroy();
  if (currentBlobUrl) URL.revokeObjectURL(currentBlobUrl);
  if (previewController) previewController.abort();
  if (amountController) amountController.abort();
});
window.addEventListener("DOMContentLoaded", initialize);
