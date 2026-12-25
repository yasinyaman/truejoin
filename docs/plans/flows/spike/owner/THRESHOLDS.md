# Kontrol noktası 2: sahibin makinesinde okunacak iki sayı

Yazıldı: 2026-12-24, `feat/a2.6-screen-smoke` (`ce600f6` sonrası) üstünde, **ölçümden önce**.

## Öneri

Ekranın beş eşiğinden ikisi makineye bağlı: 50 aşamalı akışın ilk sayılarının ekrana gelmesi
(≤ 2 sn) ve 1.000 nokta hareket ederken p95 kare süresi (≤ 33 ms, **sahibin makinesinde**).
Bugüne kadar ikisi de yalnız bu çalışma alanında okundu (başsız Chrome, GPU yok, iki çekirdek);
`measure.mjs` Node ve Playwright istiyor, sahibin makinesinde ikisini de kurmak gerekir.

Öneri: `spike/screen/owner.py`. Duman testinin yardımcısıyla (`tests/flows/browser.py`: yalnız
kilitteki `websockets` ve makinedeki Chrome) aynı iki sayıyı okur, `bench/flows/thresholds.yaml`
ile karşılaştırır. Varsayılanı Chrome'u **pencerede** açmaktır (bir insanın gördüğü gibi, ekran
kartıyla); `--headless` ile başsız. Örnek sunucu (`serve.py`) ayrıca çalışıyor olmalı.

## Eşikler

| | Ölçü | Eşik |
|---|---|---|
| O1 | Burada, başsız, aynı oturumda: ilk sayılar (yedi açılışın en yavaşı), `owner.py` ile `measure.mjs` arasındaki fark | ≤ 0,3 sn |
| O2 | Aynı koşulda p95 kare süresi farkı; çizilen ve hareket eden nokta | ≤ 2 ms; ikisinde de 1.000 ve 1.000 |
| O3 | Pencerede (burada sanal ekranda, `xvfb-run`): baştan sona koşar, iki sayıyı verir, 1.000 nokta hareket eder | evet. Sayılar yazılır; burada ekran kartı olmadığı için eşikle karşılaştırılmaz |
| O4 | Tarayıcı yokken; sunucu çalışmıyorken | çökme yok: birer cümle (ikincisi sunucuyu başlatan komutu söyler), ayrı çıkış kodları |
| O5 | Koşudan sonra kalan Chrome süreci ve profil klasörü | 0 |

Tutmayan eşik tutmadı diye yazılır. O1 ya da O2 tutmazsa betik sahibine verilmez: iki ölçüm
yolu aynı şeyi okumuyor demektir.

## Denenmeyecek olan

- macOS, sahibin Chrome'u, ekran kartıyla çizim: betiğin amacı bunları sahibin makinesinde okumak.
- Sahibin makinesinde PostgreSQL'in Docker ile başlatılması (burada Docker yok).

## Sonuç (2026-12-24, `evidence/owner-trial.txt`)

| | Sonuç |
|---|---|
| O1 | **tutmadı.** Kayda geçen oturumda üç koşuda fark 0,21 / 0,20 / 0,07 sn (tuttu); ama aynı gün, kayda geçmeyen altı koşunun üçünde 0,83 / 0,49 / 0,81 sn (aşağıda). Bazen tutan eşik tutmuş sayılmaz |
| O2 | tuttu: p95 16,7–16,8 ms iki yolda da; 1.000 nokta çizildi, 1.000'i hareket etti |
| O3 | tuttu: sanal ekranda pencerede baştan sona koştu; ilk sayılar 1,64 sn, p95 16,7 ms (ekran kartı yok, eşikle karşılaştırılmaz) |
| O4 | tuttu: tarayıcı yokken tek cümle ve çıkış kodu 3; sunucu yokken başlatma komutunu söyleyen cümle ve çıkış kodu 2 |
| O5 | tuttu: kalan süreç 0, klasör yok |

**O1 neden tutmadı; yöntem mi, gürültü mü.** Eşiği "yedi açılışın en yavaşı" üstüne koydum; bu
sayı bu makinede koşudan koşuya eşikten çok oynuyor, yani eşik ölçtüğü şeyin gürültüsünün
altında kalmış. Hata benim, eşiği koyarken bakmadım:

- `measure.mjs`'in kendi en yavaşı bugün üç koşuda 1,13 / 1,61 / 1,47 sn (kendi içinde 0,48 sn);
  önceki günlerin sessiz koşularında 0,88 / 1,19 / 1,71 sn (`evidence/screen/measure-*-quiet.txt`).
- `owner.py`'nin dokuz başsız koşusunda en yavaş: 1,96 / 1,21 / 1,17 / 1,62 / 1,94 / 1,43 / 1,68 / 1,67 / 1,40 sn.
  1,96 ve 1,94, sunucu yeni başladıktan sonraki ilk açılış (iki kez denendi, ikisinde de öyle):
  `measure.mjs` bunu görmez, çünkü 50 aşamalı akıştan önce başka bir akışı açar.
- Ortancalar (birinci koşudan sonra eklenen sayım): `measure.mjs` 1,09–1,33 sn, `owner.py`
  1,04–1,33 sn; aynı oturumda aralarındaki fark en çok 0,09 sn.

Kayda geçmeyen altı koşunun satırları (terminalden, aynı gün; birincisi ve beşincisi sunucu
yeni başlamışken):

```
1.96 1.06 1.11 1.28 1.02 1.03 1.03
1.11 1.15 1.21 1.11 1.19 1.13 1.10
1.02 1.13 1.03 0.97 1.17 1.08 1.17
1.07 1.18 1.09 1.12 1.19 1.12 1.62
1.94 1.30 1.04 1.03 0.94 1.05 1.02
1.40 1.43 1.14 1.14 1.17 1.37 1.11
```
(`measure.mjs`: ilk dört koşunun oturumunda 1.05 1.08 1.13 1.07 1.12 1.09 1.12; altıncının
oturumunda, sunucu yeniden başladıktan sonra ilk olarak, 1.11 1.15 1.16 1.11 1.15 1.61 1.15.
Beşinci koşunun oturumunda `measure.mjs` koşmadı; farkı 1,13 ile alındı.)

**Kural ne diyor.** "O1 ya da O2 tutmazsa betik sahibine verilmez." O1 tutmadı. Betik depoda
duruyor ama kontrol noktası 2'nin ölçümü olarak kullanılması **sahibin kararı**: kanıt, iki
yolun aynı şeyi okuduğunu (ortancalar, kare süresi) ve eşiğin yanlış konduğunu gösteriyor,
ama bunu eşik tutmadıktan sonra söylüyorum.

**Yan bulgular.**

- Sunucu yeni başladıktan sonraki ilk açılış bu makinede yaklaşık 1,95 sn; ekranın eşiği 2 sn.
  Faz sonu denetimine not.
- `measure.mjs`'in (Playwright) Chrome'u her koşuda `accounts.google.com`'u arıyor (bu çalışma
  alanının vekili reddediyor). `owner.py`'nin kullandığı yardımcı aramıyor (`--no-proxy-server`
  ve ad çözme kuralı; pencerede de).
