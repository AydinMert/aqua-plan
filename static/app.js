"use strict";
// AQUA-PLAN web arayüzü. Sunucudan gelen tüm metinler textContent ile yazılır.
const S = { token: null, kullanici: null, dil: localStorage.getItem("dil") || "tr", meta: null,
            sayfa: "panel", parsel: null, parseller: [], donem: "hafta", grafik: null };
const $ = (q) => document.querySelector(q);
const $$ = (q) => [...document.querySelectorAll(q)];
const T = (k) => (S.meta ? S.meta.dil[S.dil][k] : k) ?? k;
const sayi = (x, b = 2) => Number(x).toLocaleString(S.dil === "tr" ? "tr-TR" : "en-GB", { maximumFractionDigits: b });

async function api(yol, secenek = {}) {
  const r = await fetch(yol, { ...secenek, headers: { "Content-Type": "application/json",
    ...(S.token ? { Authorization: "Bearer " + S.token } : {}), ...(secenek.headers || {}) } });
  const govde = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(govde.hata || govde.detail?.[0]?.msg || govde.detail || r.status);
  return govde;
}

function metinleriYaz() {
  document.documentElement.lang = S.dil;
  $$("[data-t]").forEach((e) => (e.textContent = T(e.dataset.t)));
  $$(".dil-sec button").forEach((b) => b.classList.toggle("aktif", b.dataset.dil === S.dil));
  if (S.kullanici) $("#kim").textContent = `${S.kullanici.ad} · ${T("rol_" + S.kullanici.rol)}`;
}

function tablo(el, basliklar, satirlar) {
  el.replaceChildren();
  const thead = el.createTHead().insertRow();
  basliklar.forEach(([b, sinif]) => { const th = document.createElement("th"); th.textContent = b; if (sinif) th.className = sinif; thead.append(th); });
  const tb = el.createTBody();
  satirlar.forEach((s) => { const tr = tb.insertRow(); s.forEach((h, i) => {
    const td = tr.insertCell(); if (basliklar[i][1]) td.className = basliklar[i][1];
    if (h instanceof Node) td.append(h); else td.textContent = h; }); });
}

function rozet(metin, sinif) { const s = document.createElement("span"); s.className = "rozet " + (sinif || ""); s.textContent = metin; return s; }

function mesaj(el, metin, ok) { el.textContent = metin; el.className = "mesaj " + (ok ? "ok" : "hata"); }

