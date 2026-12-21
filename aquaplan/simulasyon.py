"""Sentetik nem verisi üretici (FG-02 için örnek veri).

Tamamen rastgele değil: nem her saat buharlaşmayla (gündüz daha hızlı) düşer,
sulama veya yağmurla yükselir. Yalnızca yağmur günleri ve küçük ölçüm gürültüsü
rastgeledir. Sabit tohum (seed=42) sayesinde her çalıştırmada aynı veri çıkar.
"""
import csv
import json
import sys
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

from .hesap import ParselParam, sulama_hacmi

PARSELLER = [
    # ad, alan, ürün, toprak, bölge, sahip
    ("Konya-1 Buğday", 20000, "buğday", "tınlı", "TR-KON", "ahmet"),
    ("Konya-2 Pancar", 15000, "şeker pancarı", "killi", "TR-KON", "ahmet"),
    ("Konya-3 Mısır", 12000, "mısır", "tınlı", "TR-KON", "ayse"),
    ("Murcia-1 Marul", 5000, "marul", "kumlu", "ES-MUR", "carmen"),
    ("Murcia-2 Kavun", 8000, "kavun", "tınlı", "ES-MUR", "carmen"),
    ("Murcia-3 Limon", 10000, "limon", "killi", "ES-MUR", "jose"),
]
# Bölgeye göre yaz ayında günlük yağmur olasılığı ve yağmur miktarı (% nem artışı)
YAGMUR = {"TR-KON": (0.07, (2, 6)), "ES-MUR": (0.04, (1, 4))}


def _carpan(saat):
    """Gündüz (06-18) buharlaşma daha yüksek, gece düşük."""
    return 1 + 0.8 * math.sin(math.pi * (saat - 6) / 12) if 6 <= saat <= 18 else 0.3


_TOPLAM = sum(_carpan(h) for h in range(24))


def uret(baslangic=datetime(2026, 6, 1), gun=30, seed=42):
    rnd = random.Random(seed)
    olcumler, sulamalar = [], []
    for ad, alan, urun, toprak, bolge, _ in PARSELLER:
        p = ParselParam(alan, urun, toprak, bolge)
        nem = p.tk - rnd.uniform(2, 5)
        for s in range(gun * 24):
            t = baslangic + timedelta(hours=s)
            nem -= p.gunluk_dusus * _carpan(t.hour) / _TOPLAM
            if t.hour == 0 and rnd.random() < YAGMUR[bolge][0]:
                nem = min(p.tk, nem + rnd.uniform(*YAGMUR[bolge][1]))
            # Üretici sabah 07:00'de, eşiğin altındaysa (bazen 1 gün gecikerek) sular
            if t.hour == 7 and nem < p.esik and rnd.random() < 0.7:
                hacim = sulama_hacmi(p, nem)
                sure = round(hacim / (alan / 10000))  # debi ~1 m³/dk/ha
                sulamalar.append({"parsel": ad, "tarih": t.date().isoformat(),
                                  "sure_dk": sure, "hacim_m3": hacim})
                nem = p.tk
            olcum = round(nem + rnd.gauss(0, 0.2), 2)
            olcumler.append({"parsel": ad, "zaman": t.isoformat(timespec="minutes"),
                             "nem_yuzde": olcum, "kaynak": "simülasyon"})
    return olcumler, sulamalar


def yaz(klasor: Path, json_da=False):
    """CSV yazar; json_da=True ise nem ölçümlerini ağ geçidi biçiminde JSON olarak da yazar."""
    klasor.mkdir(parents=True, exist_ok=True)
    olcumler, sulamalar = uret()
    for dosya, satirlar in (("nem_olcumleri.csv", olcumler), ("sulama_kayitlari.csv", sulamalar)):
        with open(klasor / dosya, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(satirlar[0]))
            w.writeheader()
            w.writerows(satirlar)
    if json_da:
        with open(klasor / "nem_olcumleri.json", "w", encoding="utf-8") as f:
            json.dump(olcumler, f, ensure_ascii=False)
    return len(olcumler), len(sulamalar)


if __name__ == "__main__":
    # python -m aquaplan.simulasyon [--json]
    print(yaz(Path(__file__).resolve().parent.parent / "data", json_da="--json" in sys.argv[1:]))
