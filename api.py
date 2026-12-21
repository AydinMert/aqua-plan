"""AQUA-PLAN REST API (FastAPI). Çalıştır: uvicorn api:app --reload  →  http://localhost:8000"""
import secrets
import threading
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from aquaplan import db, hava
from aquaplan.dil import METIN
from aquaplan.hesap import BOLGE, TOPRAK, URUN, sulama_hacmi, takvim

# Sentetik veri Haziran 2026'yı kapsar; takvim verinin bittiği günden başlar.
DEMO_BUGUN = date(2026, 7, 1)
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="AQUA-PLAN API", version="1.0")
con = db.ornek_veriyle_kur()          # bellek içi SQLite; sunucu yeniden başlayınca örnek veriye döner
kilit = threading.Lock()
oturumlar: dict[str, dict] = {}       # token -> kullanıcı


@app.exception_handler(db.ErisimHatasi)
def _403(_: Request, e: db.ErisimHatasi):
    return JSONResponse(status_code=403, content={"hata": str(e)})


@app.exception_handler(db.GirdiHatasi)
def _422(_: Request, e: db.GirdiHatasi):
    return JSONResponse(status_code=422, content={"hata": str(e)})


def aktif_kullanici(authorization: str = Header(default="")):
    k = oturumlar.get(authorization.removeprefix("Bearer ").strip())
    if not k:
        raise HTTPException(401, "Giriş gerekli.")
    return k


# ---------- Giriş ----------
class Giris(BaseModel):
    kullanici: str
    parola: str


@app.post("/api/giris")
def giris(g: Giris):
    k = db.giris(con, g.kullanici.strip(), g.parola)
    if not k:
        raise HTTPException(401, "Kullanıcı adı veya parola hatalı.")
    token = secrets.token_urlsafe(24)
    oturumlar[token] = {x: k[x] for x in ("id", "ad", "rol", "dil")}
    return {"token": token, "kullanici": oturumlar[token]}


@app.get("/api/meta")
def meta():
    return {"urun": list(URUN), "toprak": list(TOPRAK), "bolge": list(BOLGE), "dil": METIN}


# ---------- FG-01 / FG-08 ----------
@app.get("/api/parseller")
def parseller(k=Depends(aktif_kullanici)):
    return db.gorunen_parseller(con, k)


class YeniParsel(BaseModel):
    ad: str
    alan_m2: float
    urun: str
    toprak: str
    bolge: str


@app.post("/api/parseller", status_code=201)
def parsel_ekle(p: YeniParsel, k=Depends(aktif_kullanici)):
    if k["rol"] == "danisman":
        raise db.ErisimHatasi("403 · Danışman parsel ekleyemez.")
    with kilit:
        pid = db.parsel_ekle(con, k["id"], p.ad, p.alan_m2, p.urun, p.toprak, p.bolge)
    return {"id": pid}


# ---------- FG-04 / FG-06 Panel ----------
@app.get("/api/parseller/{pid}/panel")
def panel(pid: int, k=Depends(aktif_kullanici)):
    prm = db.parametre(db.parsel(con, k, pid))
    zaman, son = db.son_nem(con, pid)
    return {
        "parsel": db.parsel(con, k, pid),
        "esik": prm.esik, "tk": prm.tk, "son_nem": son, "son_zaman": zaman,
        "oneri_m3": sulama_hacmi(prm, son) if son is not None else 0,
        "nem": db.nem_serisi(con, k, pid),
        "sulama": db.sulamalar(con, k, pid),
    }


# ---------- FG-05 ----------
@app.get("/api/parseller/{pid}/takvim")
def takvim_al(pid: int, k=Depends(aktif_kullanici)):
    prm = db.parametre(db.parsel(con, k, pid))
    _, son = db.son_nem(con, pid)
    if son is None:
        raise db.GirdiHatasi("Bu parselde henüz nem ölçümü yok; önce nem verisi içe aktarın.")
    tahmin = hava.tahmin(prm.bolge, DEMO_BUGUN)
    satirlar = takvim(prm, son, DEMO_BUGUN, hava=tahmin)
    with kilit:
        db.onerileri_kaydet(con, pid, satirlar)
    return {"esik": prm.esik, "tk": prm.tk, "son_nem": son,
            "gunler": [{**s, "tarih": s["tarih"].isoformat()} for s in satirlar]}


# ---------- FG-03 ----------
class Sulama(BaseModel):
    tarih: date
    sure_dk: int
    hacim_m3: float


@app.get("/api/parseller/{pid}/sulama")
def sulama_listesi(pid: int, k=Depends(aktif_kullanici)):
    return db.sulamalar(con, k, pid)


@app.post("/api/parseller/{pid}/sulama", status_code=201)
def sulama_ekle(pid: int, s: Sulama, k=Depends(aktif_kullanici)):
    with kilit:
        return {"id": db.sulama_ekle(con, k, pid, s.tarih, s.sure_dk, s.hacim_m3)}


# ---------- FG-07 ----------
@app.get("/api/parseller/{pid}/rapor")
def rapor(pid: int, donem: str = "hafta", k=Depends(aktif_kullanici)):
    satirlar = db.tuketim_raporu(con, k, pid, donem)
    return {"satirlar": satirlar, "toplam_m3": round(sum(s["toplam_hacim_m3"] for s in satirlar), 2)}


@app.get("/api/parseller/{pid}/rapor.csv", response_class=PlainTextResponse)
def rapor_csv(pid: int, donem: str = "hafta", k=Depends(aktif_kullanici)):
    ad = db.parsel(con, k, pid)["ad"].replace(" ", "_")
    return PlainTextResponse(db.rapor_csv(db.tuketim_raporu(con, k, pid, donem)), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="rapor_{ad}_{donem}.csv"'})


# ---------- FG-02 ----------
class IceAktarGovde(BaseModel):
    csv: str | None = None            # CSV metni (parsel,zaman,nem_yuzde[,kaynak])
    olcumler: list | None = None      # veya JSON ölçüm listesi [{parsel, zaman, nem_yuzde[, kaynak]}]


@app.post("/api/nem/ice-aktar")
def nem_ice_aktar(g: IceAktarGovde, k=Depends(aktif_kullanici)):
    if (g.csv is None) == (g.olcumler is None):
        raise db.GirdiHatasi("Gövdede 'csv' veya 'olcumler' alanlarından yalnızca biri olmalıdır.")
    izinli = {p["id"] for p in db.gorunen_parseller(con, k)}
    with kilit:
        if g.csv is not None:
            eklenen, hatalar = db.nem_ice_aktar(con, g.csv, izinli)
        else:
            eklenen, hatalar = db.nem_ice_aktar_json(con, g.olcumler, izinli)
    return {"eklenen": eklenen, "hatalar": [{"satir": s, "neden": n} for s, n in hatalar]}


# ---------- Hava durumu (örnek servis, taklit bileşen) ----------
@app.get("/api/hava/{bolge}")
def hava_tahmini(bolge: str, k=Depends(aktif_kullanici)):
    if bolge not in BOLGE:
        raise HTTPException(404, "Bölge bulunamadı.")
    return hava.tahmin(bolge, DEMO_BUGUN)


# ---------- Web arayüzü ----------
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