// ---------- Sayfalar ----------
const SAYFA = {
  async panel() {
    const d = await api(`/api/parseller/${S.parsel}/panel`);
    $("#k-son").textContent = d.son_nem == null ? "-" : sayi(d.son_nem, 1) + " %";
    $("#k-zaman").textContent = d.son_zaman ? d.son_zaman.replace("T", " ") : "";
    $("#k-esik").textContent = sayi(d.esik, 1) + " %";
    $("#k-tk").textContent = sayi(d.tk, 1) + " %";
    $("#k-oneri").textContent = sayi(d.oneri_m3, 0) + " m³";
    $("#k-oneri-not").textContent = d.oneri_m3 > 0 ? T("sula") : T("sulama_gerekmez");
    $("#k-oneri-kart").classList.toggle("sula", d.oneri_m3 > 0);
    const nem = d.nem.map((n) => ({ x: Date.parse(n.zaman), y: n.nem_yuzde }));
    const sul = d.sulama.map((s) => ({ x: Date.parse(s.tarih + "T07:00"), y: s.hacim_m3 }));
    const uc = nem.length ? [nem[0].x, nem[nem.length - 1].x] : [0, 1];
    const fmt = new Intl.DateTimeFormat(S.dil === "tr" ? "tr-TR" : "en-GB", { day: "2-digit", month: "short" });
    S.grafik?.destroy();
    S.grafik = new Chart($("#grafik"), {
      data: { datasets: [
        { type: "line", label: T("nem"), data: nem, yAxisID: "yNem", borderColor: "#0f6e5a", borderWidth: 1.5, pointRadius: 0 },
        { type: "line", label: T("esik"), data: uc.map((x) => ({ x, y: d.esik })), yAxisID: "yNem", borderColor: "#c2410c", borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0 },
        { type: "bar", label: T("hacim"), data: sul, yAxisID: "yHacim", backgroundColor: "rgba(30,115,190,.6)", barThickness: 8 },
      ] },
      options: { maintainAspectRatio: false, animation: false, parsing: false, interaction: { mode: "nearest", intersect: false },
        scales: { x: { type: "linear", offset: false, min: uc[0], max: uc[1], ticks: { callback: (v) => fmt.format(v), maxTicksLimit: 8 } },
                  yNem: { position: "left", title: { display: true, text: T("nem") }, beginAtZero: true },
                  yHacim: { position: "right", title: { display: true, text: T("hacim") }, beginAtZero: true, grid: { drawOnChartArea: false } } },
        plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { title: (i) => new Date(i[0].parsed.x).toLocaleString(S.dil) } } } },
    });
  },
  async takvim() {
    const d = await api(`/api/parseller/${S.parsel}/takvim`);
    $("#takvim-ozet").textContent = `${T("son_nem")}: ${sayi(d.son_nem, 1)} % · ${T("esik")}: ${sayi(d.esik, 1)} % · ${T("tk")}: ${sayi(d.tk, 1)} %`;
    tablo($("#takvim-tablo"), [[T("tarih")], [T("beklenen_nem"), "sayi"], [T("durum")], [T("onerilen"), "sayi"]],
      d.gunler.map((g) => [g.tarih, sayi(g.beklenen_nem), g.sulama ? rozet(T("sula"), "sula") : rozet(T("sulama_gerekmez")), sayi(g.onerilen_hacim_m3)]));
  },
  async sulama() {
    const f = $("#sulama-formu"); if (!f.tarih.value) f.tarih.value = new Date().toISOString().slice(0, 10);
    const d = await api(`/api/parseller/${S.parsel}/sulama`);
    tablo($("#sulama-tablo"), [[T("tarih")], [T("sure"), "sayi"], [T("hacim"), "sayi"]],
      d.slice().reverse().map((s) => [s.tarih, sayi(s.sure_dk, 0), sayi(s.hacim_m3)]));
  },
  async rapor() {
    $$("#donem-sec button").forEach((b) => b.classList.toggle("aktif", b.dataset.donem === S.donem));
    const d = await api(`/api/parseller/${S.parsel}/rapor?donem=${S.donem}`);
    tablo($("#rapor-tablo"), [[T("donem")], [T("sulama_sayisi"), "sayi"], [T("hacim"), "sayi"]],
      d.satirlar.map((s) => [s.donem, s.sulama_sayisi, sayi(s.toplam_hacim_m3)]));
    $("#rapor-toplam").textContent = `${T("toplam")}: ${sayi(d.toplam_m3)} m³`;
  },
  async parseller() {
    tablo($("#parsel-tablo"), [[T("ad")], [T("alan"), "sayi"], [T("urun")], [T("toprak")], [T("bolge")]],
      S.parseller.map((p) => [p.ad, sayi(p.alan_m2, 0), p.urun, p.toprak_tipi, p.bolge_kodu]));
    $("#parsel-formu").classList.toggle("gizli", S.kullanici.rol === "danisman");
  },
  async veri() {},
};

async function goster(sayfa) {
  S.sayfa = sayfa;
  $$(".menu a").forEach((a) => a.classList.toggle("aktif", a.dataset.sayfa === sayfa));
  $$("section").forEach((s) => s.classList.toggle("gizli", s.dataset.bolum !== sayfa));
  $("#parsel-sec-kutu").classList.toggle("gizli", ["parseller", "veri"].includes(sayfa));
  try { await SAYFA[sayfa](); } catch (e) { alertYerine(e); }
}
function alertYerine(e) { console.error(e); const m = $(`section[data-bolum="${S.sayfa}"] .mesaj`) || $("#takvim-ozet"); if (m) mesaj(m, String(e.message || e), false); }

async function parselleriYukle() {
  S.parseller = await api("/api/parseller");
  const sec = $("#parsel-sec"); sec.replaceChildren(...S.parseller.map((p) => new Option(p.ad, p.id)));
  if (!S.parseller.some((p) => p.id === S.parsel)) S.parsel = S.parseller[0]?.id ?? null;
  sec.value = S.parsel ?? "";
}

