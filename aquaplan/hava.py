"""Hava durumu servisi (taklit bileşen, mimaride kesik çizgi).

Gerçek bir hava durumu API'si yerine data/hava_durumu.json içindeki örnek yanıtı okur:
bölge başına günlük referans buharlaşma (ET0, mm) ve yağış (mm). Tahmini olmayan gün için
bölgenin varsayılan ET0 değeri ve 0 mm yağış kullanılır.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from .hesap import BOLGE

DOSYA = Path(__file__).resolve().parent.parent / "data" / "hava_durumu.json"


def _yukle():
    with open(DOSYA, encoding="utf-8") as f:
        veri = json.load(f)
    return {b: {g["tarih"]: g for g in gunler} for b, gunler in veri.items() if b in BOLGE}


_TAHMIN = _yukle()


def tahmin(bolge: str, baslangic: date, gun: int = 7):
    """[{tarih, et0_mm, yagis_mm, kaynak}] · kaynak: 'örnek servis' veya 'varsayılan'."""
    sonuc = []
    for i in range(gun):
        t = (baslangic + timedelta(days=i)).isoformat()
        g = _TAHMIN.get(bolge, {}).get(t)
        if g:
            sonuc.append({"tarih": t, "et0_mm": g["et0_mm"], "yagis_mm": g["yagis_mm"], "kaynak": "örnek servis"})
        else:
            sonuc.append({"tarih": t, "et0_mm": BOLGE[bolge][0], "yagis_mm": 0.0, "kaynak": "varsayılan"})
    return sonuc
