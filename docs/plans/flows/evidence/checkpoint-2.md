# Kontrol noktası 2: ilk gösterilebilir sürüm

Yazıldı: 2026-12-24. Kod: `main`, `f2afba9` (PR #55'e kadar her şey); belgeler #56, duman testi
#57 ile.

Plan iki şey ister: sahibi ekranı iki dünyada görür; A2.0'ın eşikleri raporlanır.

## Ekranı görmek

Sahibin makinesinde, deponun kökünde. Her anahtar ve parola uydurma örnektir; sunucu yalnız
127.0.0.1'i dinler.

```bash
# 1. Bir PostgreSQL (örnek hesap flows/flows). Burada denenmedi: bu çalışma alanında Docker yok.
docker run -d --name tj-screen -p 5544:5432 \
  -e POSTGRES_USER=flows -e POSTGRES_PASSWORD=flows -e POSTGRES_DB=flows postgres:16

# 2. Örnek sunucu: iki dünyayı ve 50 aşamalı akışı kurar, onaylar, sunar.
PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/serve.py
```

Sonra `http://127.0.0.1:8811/ui#flows/supply-chain` (tedarik) ve
`#flows/lead-to-payment` (müşteri). Anahtar: `sample-screen-admin` (okur ve düzenler),
`sample-screen-reader` (yalnız okur). Başka bir PostgreSQL için `SCREEN_PG=host:port`.
Bitince: `docker rm -f tj-screen`.

## Eşikler

Bu çalışma alanında okunanlar (başsız Chrome 159, iki çekirdek, ekran kartı yok; sahibin
makinesi **değil**). Son sessiz ölçüm `bd1dc32` üstünde (kodu `main`'inkiyle aynı):
`evidence/screen/measure-time-quiet.txt`.

| Bölüm | Ölçü | Eşik | Okunan |
|---|---|---|---|
| Ekran | CSP ihlali | 0 | 0 |
| Ekran | 50 aşamada tanım ve ilk sayılar | ≤ 2 sn | 0,88 sn (yedi açılışın en yavaşı). 24 Aralık'taki sonraki koşularda 1,13–1,96 sn; en yavaşı sunucu yeni başlamışken |
| Ekran | p95 kare süresi, 1.000 nokta | ≤ 33 ms, **sahibin makinesinde** | burada 16,7 ms. Sahibin makinesinde **okunmadı** |
| Ekran | Az hareket istenince hareket eden öğe | 0 | 0 (üç akışta 4.144 öğe) |
| Ekran | Klavyeyle ulaşılamayan aşama | 0 | 0 (dört çizimde 67 kutu) |
| Düzenleme | Klavyeyle taşınamayan kutu | 0 | 0 (67 kutu) |
| Düzenleme | Okuyucuya görünen denetim | 0 | 0 |
| Düzenleme | Başka kutunun üstünde kalan kutu | 0 | 0 (dört çizimde ellişer taşıma) |
| Düzenleme | Saklama | ≤ 1 sn | 0,22 sn |
| Zaman | Değişiklikten sonra rotadan farklı sayı | 0 | 0 (90 durumda 6.516 sayı) |
| Zaman | Klavyeyle çalışmayan denetim | 0 | 0 |
| Zaman | Pencere ya da birim değişimi | ≤ 2 sn | 0,80 sn |
| Zaman | Yeniden sorulan adres | 0 | 0 (28 adres) |

On üç eşiğin on üçü burada tuttu. **Kapanmayan tek şey:** kare süresi eşiği sahibin makinesi
içindir ve orada okunmadı.

CI'da her PR'da tutulan (PR #57): ekran gerçek Chrome'da açılır; CSP ihlali 0, betik hatası 0,
sunucu dışına istek 0, kutular ve ilk sayı rotanınkiyle aynı.

## Sahibin makinesinde okunacak iki sayı

İlk sayıların süresi ve kare süresi makineye bağlıdır. Bunları Node ve Playwright kurmadan
okuyan bir betik denendi (`spike/owner/THRESHOLDS.md`):

```bash
PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/owner.py   # sunucu çalışırken, ikinci terminalde
```

Chrome'u pencerede açar, yaklaşık bir dakika sürer, iki satır yazar. macOS'ta **denenmedi**.

Denemenin beş eşiğinden biri (O1: iki ölçüm yolunun "en yavaş açılış"ı arasındaki fark ≤ 0,3 sn)
**tutmadı**: o sayı bu makinede koşudan koşuya eşikten çok oynuyor (eski betiğin kendi koşuları
arasında 0,48 sn). Kare süresi iki yolda aynı (16,7–16,8 ms), açılışların ortancaları arasındaki
fark en çok 0,09 sn. Önceden yazılan kurala göre eşik tutmayınca betik sahibine verilmeyecekti;
kullanılıp kullanılmayacağı sahibin kararıdır. Kullanılmazsa aynı iki sayı, sahibin makinesine
Node ve Playwright kurularak `measure.mjs` ile okunur.

## Görülmeyenler

- Sahibin makinesi, macOS, ekran kartıyla çizim; Firefox, Safari; gerçek ekran okuyucu.
- SQL Server'da hiçbir akış testi yok; Oracle'da yalnız küçük durumlar (`docs/docs/flows.md`'nin başı).
- Gerçek bir firmanın verisi: sayılar elle hesaplanmış iki uydurma dünyaya tutuluyor.
