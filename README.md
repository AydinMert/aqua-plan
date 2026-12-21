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
uvicorn api:app --reload      # http://localhost:8000  ·  API belgesi: http://localhost:8000/docs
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
| Nem verisi içe aktar: CSV veya JSON yükle; hatalı ve yinelenen satırlar raporlanır | FG-02 |
| Sulama kaydı: tarih, süre, hacim (gelecek tarih / negatif değer reddedilir) | FG-03 |
| Panel: bugünkü öneri (hacim) + nem ve sulama aynı grafikte | FG-04, FG-06 |
| Sulama takvimi: 7 gün, hava durumu tahminiyle; eşik altına düşen günlere hacim önerisi | FG-05 |
| Tüketim raporu: haftalık / aylık, CSV indir | FG-07 |
| Rol bazlı erişim (üretici / danışman / yönetici) | FG-08 |
| Mobil görünüm (≤ 400 px), TR / EN dil seçimi (ilk açılışta kullanıcının kendi dili) | KG-02, KG-03 |

Tüm işlemler REST API üzerinden yapılır; etkileşimli API belgesi `/docs` adresindedir.

## Hesap yöntemi (FAO-56 sadeleştirilmiş)
```
hacim (m³) = (tarla kapasitesi − ölçülen nem) / 100 × kök derinliği (m) × alan (m²) / sulama verimi
eşik (%)   = solma noktası + (tarla kapasitesi − solma noktası) × (1 − p)
```
Nem eşiğin altındaysa sulama önerilir. Toprak, ürün ve bölge katsayıları `aquaplan/hesap.py` içindedir.

**7 günlük takvim:** ilk gün son ölçülen nemle başlar (paneldeki "bugünkü öneri" ile aynı sonuç). Her gün sonunda
nemden o günün buharlaşması düşülür (`ETc = ET0 × Kc`, kök derinliğine bölünerek % puana çevrilir) ve yağış eklenir.
ET0 ve yağış, hava durumu servisinden gelir.
Elle hesaplanmış referans değerler: `data/referans_hesap.csv` (TV-03).

## Taklit (örnek) servisler
Mimaride kesik çizgiyle gösterilen iki bileşen prototipte örnek veriyle taklit edilir:
- **Sensör veri simülatörü** · `aquaplan/simulasyon.py`: saatlik nem verisi üretir (CSV; `--json` ile ağ geçidi biçiminde JSON da).
- **Hava durumu servisi** · `aquaplan/hava.py` + `data/hava_durumu.json`: bölge başına 7 günlük ET0 ve yağış tahmini.
  API: `GET /api/hava/{bolge}`. Takvim bu tahmini kullanır; tahmini olmayan günde bölgenin varsayılan ET0 değeri alınır.

Nem verisi `POST /api/nem/ice-aktar` ile iki biçimde gelebilir: `{"csv": "parsel,zaman,nem_yuzde\n..."}` veya
`{"olcumler": [{"parsel": "...", "zaman": "2026-07-01T00:00", "nem_yuzde": 24.8}]}`.

## Örnek veri
`python -m aquaplan.simulasyon [--json]` → `data/nem_olcumleri.csv` (6 parsel × 30 gün × saatlik = 4.320 satır)
ve `data/sulama_kayitlari.csv`. Veri kurala bağlıdır: nem gündüz daha hızlı olmak üzere buharlaşmayla düşer,
sulama ve yağmurla yükselir; yalnızca yağmur ve ölçüm gürültüsü rastgeledir. Sabit tohum (`seed=42`)
sayesinde her çalıştırmada aynı veri üretilir.

## Testler (Ek 1 · TV-01…TV-10)
```bash
pytest -v
```
| Test | Ne sınanıyor | Tür |
|---|---|---|
| TV-01 | Parsel ekleme + CSV/JSON içe aktarma, hatalı ve yinelenen satır raporu | Başarılı akış + geçersiz girdi |
| TV-02 | Sulama kaydı ve nem serisi aynı zaman ekseninde | Başarılı akış |
| TV-03 | 6 parselde hacim, referansa göre ≤ ±%5; nem = eşik | Sınır durumu |
| TV-04 | 7 günlük takvim, eşik altı her güne öneri; ilk gün = panel önerisi; yağış nemi artırır | Başarılı akış |
| TV-05 | Rapor toplamı = kayıt toplamı (haftalık, aylık) | Başarılı akış |
| TV-06 | Negatif hacim, gelecek tarih reddedilir; ölçümsüz parselde takvim 422 (API: HTTP 422) | Geçersiz girdi |
| TV-07 | Danışman atanmadığı parselde HTTP 403, girişsiz 401 | Rol sınırı |
| TV-08 | Sayfa + 3 parsel × 30 gün panel verisi, 5 ölçüm ortalaması ≤ 2 sn | Performans |
| TV-09 | 390 px mobil ekranda yatay kaydırma yok | Elle / ekran görüntüsü |
| TV-10 | Dil değişince menü ve etiket metinleri değişir | Başarılı akış |

Son çalıştırma çıktısı: `docs/test_raporu.txt` · Ekran görüntüleri: `docs/ekran/`

## Mimari
```
Tarayıcı (static/: HTML + CSS + JS, Chart.js)
   │  REST/JSON (Bearer token)
   ▼
FastAPI (api.py) ── giriş, rol kontrolü (401/403), girdi doğrulama (422)
   │
   ├─ aquaplan/db.py         iş kuralları, SQLite (ER diyagramındaki 6 tablo)
   ├─ aquaplan/hesap.py      hacim hesabı + 7 günlük takvim
   ├─ aquaplan/hava.py       hava durumu servisi (taklit bileşen, data/hava_durumu.json)
   └─ aquaplan/simulasyon.py sensör verisi simülatörü (taklit bileşen)
```
Veritabanı bellek içi SQLite'tır; sunucu yeniden başlayınca örnek veriye döner (demo için bilinçli tercih).
Parolalar özetlenerek (SHA-256) saklanır. Chart.js (MIT) `static/` içinde yerel olarak gelir.

## Canlı demo (Render)
Depodaki `render.yaml` ile [Render](https://render.com) üzerinde ücretsiz yayınlanır:
New → Blueprint → bu depo → Apply. Ücretsiz planda uygulama 15 dk boşta kalınca uyur, ilk açılış ~1 dk sürebilir.

## Lisans
MIT · © 2026 Mert Aydın
