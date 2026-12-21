"use strict";
// AQUA-PLAN web UI. All text coming from the server is written with textContent.
// API field names (e.g. son_nem, hacim_m3) and translation keys (data-t) come from the backend and stay as they are.
const S = { token: null, user: null, lang: localStorage.getItem("lang") || "tr", meta: null,
            page: "dashboard", plot: null, plots: [], period: "hafta", chart: null };
const $ = (q) => document.querySelector(q);
const $$ = (q) => [...document.querySelectorAll(q)];
const T = (k) => (S.meta ? S.meta.dil[S.lang][k] : k) ?? k;
const locale = () => (S.lang === "tr" ? "tr-TR" : "en-GB");
const num = (x, d = 2) => Number(x).toLocaleString(locale(), { maximumFractionDigits: d });

async function api(path, options = {}) {
  const r = await fetch(path, { ...options, headers: { "Content-Type": "application/json",
    ...(S.token ? { Authorization: "Bearer " + S.token } : {}), ...(options.headers || {}) } });
  const body = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(body.hata || body.detail?.[0]?.msg || body.detail || r.status);
  return body;
}

function renderTexts() {
  document.documentElement.lang = S.lang;
  $$("[data-t]").forEach((e) => (e.textContent = T(e.dataset.t)));
  $$(".lang-switch button").forEach((b) => b.classList.toggle("active", b.dataset.lang === S.lang));
  if (S.user) $("#user-info").textContent = `${S.user.ad} · ${T("rol_" + S.user.rol)}`;
}

function table(el, headers, rows) {
  el.replaceChildren();
  const thead = el.createTHead().insertRow();
  headers.forEach(([h, cls]) => { const th = document.createElement("th"); th.textContent = h; if (cls) th.className = cls; thead.append(th); });
  const tb = el.createTBody();
  rows.forEach((row) => { const tr = tb.insertRow(); row.forEach((cell, i) => {
    const td = tr.insertCell(); if (headers[i][1]) td.className = headers[i][1];
    if (cell instanceof Node) td.append(cell); else td.textContent = cell; }); });
}

function badge(text, cls) { const s = document.createElement("span"); s.className = "badge " + (cls || ""); s.textContent = text; return s; }

function showMsg(el, text, ok) { el.textContent = text; el.className = "msg " + (ok ? "ok" : "error"); }