async function girisYapildi(cevap) {
  S.token = cevap.token; S.kullanici = cevap.kullanici; sessionStorage.setItem("oturum", JSON.stringify(cevap));
  $("#giris-ekrani").classList.add("gizli"); $("#uygulama").classList.remove("gizli"); $("#cikis").classList.remove("gizli");
  metinleriYaz(); await parselleriYukle(); await goster(S.sayfa);
}

// ---------- Olaylar ----------
async function basla() {
  S.meta = await api("/api/meta");
  for (const [ad, liste] of [["urun", S.meta.urun], ["toprak", S.meta.toprak], ["bolge", S.meta.bolge]])
    $(`#parsel-formu [name=${ad}]`).replaceChildren(...liste.map((x) => new Option(x, x)));
  metinleriYaz();

  $$(".dil-sec button").forEach((b) => b.addEventListener("click", () => {
    S.dil = b.dataset.dil; localStorage.setItem("dil", S.dil); metinleriYaz(); if (S.token) goster(S.sayfa); }));
  $$(".menu a").forEach((a) => a.addEventListener("click", () => goster(a.dataset.sayfa)));
  $("#parsel-sec").addEventListener("change", (e) => { S.parsel = Number(e.target.value); goster(S.sayfa); });
  $$("#donem-sec button").forEach((b) => b.addEventListener("click", () => { S.donem = b.dataset.donem; goster("rapor"); }));
  $("#cikis").addEventListener("click", () => { sessionStorage.removeItem("oturum"); location.reload(); });

  $("#giris-formu").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await girisYapildi(await api("/api/giris", { method: "POST", body: JSON.stringify({ kullanici: f.kullanici.value, parola: f.parola.value }) })); }
    catch { $("#giris-hata").textContent = T("hatali_giris"); }
  });
  $("#sulama-formu").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await api(`/api/parseller/${S.parsel}/sulama`, { method: "POST", body: JSON.stringify({ tarih: f.tarih.value, sure_dk: Number(f.sure_dk.value), hacim_m3: Number(f.hacim_m3.value) }) });
          mesaj($("#sulama-mesaj"), T("kaydedildi"), true); SAYFA.sulama(); }
    catch (err) { mesaj($("#sulama-mesaj"), err.message, false); }
  });
  $("#parsel-formu").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await api("/api/parseller", { method: "POST", body: JSON.stringify({ ad: f.ad.value, alan_m2: Number(f.alan_m2.value), urun: f.urun.value, toprak: f.toprak.value, bolge: f.bolge.value }) });
          mesaj($("#parsel-mesaj"), T("kaydedildi"), true); f.ad.value = ""; await parselleriYukle(); SAYFA.parseller(); }
    catch (err) { mesaj($("#parsel-mesaj"), err.message, false); }
  });
  $("#veri-formu").addEventListener("submit", async (e) => {
    e.preventDefault(); const dosya = e.target.dosya.files[0]; if (!dosya) return;
    try { const d = await api("/api/nem/ice-aktar", { method: "POST", body: JSON.stringify({ csv: await dosya.text() }) });
          mesaj($("#veri-mesaj"), `${d.eklenen} ${T("eklendi")} · ${d.hatalar.length} ${T("hatali_satir")}`, d.hatalar.length === 0);
          tablo($("#veri-hatalar"), [[T("satir"), "sayi"], [T("neden")]], d.hatalar.map((h) => [h.satir, h.neden])); }
    catch (err) { mesaj($("#veri-mesaj"), err.message, false); }
  });
  $("#rapor-indir").addEventListener("click", async () => {
    const r = await fetch(`/api/parseller/${S.parsel}/rapor.csv?donem=${S.donem}`, { headers: { Authorization: "Bearer " + S.token } });
    const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob());
    a.download = (r.headers.get("content-disposition") || "").split('filename="')[1]?.replace('"', "") || "rapor.csv"; a.click();
  });

  const kayit = sessionStorage.getItem("oturum");
  if (kayit) { try { S.token = JSON.parse(kayit).token; await api("/api/parseller"); await girisYapildi(JSON.parse(kayit)); return; } catch { sessionStorage.removeItem("oturum"); S.token = null; } }
}
document.addEventListener("DOMContentLoaded", basla);
