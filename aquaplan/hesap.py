"""Sulama hacmi ve takvim hesabı (FG-04, FG-05).

FAO-56 yaklaşımının sadeleştirilmiş hâli:
  hacim (m³) = (hedef nem − ölçülen nem) / 100 × kök derinliği (m) × alan (m²) / sulama verimi
Nem yüzde hacimsel su içeriğidir (%). Hedef nem = tarla kapasitesi (TK).
Eşik = solma noktası + (TK − solma noktası) × (1 − p), p = izin verilen tüketim oranı.
"""
from dataclasses import dataclass
from datetime import date, timedelta

# Toprak tipi -> (tarla kapasitesi %, solma noktası %)
TOPRAK = {
    "kumlu": (15.0, 6.0),
    "tınlı": (28.0, 13.0),
    "killi": (38.0, 22.0),
}
# Ürün -> (kök derinliği m, izin verilen tüketim p, bitki katsayısı Kc)
URUN = {
    "buğday": (1.2, 0.55, 1.10),
    "şeker pancarı": (0.9, 0.55, 1.20),
    "mısır": (1.0, 0.55, 1.20),
    "marul": (0.4, 0.30, 1.00),
    "kavun": (1.0, 0.40, 1.05),
    "limon": (1.1, 0.50, 0.70),
}
# Bölge -> (referans buharlaşma ET0 mm/gün, sulama verimi)
BOLGE = {
    "TR-KON": (6.5, 0.75),   # Konya, yaz; yağmurlama / salma karışık
    "ES-MUR": (6.0, 0.90),   # Murcia, damla sulama
}


@dataclass
class ParselParam:
    alan_m2: float
    urun: str
    toprak: str
    bolge: str

    @property
    def tk(self):
        return TOPRAK[self.toprak][0]

    @property
    def sp(self):
        return TOPRAK[self.toprak][1]

    @property
    def kok_m(self):
        return URUN[self.urun][0]

    @property
    def esik(self):
        p = URUN[self.urun][1]
        return round(self.sp + (self.tk - self.sp) * (1 - p), 2)

    @property
    def verim(self):
        return BOLGE[self.bolge][1]

    @property
    def gunluk_dusus(self):
        """Günlük nem düşüşü (% puan): ETc (mm) / kök derinliği (mm) × 100."""
        et0 = BOLGE[self.bolge][0]
        kc = URUN[self.urun][2]
        return et0 * kc / (self.kok_m * 1000) * 100


def sulama_hacmi(p: ParselParam, nem: float) -> float:
    """Nemi tarla kapasitesine çıkarmak için gereken brüt hacim (m³). Nem eşikteyse veya üstündeyse 0."""
    if nem >= p.esik:
        return 0.0
    acik = max(p.tk - nem, 0.0) / 100
    return round(acik * p.kok_m * p.alan_m2 / p.verim, 2)


def takvim(p: ParselParam, son_nem: float, baslangic: date, gun: int = 7):
    """7 günlük takvim. Her gün nem düşer; eşik altına düşen günde TK'ya kadar sulama önerilir."""
    satirlar = []
    nem = son_nem
    for i in range(gun):
        g = baslangic + timedelta(days=i)
        nem = nem - p.gunluk_dusus
        hacim = sulama_hacmi(p, nem)
        satirlar.append({"tarih": g, "beklenen_nem": round(nem, 2),
                         "sulama": hacim > 0, "onerilen_hacim_m3": hacim})
        if hacim > 0:
            nem = p.tk
    return satirlar