// ---------- Pages ----------
const PAGES = {
  async dashboard() {
    const d = await api(`/api/parseller/${S.plot}/panel`);
    $("#k-last").textContent = d.son_nem == null ? "-" : num(d.son_nem, 1) + " %";
    $("#k-time").textContent = d.son_zaman ? d.son_zaman.replace("T", " ") : "";
    $("#k-threshold").textContent = num(d.esik, 1) + " %";
    $("#k-fc").textContent = num(d.tk, 1) + " %";
    $("#k-rec").textContent = num(d.oneri_m3, 0) + " m³";
    $("#k-rec-note").textContent = d.oneri_m3 > 0 ? T("sula") : T("sulama_gerekmez");
    $("#k-rec-card").classList.toggle("irrigate", d.oneri_m3 > 0);
    const moisture = d.nem.map((n) => ({ x: Date.parse(n.zaman), y: n.nem_yuzde }));
    const irrigations = d.sulama.map((s) => ({ x: Date.parse(s.tarih + "T07:00"), y: s.hacim_m3 }));
    const range = moisture.length ? [moisture[0].x, moisture[moisture.length - 1].x] : [0, 1];
    const fmt = new Intl.DateTimeFormat(locale(), { day: "2-digit", month: "short" });
    S.chart?.destroy();
    S.chart = new Chart($("#chart"), {
      data: { datasets: [
        { type: "line", label: T("nem"), data: moisture, yAxisID: "yMoisture", borderColor: "#0f6e5a", borderWidth: 1.5, pointRadius: 0 },
        { type: "line", label: T("esik"), data: range.map((x) => ({ x, y: d.esik })), yAxisID: "yMoisture", borderColor: "#c2410c", borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0 },
        { type: "bar", label: T("hacim"), data: irrigations, yAxisID: "yVolume", backgroundColor: "rgba(30,115,190,.6)", barThickness: 8 },
      ] },
      options: { maintainAspectRatio: false, animation: false, parsing: false, interaction: { mode: "nearest", intersect: false },
        scales: { x: { type: "linear", offset: false, min: range[0], max: range[1], ticks: { callback: (v) => fmt.format(v), maxTicksLimit: 8 } },
                  yMoisture: { position: "left", title: { display: true, text: T("nem") }, beginAtZero: true },
                  yVolume: { position: "right", title: { display: true, text: T("hacim") }, beginAtZero: true, grid: { drawOnChartArea: false } } },
        plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { title: (i) => new Date(i[0].parsed.x).toLocaleString(S.lang) } } } },
    });
  },
  async schedule() {
    $("#schedule-table").replaceChildren(); $("#schedule-summary").className = "summary";
    const d = await api(`/api/parseller/${S.plot}/takvim`);
    $("#schedule-summary").textContent = `${T("son_nem")}: ${num(d.son_nem, 1)} % · ${T("esik")}: ${num(d.esik, 1)} % · ${T("tk")}: ${num(d.tk, 1)} %`;
    table($("#schedule-table"), [[T("tarih"), "nowrap"], [T("beklenen_nem"), "num"], [T("durum")], [T("onerilen"), "num"], [T("et0"), "num weather"], [T("yagis"), "num weather"]],
      d.gunler.map((g) => [g.tarih, num(g.beklenen_nem), g.sulama ? badge(T("sula"), "irrigate") : badge(T("sulama_gerekmez")), num(g.onerilen_hacim_m3), num(g.et0_mm, 1), num(g.yagis_mm, 1)]));
  },
  async irrigation() {
    const f = $("#irrigation-form"); if (!f.date.value) f.date.value = new Date().toISOString().slice(0, 10);
    const d = await api(`/api/parseller/${S.plot}/sulama`);
    table($("#irrigation-table"), [[T("tarih"), "nowrap"], [T("sure"), "num"], [T("hacim"), "num"]],
      d.slice().reverse().map((s) => [s.tarih, num(s.sure_dk, 0), num(s.hacim_m3)]));
  },
  async report() {
    $$("#period-select button").forEach((b) => b.classList.toggle("active", b.dataset.period === S.period));
    const d = await api(`/api/parseller/${S.plot}/rapor?donem=${S.period}`);
    table($("#report-table"), [[T("donem"), "nowrap"], [T("sulama_sayisi"), "num"], [T("hacim"), "num"]],
      d.satirlar.map((s) => [s.donem, s.sulama_sayisi, num(s.toplam_hacim_m3)]));
    $("#report-total").textContent = `${T("toplam")}: ${num(d.toplam_m3)} m³`;
  },
  async plots() {
    table($("#plot-table"), [[T("ad")], [T("alan"), "num"], [T("urun")], [T("toprak")], [T("bolge")]],
      S.plots.map((p) => [p.ad, num(p.alan_m2, 0), p.urun, p.toprak_tipi, p.bolge_kodu]));
    $("#plot-form").classList.toggle("hidden", S.user.rol === "danisman");
  },
  async data() {},
};

async function showPage(page) {
  S.page = page;
  $$(".menu a").forEach((a) => a.classList.toggle("active", a.dataset.page === page));
  $$("section").forEach((s) => s.classList.toggle("hidden", s.dataset.section !== page));
  $("#plot-select-box").classList.toggle("hidden", ["plots", "data"].includes(page));
  try { await PAGES[page](); } catch (e) { showError(e); }
}
function showError(e) { console.error(e); const m = $(`section[data-section="${S.page}"] .msg`) || $("#schedule-summary"); if (m) showMsg(m, String(e.message || e), false); }

async function loadPlots() {
  S.plots = await api("/api/parseller");
  const sel = $("#plot-select"); sel.replaceChildren(...S.plots.map((p) => new Option(p.ad, p.id)));
  if (!S.plots.some((p) => p.id === S.plot)) S.plot = S.plots[0]?.id ?? null;
  sel.value = S.plot ?? "";
}

