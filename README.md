# 💧 AQUA-PLAN · Sulama Takvimi ve Gösterge Paneli (P32)

Toprak nem ölçümlerini ve sulama kayıtlarını parsel bazında **tek panelde** birleştiren,
nem açığına göre **sulama hacmi** hesaplayan, **7 günlük sulama takvimi** öneren ve
**tüketim raporu** üreten prototip. "Yazılım Geliştirme Gereksinimleri ve Proje Yönetimi"
dersi final projesi (AB başvuru şablonu, TRL 3 → 5) için hazırlanmıştır.

> Pilotlar (Konya, TR · Murcia, ES), ortaklar ve kullanıcılar kurgusaldır. Sensör verisi simülasyondur.

## Kurulum ve çalıştırma
Gereksinim: Python 3.10+

```bash
git clone <depo-adresi>
cd aqua-plan
pip install -r requirements.txt
streamlit run app.py          # http://localhost:8501
```

**Demo kullanıcıları** (parola hepsi için `demo123`):

| Kullanıcı | Rol | Gördüğü parseller |
|---|---|---|
| `ahmet` | Üretici | Konya-1 Buğday, Konya-2 Pancar |
| `ayse` | Üretici | Konya-3 Mısır |
| `carmen` | Üretici | Murcia-1 Marul, Murcia-2 Kavun |
| `jose` | Üretici | Murcia-3 Limon |
| `danisman_tr` | Tarım danışmanı | 3 Konya parseli |
| `danisman_es` | Tarım danışmanı | Murcia-1, Murcia-2 (Limon'a erişemez → 403) |
| `yonetici` | Yönetici | Hepsi |

## Ekranlar ve gereksinimler
| Ekran | Gereksinim |
|---|---|
| Parseller: listele, yeni parsel ekle (alan ≤ 0 reddedilir) | FG-01 |
| Nem verisi içe aktar: CSV yükle, hatalı satırlar raporlanır | FG-02 |
| Sulama kaydı: tarih, süre, hacim (gelecek tarih / negatif değer reddedilir) | FG-03 |
| Panel: bugünkü öneri (hacim) + nem ve sulama aynı grafikte | FG-04, FG-06 |
| Sulama takvimi: 7 gün, eşik altına düşen günlere hacim önerisi | FG-05 |
| Tüketim raporu: haftalık / aylık, CSV indir | FG-07 |
| Rol bazlı erişim (üretici / danışman / yönetici) | FG-08 |
| Mobil görünüm (≤ 400 px), TR / EN dil seçimi | KG-02, KG-03 |

## Hesap yöntemi (FAO-56 sadeleştirilmiş)
```
hacim (m³) = (tarla kapasitesi − ölçülen nem) / 100 × kök derinliği (m) × alan (m²) / sulama verimi
eşik (%)   = solma noktası + (tarla kapasitesi − solma noktası) × (1 − p)
```
Nem eşiğin altındaysa sulama önerilir. Toprak, ürün ve bölge katsayıları `aquaplan/hesap.py` içindedir.
Elle hesaplanmış referans değerler: `data/referans_hesap.csv` (TV-03).

## Örnek veri
`python -m aquaplan.simulasyon` → `data/nem_olcumleri.csv` (6 parsel × 30 gün × saatlik = 4.320 satır)
ve `data/sulama_kayitlari.csv`. Veri kurala bağlıdır: nem gündüz daha hızlı olmak üzere buharlaşmayla düşer,
sulama ve yağmurla yükselir; yalnızca yağmur ve ölçüm gürültüsü rastgeledir. Sabit tohum (`seed=42`)
sayesinde her çalıştırmada aynı veri üretilir.

## Testler (Ek 1 · TV-01…TV-10)
```bash
pytest -v
```
| Test | Ne sınanıyor | Tür |
|---|---|---|
| TV-01 | Parsel ekleme + CSV içe aktarma, hatalı satır raporu | Başarılı akış + geçersiz girdi |
| TV-02 | Sulama kaydı ve nem serisi aynı zaman ekseninde | Başarılı akış |
| TV-03 | 6 parselde hacim, referansa göre ≤ ±%5; nem = eşik | Sınır durumu |
| TV-04 | 7 günlük takvim, eşik altı her güne öneri | Başarılı akış |
| TV-05 | Rapor toplamı = kayıt toplamı (haftalık, aylık) | Başarılı akış |
| TV-06 | Negatif hacim, gelecek tarih reddedilir | Geçersiz girdi |
| TV-07 | Danışman atanmadığı parselde 403 | Rol sınırı |
| TV-08 | Panel açılışı, 5 ölçüm ortalaması ≤ 2 sn | Performans |
| TV-09 | 390 px mobil ekranda yatay kaydırma yok | Elle / ekran görüntüsü |
| TV-10 | Dil değişince menü metinleri değişir | Başarılı akış |

Son çalıştırma çıktısı: `docs/test_raporu.txt` · Ekran görüntüleri: `docs/ekran/`

## Mimari
Streamlit arayüzü (`app.py`) → iş kuralları ve rol kontrolü (`aquaplan/db.py`) → hesap motoru
(`aquaplan/hesap.py`) → SQLite. Sensör ve hava durumu servisleri simülasyonla taklit edilir
(`aquaplan/simulasyon.py`). Parolalar özetlenerek (SHA-256) saklanır.

## Lisans
MIT · © 2026 Mert Aydın
