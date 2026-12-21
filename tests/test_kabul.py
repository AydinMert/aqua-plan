"""Kabul testleri TV-01…TV-10 (Ek 1). Çalıştır: pytest -v"""
import csv
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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
    # aynı dosya tekrar yüklenirse ölçüm çiftlenmez
    eklenen, hatalar = db.nem_ice_aktar(con, hatali, {pid})
    assert eklenen == 0 and [h[0] for h in hatalar] == [2, 3, 4, 5, 6]
    # JSON biçimi (sensör ağ geçidi): geçerli kayıt eklenir, hatalı kayıt raporlanır
    eklenen, hatalar = db.nem_ice_aktar_json(con, [
        {"parsel": "Konya-4 Arpa", "zaman": "2026-07-01T04:00", "nem_yuzde": 24.8, "kaynak": "sensör"},
        {"parsel": "Konya-4 Arpa", "zaman": "2026-07-01T05:00", "nem_yuzde": "yok"}], {pid})
    assert eklenen == 1 and [h[0] for h in hatalar] == [2]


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
        # takvimin ilk günü paneldeki "bugünkü öneri" ile aynıdır
        assert t[0]["onerilen_hacim_m3"] == sulama_hacmi(prm, son)
    marul = db.parametre(db.parsel(con, yon, db.parsel_id(con, "Murcia-1 Marul")))
    assert any(g["sulama"] for g in takvim(marul, marul.esik + 0.5, date(2026, 7, 1)))
    # hava durumu (örnek servis): yağışlı gün ertesi günün nemini artırır
    bugday = db.parametre(db.parsel(con, yon, db.parsel_id(con, "Konya-1 Buğday")))
    kuru = [{"et0_mm": 6.5, "yagis_mm": 0.0}] * 7
    yagisli = [{"et0_mm": 6.5, "yagis_mm": 0.0}, {"et0_mm": 6.5, "yagis_mm": 10.0}] + kuru[2:]
    assert (takvim(bugday, 25, date(2026, 7, 1), hava=yagisli)[2]["beklenen_nem"]
            > takvim(bugday, 25, date(2026, 7, 1), hava=kuru)[2]["beklenen_nem"])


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


@pytest.fixture
def istemci():
    import api
    api.con = db.ornek_veriyle_kur()       # her test temiz örnek veriyle başlar
    return TestClient(api.app)


def token(istemci, uid):
    r = istemci.post("/api/giris", json={"kullanici": uid, "parola": db.DEMO_PAROLA})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


# TV-07 (API) · FG-08: HTTP düzeyinde 403 ve girişsiz erişimde 401
def test_tv07_api_403(istemci):
    h = token(istemci, "danisman_es")
    limon = db.parsel_id(__import__("api").con, "Murcia-3 Limon")
    assert istemci.get(f"/api/parseller/{limon}/panel", headers=h).status_code == 403
    assert istemci.get(f"/api/parseller/{limon}/panel").status_code == 401
    r = istemci.post("/api/parseller", headers=h, json={"ad": "X", "alan_m2": 1, "urun": "marul",
                                                       "toprak": "kumlu", "bolge": "ES-MUR"})
    assert r.status_code == 403
    # danışman atanmadığı parsele JSON ile de veri yükleyemez
    r = istemci.post("/api/nem/ice-aktar", headers=h, json={"olcumler": [
        {"parsel": "Murcia-3 Limon", "zaman": "2026-07-01T00:00", "nem_yuzde": 30}]})
    assert r.status_code == 200 and r.json()["eklenen"] == 0


# TV-06 (API) · geçersiz girdi HTTP 422 döner
def test_tv06_api_422(istemci):
    h = token(istemci, "ahmet")
    r = istemci.post("/api/parseller/1/sulama", headers=h, json={"tarih": "2026-06-10", "sure_dk": 30, "hacim_m3": -5})
    assert r.status_code == 422 and "negatif" in r.json()["hata"]
    r = istemci.post("/api/parseller", headers=h, json={"ad": "Y", "alan_m2": 0, "urun": "buğday",
                                                       "toprak": "tınlı", "bolge": "TR-KON"})
    assert r.status_code == 422
    # ölçümü olmayan yeni parselde takvim istenirse anlaşılır hata (422), sunucu hatası değil
    r = istemci.post("/api/parseller", headers=h, json={"ad": "Konya-5 Boş", "alan_m2": 1000, "urun": "buğday",
                                                       "toprak": "tınlı", "bolge": "TR-KON"})
    assert r.status_code == 201
    r = istemci.get(f"/api/parseller/{r.json()['id']}/takvim", headers=h)
    assert r.status_code == 422 and "nem" in r.json()["hata"]
    # takvim hava durumu örnek servisinin tahminini kullanır
    r = istemci.get("/api/parseller/1/takvim", headers=h)
    assert r.status_code == 200 and [g["yagis_mm"] for g in r.json()["gunler"]][3] == 6.0


# TV-08 · KG-01: panel açılışı (sayfa + panel verisi), 5 ölçüm ortalaması ≤ 2 sn
def test_tv08_panel_suresi(istemci):
    h = token(istemci, "yonetici")
    sureler = []
    for _ in range(5):
        t0 = time.perf_counter()
        assert istemci.get("/").status_code == 200
        for pid in (1, 2, 3):
            r = istemci.get(f"/api/parseller/{pid}/panel", headers=h)
            assert r.status_code == 200 and len(r.json()["nem"]) == 30 * 24
        sureler.append(time.perf_counter() - t0)
    ort = sum(sureler) / len(sureler)
    print(f"TV-08 ortalama açılış (3 parsel × 30 gün): {ort:.3f} sn · ölçümler: {[round(s, 3) for s in sureler]}")
    assert ort <= 2.0


# TV-10 · KG-03: dil değişince menü ve etiket metinleri değişir
def test_tv10_dil_degisimi(istemci):
    dil = istemci.get("/api/meta").json()["dil"]
    assert dil["tr"].keys() == dil["en"].keys()
    menu = ["panel", "takvim", "sulama", "rapor", "parseller", "veri"]
    assert [dil["en"][m] for m in menu][0] == "Dashboard"
    farkli = [k for k in dil["tr"] if dil["tr"][k] != dil["en"][k]]
    assert set(menu) - {"panel"} <= set(farkli)
    sayfa = (KOK / "static" / "index.html").read_text(encoding="utf-8")
    import re
    assert set(re.findall(r'data-t="(\w+)"', sayfa)) <= dil["tr"].keys()   # sayfadaki her metin sözlükte var