async function onLogin(res) {
  S.token = res.token; S.user = res.kullanici; sessionStorage.setItem("session", JSON.stringify(res));
  if (!localStorage.getItem("lang") && S.user.dil) S.lang = S.user.dil;   // user's own language unless they picked one
  $("#login-screen").classList.add("hidden"); $("#app").classList.remove("hidden"); $("#logout").classList.remove("hidden");
  renderTexts(); await loadPlots(); await showPage(S.page);
}

// ---------- Events ----------
async function init() {
  S.meta = await api("/api/meta");
  for (const [field, list] of [["crop", S.meta.urun], ["soil", S.meta.toprak], ["region", S.meta.bolge]])
    $(`#plot-form [name=${field}]`).replaceChildren(...list.map((x) => new Option(x, x)));
  renderTexts();

  $$(".lang-switch button").forEach((b) => b.addEventListener("click", () => {
    S.lang = b.dataset.lang; localStorage.setItem("lang", S.lang); renderTexts(); if (S.token) showPage(S.page); }));
  $$(".menu a").forEach((a) => a.addEventListener("click", () => showPage(a.dataset.page)));
  $("#plot-select").addEventListener("change", (e) => { S.plot = Number(e.target.value); showPage(S.page); });
  $$("#period-select button").forEach((b) => b.addEventListener("click", () => { S.period = b.dataset.period; showPage("report"); }));
  $("#logout").addEventListener("click", () => { sessionStorage.removeItem("session"); location.reload(); });

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await onLogin(await api("/api/giris", { method: "POST", body: JSON.stringify({ kullanici: f.username.value, parola: f.password.value }) })); }
    catch { $("#login-error").textContent = T("hatali_giris"); }
  });
  $("#irrigation-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await api(`/api/parseller/${S.plot}/sulama`, { method: "POST", body: JSON.stringify({ tarih: f.date.value, sure_dk: Number(f.duration_min.value), hacim_m3: Number(f.volume_m3.value) }) });
          showMsg($("#irrigation-msg"), T("kaydedildi"), true); PAGES.irrigation(); }
    catch (err) { showMsg($("#irrigation-msg"), err.message, false); }
  });
  $("#plot-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await api("/api/parseller", { method: "POST", body: JSON.stringify({ ad: f.elements.name.value, alan_m2: Number(f.area_m2.value), urun: f.crop.value, toprak: f.soil.value, bolge: f.region.value }) });
          showMsg($("#plot-msg"), T("kaydedildi"), true); f.elements.name.value = ""; await loadPlots(); PAGES.plots(); }
    catch (err) { showMsg($("#plot-msg"), err.message, false); }
  });
  $("#data-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const file = e.target.elements.file.files[0]; if (!file) return;
    try { const text = await file.text();
          const body = file.name.toLowerCase().endsWith(".json") ? { olcumler: JSON.parse(text) } : { csv: text };
          const d = await api("/api/nem/ice-aktar", { method: "POST", body: JSON.stringify(body) });
          showMsg($("#data-msg"), `${d.eklenen} ${T("eklendi")} · ${d.hatalar.length} ${T("hatali_satir")}`, d.hatalar.length === 0);
          table($("#data-errors"), [[T("satir"), "num"], [T("neden")]], d.hatalar.map((h) => [h.satir, h.neden])); }
    catch (err) { showMsg($("#data-msg"), err.message, false); }
  });
  $("#report-download").addEventListener("click", async () => {
    const r = await fetch(`/api/parseller/${S.plot}/rapor.csv?donem=${S.period}`, { headers: { Authorization: "Bearer " + S.token } });
    const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob());
    a.download = (r.headers.get("content-disposition") || "").split('filename="')[1]?.replace('"', "") || "rapor.csv"; a.click();
  });

  const saved = sessionStorage.getItem("session");
  if (saved) { try { S.token = JSON.parse(saved).token; await api("/api/parseller"); await onLogin(JSON.parse(saved)); return; } catch { sessionStorage.removeItem("session"); S.token = null; } }
}
document.addEventListener("DOMContentLoaded", init);
