# Duman testi: tarayıcıyı ne sürecek (A2.6)

Yazıldı: 2026-12-24, `f2afba9` üstünde, **ölçümden önce**.

## Öneri

A2.6 konsolu gerçek içerik politikasıyla (CSP) açan, bir akışı çizdiren, ihlal sayısını ve kare
süresini okuyan bir test ister; `-m integration` altında, tarayıcı yoksa atlanır.

Bugünkü ölçüm betikleri (`spike/screen/*.mjs`) Node ve Playwright ister; ikisi de projenin
bağımlılığı değil ve CI'da kurulu değil, yani orada test hep atlanırdı. Öneri: tarayıcıyı
Python'dan, kilit dosyasında zaten duran `websockets` ile, Chrome'un kendi uzaktan denetim
protokolü (CDP) üstünden sürmek. Gereken tek şey makinede bir Chrome ya da Chromium olur;
GitHub'ın `ubuntu-latest` koşucusunda Chrome kuruludur (burada **denenmedi**, PR'ın CI koşusu
gösterecek).

## Deneme

`trial.py`: örnek sunucuya (`spike/screen/serve.py`, kimlik doğrulama açık) karşı Chrome'u
başlatır, okuyucu anahtarıyla `#flows/supply-chain`'i açar, aşağıdakileri okur ve yazar.
Ham çıktı `evidence/smoke-trial.txt`.

## Eşikler

| | Ölçü | Eşik |
|---|---|---|
| D1 | Kurulan yeni paket; Node ya da Playwright'a bağımlılık | 0; yalnız `uv sync --frozen --all-extras`'ın verdiği ve bir Chrome |
| D2 | Ekran çizildi: kutu sayısı ile rotanın (`GET …/flows/supply-chain`) yer sayısı; "akışta" kutusundaki sayı ile `/metrics`'in `counted`'ı | ikisi de eşit |
| D3 | Ürünün ekranında CSP ihlali | 0 |
| D4 | Aynı okuyucu, sayfaya bilerek konan bir ihlali (bir öğeye `style` özniteliği) görüyor | ≥ 1 (görmeyen sayaç, 0'ı da kanıtlamaz) |
| D5 | Kare süresi okunuyor: iki saniyede gelen kare sayısı; p95 | ≥ 30 kare; p95 bir sayı olarak yazılır. Bu makinede `measure.mjs`'in eşiğiyle (≤ 33 ms) karşılaştırılır, **testte eşik olarak tutulmaz**: eşik sahibin makinesi ve 1.000 nokta içindir |
| D6 | Tarayıcının açılıp her şeyin okunup kapanması (sunucunun kalkışı hariç) | ≤ 20 sn |
| D7 | Chrome yokken (yolu olmayan bir yere gösterilince) | çökme yok; "tarayıcı yok" diye tek cümle ve ayrı çıkış kodu |
| D8 | Koşudan sonra kalan Chrome süreci ve geçici profil klasörü | 0 |

Tutmayan eşik tutmadı diye yazılır. D1, D3 ya da D4 tutmazsa bu yol yapılmaz; Node ve
Playwright'lı yol (CI'da atlanan) sahibine götürülür.

## Denenmeyecek olan

- CI koşucusunda Chrome'un bulunması ve `--no-sandbox` olmadan açılması: PR'ın koşusu gösterir.
- Firefox, Safari.
