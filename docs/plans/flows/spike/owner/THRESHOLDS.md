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
