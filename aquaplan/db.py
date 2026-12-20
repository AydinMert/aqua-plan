"""SQLite veri katmanı (ER diyagramındaki 6 tablo) ve iş kuralları (FG-01…FG-03, FG-07, FG-08)."""
import csv
import hashlib
import io
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .hesap import BOLGE, TOPRAK, URUN, ParselParam
from .simulasyon import PARSELLER

SEMA = """
CREATE TABLE IF NOT EXISTS kullanici (id TEXT PRIMARY KEY, ad TEXT, rol TEXT, dil TEXT, parola_hash TEXT);
CREATE TABLE IF NOT EXISTS parsel (id INTEGER PRIMARY KEY AUTOINCREMENT, ad TEXT UNIQUE, alan_m2 REAL,
    urun TEXT, toprak_tipi TEXT, bolge_kodu TEXT, sahip_id TEXT REFERENCES kullanici(id));
CREATE TABLE IF NOT EXISTS danisman_atama (danisman_id TEXT REFERENCES kullanici(id),
    parsel_id INTEGER REFERENCES parsel(id), PRIMARY KEY (danisman_id, parsel_id));
CREATE TABLE IF NOT EXISTS nem_olcumu (id INTEGER PRIMARY KEY AUTOINCREMENT, parsel_id INTEGER REFERENCES parsel(id),
    zaman TEXT, nem_yuzde REAL, kaynak TEXT);
CREATE TABLE IF NOT EXISTS sulama_kaydi (id INTEGER PRIMARY KEY AUTOINCREMENT, parsel_id INTEGER REFERENCES parsel(id),
    tarih TEXT, sure_dk INTEGER, hacim_m3 REAL);
CREATE TABLE IF NOT EXISTS sulama_onerisi (id INTEGER PRIMARY KEY AUTOINCREMENT, parsel_id INTEGER REFERENCES parsel(id),
    tarih TEXT, onerilen_hacim_m3 REAL, durum TEXT);
CREATE INDEX IF NOT EXISTS ix_nem ON nem_olcumu(parsel_id, zaman);
"""

DEMO_PAROLA = "demo123"
KULLANICILAR = [
    ("ahmet", "Ahmet Yılmaz", "uretici", "tr"),
    ("ayse", "Ayşe Demir", "uretici", "tr"),
    ("carmen", "Carmen López", "uretici", "en"),
    ("jose", "José Martínez", "uretici", "en"),
    ("danisman_tr", "Dr. Mehmet Kaya", "danisman", "tr"),
    ("danisman_es", "Dr. Lucía Romero", "danisman", "en"),
    ("yonetici", "Pilot Lideri", "yonetici", "tr"),
]
ATAMALAR = {"danisman_tr": ["Konya-1 Buğday", "Konya-2 Pancar", "Konya-3 Mısır"],
            "danisman_es": ["Murcia-1 Marul", "Murcia-2 Kavun"]}
DATA = Path(__file__).resolve().parent.parent / "data"


class GirdiHatasi(ValueError):
    """Geçersiz kullanıcı girdisi (TV-06)."""


class ErisimHatasi(PermissionError):
    """Rol sınırı ihlali, HTTP 403 karşılığı (TV-07)."""
    kod = 403


def parola_hash(parola: str) -> str:
    return hashlib.sha256(("aquaplan:" + parola).encode()).hexdigest()


