"""Kabul testleri TV-01…TV-10 (Ek 1). Çalıştır: pytest -v"""
import csv
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aquaplan import db
from aquaplan.hesap import sulama_hacmi, takvim

KOK = Path(__file__).resolve().parent.parent


@pytest.fixture
def con():
    return db.ornek_veriyle_kur()


def kul(con, uid):
    return db.giris(con, uid, db.DEMO_PAROLA)


# TV-01 · FG-01, FG-02: parsel tanımlama ve veri içe aktarma (başarılı akış + hatalı CSV)
def test_tv01_parsel_ve_veri_ice_aktarma(con):
    ahmet = kul(con, "ahmet")
    pid = db.parsel_ekle(con, "ahmet", "Konya-4 Arpa", 9000, "buğday", "tınlı", "TR-KON")
    assert "Konya-4 Arpa" in [p["ad"] for p in db.gorunen_parseller(con, ahmet)]
    with pytest.raises(db.GirdiHatasi):
        db.parsel_ekle(con, "ahmet", "Sıfır alan", 0, "buğday", "tınlı", "TR-KON")
    # örnek veri: 6 parsel × 30 gün × 24 saat
    assert con.execute("SELECT COUNT(*) FROM nem_olcumu").fetchone()[0] == 6 * 30 * 24
    hatali = ("parsel,zaman,nem_yuzde\n"
              "Konya-4 Arpa,2026-07-01T00:00,25.1\n"
              "Konya-4 Arpa,2026-07-01T01:00,\n"
              "Konya-4 Arpa,yanlis-tarih,24.0\n"
              "Olmayan Parsel,2026-07-01T02:00,24.0\n"
              "Konya-4 Arpa,2026-07-01T03:00,140\n")
    eklenen, hatalar = db.nem_ice_aktar(con, hatali, {pid})
    assert eklenen == 1 and [h[0] for h in hatalar] == [3, 4, 5, 6]


# TV-02 · FG-03, FG-06: sulama kaydı ve birleşik grafik (aynı zaman ekseni)
def test_tv02_sulama_kaydi_ve_birlesik_seri(con):
    ahmet = kul(con, "ahmet")
    pid = db.parsel_id(con, "Konya-1 Buğday")
    db.sulama_ekle(con, ahmet, pid, date(2026, 6, 20), 120, 250.5, bugun=date(2026, 7, 1))
    nem = db.nem_serisi(con, ahmet, pid)
    sul = db.sulamalar(con, ahmet, pid)
    assert any(s["hacim_m3"] == 250.5 for s in sul)
    ilk, son = nem[0]["zaman"][:10], nem[-1]["zaman"][:10]
    assert all(ilk <= s["tarih"] <= son for s in sul)  # iki seri aynı zaman aralığında


# TV-03 · FG-04: hacim hesabı referans tabloya göre ≤ ±%5 (sınır durumu: nem = eşik)
def test_tv03_hacim_referans_sapma(con):
    yon = kul(con, "yonetici")
    with open(KOK / "data" / "referans_hesap.csv", encoding="utf-8") as f:
        satirlar = list(csv.DictReader(f))
    for r in satirlar:
        prm = db.parametre(db.parsel(con, yon, db.parsel_id(con, r["parsel"])))
        hesap = sulama_hacmi(prm, float(r["nem_yuzde"]))
        ref = float(r["referans_hacim_m3"])
        if ref == 0:
            assert hesap == 0
        else:
            assert abs(hesap - ref) / ref <= 0.05, r["parsel"]


# TV-04 · FG-05: 7 günlük takvim, eşik altına düşen her güne sulama
def test_tv04_takvim(con):
    yon = kul(con, "yonetici")
    for p in db.gorunen_parseller(con, yon):
        prm = db.parametre(p)
        _, son = db.son_nem(con, p["id"])
        t = takvim(prm, son, date(2026, 7, 1))
        assert len(t) == 7
        for g in t:
            assert g["sulama"] == (g["beklenen_nem"] < prm.esik)
    marul = db.parametre(db.parsel(con, yon, db.parsel_id(con, "Murcia-1 Marul")))
    assert any(g["sulama"] for g in takvim(marul, marul.esik + 0.5, date(2026, 7, 1)))


# TV-05 · FG-07: rapor toplamı = kayıt toplamı
@pytest.mark.parametrize("donem", ["hafta", "ay"])
def test_tv05_rapor_toplami(con, donem):
    carmen = kul(con, "carmen")
    pid = db.parsel_id(con, "Murcia-1 Marul")
    rapor = db.tuketim_raporu(con, carmen, pid, donem)
    kayit = sum(s["hacim_m3"] for s in db.sulamalar(con, carmen, pid))
    assert round(sum(r["toplam_hacim_m3"] for r in rapor), 2) == round(kayit, 2)
    assert "TOPLAM" in db.rapor_csv(rapor)


# TV-06 · FG-03: geçersiz girdi (negatif hacim, gelecek tarih)
def test_tv06_gecersiz_girdi(con):
    ahmet = kul(con, "ahmet")
    pid = db.parsel_id(con, "Konya-1 Buğday")
    with pytest.raises(db.GirdiHatasi):
        db.sulama_ekle(con, ahmet, pid, date(2026, 6, 10), 30, -5, bugun=date(2026, 7, 1))
    with pytest.raises(db.GirdiHatasi):
        db.sulama_ekle(con, ahmet, pid, date(2026, 7, 2), 30, 50, bugun=date(2026, 7, 1))


# TV-07 · FG-08: rol sınırı, danışman atanmadığı parsele erişince 403
def test_tv07_rol_siniri(con):
    danisman = kul(con, "danisman_es")
    limon = db.parsel_id(con, "Murcia-3 Limon")     # danisman_es'e atanmadı
    with pytest.raises(db.ErisimHatasi) as e:
        db.nem_serisi(con, danisman, limon)
    assert e.value.kod == 403
    assert db.nem_serisi(con, danisman, db.parsel_id(con, "Murcia-1 Marul"))
    ayse = kul(con, "ayse")                          # üretici başkasının parselini göremez
    with pytest.raises(db.ErisimHatasi):
        db.sulamalar(con, ayse, db.parsel_id(con, "Konya-1 Buğday"))


def _giris(at, uid="ahmet"):
    at.run()
    at.text_input(key="uid").input(uid)
    at.text_input(key="pw").input(db.DEMO_PAROLA)
    at.button[0].click().run()
    return at


# TV-08 · KG-01: panel açılış süresi, 5 ölçüm ortalaması ≤ 2 sn
def test_tv08_panel_suresi():
    sureler = []
    for _ in range(5):
        at = AppTest.from_file(str(KOK / "app.py"), default_timeout=30)
        t0 = time.perf_counter()
        _giris(at)
        sureler.append(time.perf_counter() - t0)
        assert not at.exception and len(at.metric) == 4
    ort = sum(sureler) / len(sureler)
    print(f"TV-08 ortalama açılış: {ort:.3f} sn · ölçümler: {[round(s, 3) for s in sureler]}")
    assert ort <= 2.0


# TV-10 · KG-03: dil değişince menü metinleri değişir
def test_tv10_dil_degisimi():
    at = _giris(AppTest.from_file(str(KOK / "app.py"), default_timeout=30))
    tr = list(at.sidebar.radio(key="sayfa").options)
    at.sidebar.radio(key="dil").set_value("en").run()
    en = list(at.sidebar.radio(key="sayfa").options)
    assert tr[0] == "Panel" and en[0] == "Dashboard"
    assert all(a != b for a, b in zip(tr, en) if a != "Panel")
    assert at.caption[0].value.endswith("Dashboard")