def baglan(yol=":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(yol, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SEMA)
    return con


def ornek_veriyle_kur(yol=":memory:") -> sqlite3.Connection:
    con = baglan(yol)
    if con.execute("SELECT COUNT(*) FROM kullanici").fetchone()[0]:
        return con
    for uid, ad, rol, dil in KULLANICILAR:
        con.execute("INSERT INTO kullanici VALUES (?,?,?,?,?)", (uid, ad, rol, dil, parola_hash(DEMO_PAROLA)))
    for ad, alan, urun, toprak, bolge, sahip in PARSELLER:
        parsel_ekle(con, sahip, ad, alan, urun, toprak, bolge)
    for d, adlar in ATAMALAR.items():
        for a in adlar:
            con.execute("INSERT INTO danisman_atama SELECT ?, id FROM parsel WHERE ad=?", (d, a))
    with open(DATA / "nem_olcumleri.csv", encoding="utf-8") as f:
        nem_ice_aktar(con, f.read())
    with open(DATA / "sulama_kayitlari.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pid = parsel_id(con, r["parsel"])
            con.execute("INSERT INTO sulama_kaydi (parsel_id,tarih,sure_dk,hacim_m3) VALUES (?,?,?,?)",
                        (pid, r["tarih"], int(r["sure_dk"]), float(r["hacim_m3"])))
    con.commit()
    return con


def giris(con, uid: str, parola: str):
    r = con.execute("SELECT * FROM kullanici WHERE id=?", (uid,)).fetchone()
    if not r or r["parola_hash"] != parola_hash(parola):
        return None
    return dict(r)


def parsel_id(con, ad):
    r = con.execute("SELECT id FROM parsel WHERE ad=?", (ad,)).fetchone()
    return r["id"] if r else None


# ---------- FG-01 ----------
def parsel_ekle(con, sahip_id, ad, alan_m2, urun, toprak, bolge):
    ad = (ad or "").strip()
    if not ad:
        raise GirdiHatasi("Parsel adı boş olamaz.")
    try:
        alan_m2 = float(alan_m2)
    except (TypeError, ValueError):
        raise GirdiHatasi("Alan sayı olmalıdır.")
    if alan_m2 <= 0:
        raise GirdiHatasi("Alan 0'dan büyük olmalıdır.")
    if urun not in URUN or toprak not in TOPRAK or bolge not in BOLGE:
        raise GirdiHatasi("Ürün, toprak tipi veya bölge listede yok.")
    if parsel_id(con, ad):
        raise GirdiHatasi("Bu adla bir parsel zaten var.")
    cur = con.execute("INSERT INTO parsel (ad,alan_m2,urun,toprak_tipi,bolge_kodu,sahip_id) VALUES (?,?,?,?,?,?)",
                      (ad, alan_m2, urun, toprak, bolge, sahip_id))
    con.commit()
    return cur.lastrowid


# ---------- FG-08 ----------
def gorunen_parseller(con, kullanici):
    rol, uid = kullanici["rol"], kullanici["id"]
    if rol == "yonetici":
        q, a = "SELECT * FROM parsel ORDER BY id", ()
    elif rol == "danisman":
        q = "SELECT p.* FROM parsel p JOIN danisman_atama d ON d.parsel_id=p.id WHERE d.danisman_id=? ORDER BY p.id"
        a = (uid,)
    else:
        q, a = "SELECT * FROM parsel WHERE sahip_id=? ORDER BY id", (uid,)
    return [dict(r) for r in con.execute(q, a)]


def erisim_kontrol(con, kullanici, pid):
    if pid not in {p["id"] for p in gorunen_parseller(con, kullanici)}:
        raise ErisimHatasi("403 · Bu parsele erişim yetkiniz yok.")


def parsel(con, kullanici, pid):
    erisim_kontrol(con, kullanici, pid)
    return dict(con.execute("SELECT * FROM parsel WHERE id=?", (pid,)).fetchone())


def parametre(p: dict) -> ParselParam:
    return ParselParam(p["alan_m2"], p["urun"], p["toprak_tipi"], p["bolge_kodu"])


# ---------- FG-02 ----------
def nem_ice_aktar(con, csv_metni: str, izinli_parseller=None):
    """CSV: parsel,zaman,nem_yuzde[,kaynak]. Hatalı satırlar atlanır ve raporlanır."""
    eklenen, hatalar = 0, []
    okur = csv.DictReader(io.StringIO(csv_metni))
    eksik = {"parsel", "zaman", "nem_yuzde"} - set(okur.fieldnames or [])
    if eksik:
        raise GirdiHatasi("CSV başlığında eksik sütun: " + ", ".join(sorted(eksik)))
    for i, r in enumerate(okur, start=2):
        pid = parsel_id(con, (r.get("parsel") or "").strip())
        if not pid or (izinli_parseller is not None and pid not in izinli_parseller):
            hatalar.append((i, "Bilinmeyen veya yetkisiz parsel"))
            continue
        try:
            zaman = datetime.fromisoformat(r["zaman"]).isoformat(timespec="minutes")
        except (TypeError, ValueError):
            hatalar.append((i, "Geçersiz zaman"))
            continue
        try:
            nem = float(r["nem_yuzde"])
        except (TypeError, ValueError):
            hatalar.append((i, "Nem değeri eksik veya sayı değil"))
            continue
        if not 0 <= nem <= 100:
            hatalar.append((i, "Nem 0–100 aralığında olmalı"))
            continue
        con.execute("INSERT INTO nem_olcumu (parsel_id,zaman,nem_yuzde,kaynak) VALUES (?,?,?,?)",
                    (pid, zaman, nem, r.get("kaynak") or "csv"))
        eklenen += 1
    con.commit()
    return eklenen, hatalar


def nem_serisi(con, kullanici, pid):
    erisim_kontrol(con, kullanici, pid)
    return [dict(r) for r in con.execute(
        "SELECT zaman, nem_yuzde FROM nem_olcumu WHERE parsel_id=? ORDER BY zaman", (pid,))]


def son_nem(con, pid):
    r = con.execute("SELECT zaman, nem_yuzde FROM nem_olcumu WHERE parsel_id=? ORDER BY zaman DESC LIMIT 1",
                    (pid,)).fetchone()
    return (r["zaman"], r["nem_yuzde"]) if r else (None, None)


# ---------- FG-03 ----------
def sulama_ekle(con, kullanici, pid, tarih: date, sure_dk, hacim_m3, bugun: date | None = None):
    erisim_kontrol(con, kullanici, pid)
    bugun = bugun or date.today()
    if tarih > bugun:
        raise GirdiHatasi("Gelecek tarihli sulama kaydı girilemez.")
    try:
        sure_dk, hacim_m3 = int(sure_dk), float(hacim_m3)
    except (TypeError, ValueError):
        raise GirdiHatasi("Süre ve hacim sayı olmalıdır.")
    if hacim_m3 < 0 or sure_dk < 0:
        raise GirdiHatasi("Süre ve hacim negatif olamaz.")
    cur = con.execute("INSERT INTO sulama_kaydi (parsel_id,tarih,sure_dk,hacim_m3) VALUES (?,?,?,?)",
                      (pid, tarih.isoformat(), sure_dk, hacim_m3))
    con.commit()
    return cur.lastrowid


def sulamalar(con, kullanici, pid):
    erisim_kontrol(con, kullanici, pid)
    return [dict(r) for r in con.execute(
        "SELECT tarih, sure_dk, hacim_m3 FROM sulama_kaydi WHERE parsel_id=? ORDER BY tarih", (pid,))]


# ---------- FG-05 (öneriyi kaydet) ----------
def onerileri_kaydet(con, pid, satirlar):
    con.execute("DELETE FROM sulama_onerisi WHERE parsel_id=? AND durum='öneri'", (pid,))
    for s in satirlar:
        if s["sulama"]:
            con.execute("INSERT INTO sulama_onerisi (parsel_id,tarih,onerilen_hacim_m3,durum) VALUES (?,?,?,'öneri')",
                        (pid, s["tarih"].isoformat(), s["onerilen_hacim_m3"]))
    con.commit()


# ---------- FG-07 ----------
def tuketim_raporu(con, kullanici, pid, donem="hafta"):
    """Haftalık (ISO hafta) veya aylık toplam hacim. Toplam = kayıtların toplamı (TV-05)."""
    kayitlar = sulamalar(con, kullanici, pid)
    gruplar = {}
    for k in kayitlar:
        d = date.fromisoformat(k["tarih"])
        anahtar = f"{d.isocalendar()[0]}-H{d.isocalendar()[1]:02d}" if donem == "hafta" else d.strftime("%Y-%m")
        g = gruplar.setdefault(anahtar, {"donem": anahtar, "sulama_sayisi": 0, "toplam_hacim_m3": 0.0})
        g["sulama_sayisi"] += 1
        g["toplam_hacim_m3"] = round(g["toplam_hacim_m3"] + k["hacim_m3"], 2)
    return list(gruplar.values())


def rapor_csv(satirlar) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=["donem", "sulama_sayisi", "toplam_hacim_m3"])
    w.writeheader()
    w.writerows(satirlar)
    w.writerow({"donem": "TOPLAM", "sulama_sayisi": sum(s["sulama_sayisi"] for s in satirlar),
                "toplam_hacim_m3": round(sum(s["toplam_hacim_m3"] for s in satirlar), 2)})
    return out.getvalue()
