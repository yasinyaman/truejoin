# Bir satır, iki kaydın paylaştığı bir kolonla kayıt adlandırıyorsa: eşikler

Yazıldığı an: 2026-12-23, ölçümden önce. Faz A1T'nin sonu kontrolünde inceleyicinin şüphesiydi;
`shared: equal` onarımını yapan geliştirici, beklenen sayıları koşudan önce yazarak yeniden
üretti (`spike/equal-match/not_unique.py`). `main`'de de böyle; bu fazdan eski.

## Bugün

Ara tablonun satırları siparişi anahtarıyla (`id`) değil numarasıyla (`no`) adlandırıyor ve iki
sipariş aynı numarayı taşıyor. 900'lük ödemenin 7 numarayı adlandıran tek satırı var: iki
siparişin her biri 900 alıyor (900'ün 1800'ü), `by_line` ve `equal` için aynı; `link_fans`
"en çok 1" diyor ve geçiyor, `nobodys` geçiyor: hiçbir kontrol bir şey söylemiyor.

## Adaylar

| Aday | Ne yapar |
|---|---|
| **U0** | Bugünkü |
| **U1** | Sayılara dokunmaz. Bir bağın satırları bir nesnenin kayıtlarını anahtarı olmayan kolonlarla adlandırıyorsa, bir satırın adlandırdığı değeri en çok kaç kaydın taşıdığı sorulur; 1'den çoksa kontrol **durdurur** (adıyla kabul edilebilir) ve bağı, nesneyi, sayıyı söyler |
| **U2** | Sayıları değiştirir: bir satırın payı, adlandırdığı kayıtlar arasında bölünür (`equal` ve `by_line`) |

U2, kuralları `by_line` olan akışların cümlelerini değiştirir (anahtar olmayan kolonla
adlandıran her akışta) ve kılavuzun söylemediği yeni bir bölme kuralı getirir; U1 tanımın zaten
istediğini ("bir kaydı, onu ayıran şeyle adlandırın") denetler.

## Eşikler (U1 için)

- **V1.** İki örnekte (tek satır 7; iki satır 7 ve 8) sorgu 2 verir, dört lehçede, `by_line` ve
  `equal` için.
- **V2.** Aynı tablolar numaralar ayrıyken (7, 8, 9) 1 verir.
- **V3.** Hiçbir satırın adlandırmadığı bir numarayı iki sipariş taşıyorsa 1 verir (zararsız);
  boş numaralar sayılmaz.
- **V4.** İki dünyanın bütün akışlarında, anahtar olmayan kolonla adlandıran her bağ ucu için
  sorgu en çok 1 verir: hiçbir akış yeni bir durdurma almaz. Kaç bağ ucunun sorulduğu yazılır.
- **V5.** Büyütülmüş örnekte (150.000 sipariş, 150.000 satır) sorgu DuckDB'de 2 saniyenin altındadır.

## Karar kuralı (ölçümden önce)

V1–V5 tutarsa U1 yapılır. V4 tutmazsa (örnek dünyalardan biri durursa) hiçbiri yapılmaz,
sahibine sorulur. U2 bu denemede koşulmaz; yapılmadığı ve nedeni yazılır.

## Sonuç (2026-12-23, `trial.py`, çıktı `evidence/line-names-several-trial.txt`)

| Eşik | Sonuç |
|---|---|
| V1 | **tuttu**: iki örnekte dört lehçede 2 |
| V2 | **tuttu**: 1 |
| V3 | **tuttu**: satırların adlandırmadığı ortak numara ve boş numaralar sayılmadı (1) |
| V4 | **tuttu, ama boş kümeyle**: iki dünyanın hiçbir akışı bir kaydı anahtarı dışında bir kolonla adlandırmıyor (0 bağ ucu soruldu). Hiçbiri yeni durdurma almaz; sorgunun gerçek bir şemada 1 verdiği bu denemede görülmedi |
| V5 | **tuttu**: 150.000 sipariş ve 150.000 satırda 0,12 sn (üç koşunun iyisi) |

Karar kuralına göre **U1 yapılır**. U2 koşulmadı: `by_line` akışlarının cümlelerini
değiştirirdi ve kılavuzda olmayan bir bölme kuralı getirirdi.

İlk koşu (`evidence/line-names-several-trial-first-run.txt`) V5'te denemenin kendi hatasıyla
durdu: büyütülmüş örneğin ara tablosuna yardımcının beklediği ad (`lines`) verilmemişti.
V1–V4'ün sonuçları iki koşuda aynı.

Denenmeyen: `match` ile adlandırmada aynı durum (`by_line` iken zaten `WARN`, `equal` iken
bölünüyor); bağın `from` ucunun anahtar dışı bir kolonla adlandırılması (sorgu iki ucu da
soruyor, örnekler yalnız `to` ucunu denedi).

## Yapımın eşikleri (yapımdan önce, 2026-12-23)

- **Y1.** Önce başarısız olan test: iki örnekte (tek satır 7; iki satır 7 ve 8) kontrol, dört
  lehçede, `by_line` ve `equal` için **durdurur** ve bağı, nesneyi, "2"yi söyler; bugün geçiyor.
- **Y2.** `from` ucu için de aynı örnek durdurur; numaralar ayrıyken, ortak numarayı hiçbir
  satır adlandırmıyorken ve numaralar boşken geçer.
- **Y3.** Durdurma adıyla kabul edilebilir (`--accept`), kabul kaydedilir; kabul edilmeden
  onaylanmaz.
- **Y4.** İki dünyanın akışlarında hiçbir kontrolün dediği değişmez; hiçbir sayı cümlesi ve
  özet değişmez (yalnız kontrol cümleleri eklenir).
- **Y5.** Büyütülmüş örnekte kontrolün cümlesi DuckDB'de 2 saniyenin altındadır.
- **Y6.** Kılavuzdaki uyarı ("no check says so") yapılanı söyleyecek biçimde değişir; kontrol
  listesi, CHANGELOG ve CLAUDE.md günceldir; belge derlemesi yeşil.
- **Y7.** Bütün takım, ruff, biçim, mypy yeşil.

## Yapım (2026-12-23, `48c1df8`, kanıt `evidence/line-names-several-build.txt`)

Kontrolün adı `lines_name_one`. Y1–Y7 yazıldıkları gibi tuttu; **Y2 yanlış yazılmıştı ve yapımdan
sonra düzeltildi** (aşağıda). Tablo ilk yapımındır.

| Eşik | Ölçülen |
|---|---|
| Y1 | Testler önce 68 düştü; yapımdan sonra iki örnek dört lehçede, `by_line` ve `equal` için durduruyor |
| Y2 | `from` ucu da durduruyor; ayrı, adlandırılmayan ortak ve boş numaralar geçiyor; iki uç gerçek PostgreSQL 16.16'da da |
| Y3 | `certify` adıyla kabul edilmeden 1 ile çıkıyor; `--accept lines_name_one` onaya yazılıyor |
| Y4 | Önceki 7.608 cümlenin hiçbiri ve hiçbir özet değişmedi; iki dünyanın 320 kontrol sonucu aynı |
| Y5 | DuckDB'de 0,09 sn, PostgreSQL'de 0,54 sn (numaralar ayrıyken) |
| Y6 | Kılavuz, CHANGELOG, CLAUDE.md ve ANALIZ güncel; belge derlemesi `--strict` geçti |
| Y7 | Takım (`f95b1b9`): 6.773 geçti, 11 atlandı; ruff, biçim, mypy, belge derlemesi yeşil |

- **Neden `link_fans`'ın içinde değil:** durdurma adıyla kabul edilir. İkisi başka şey sorar (bir
  belge kaç kayda gidiyor; bir satır kaç kaydı adlandırıyor); biri kabul edilince öteki de
  kabul edilmiş olmamalı.
- **Hiçbir yolun yürümediği bağ sorulmuyor:** hiçbir sayıda yok (`link_fans` da öyle).
- Sayılmayan kayıt da sayılıyordu, denemenin sorgusundaki gibi (aşağıda düzeltildi).

### Düzeltme (2026-12-23, el durumları `3c75b1a`, kod `e1167a2`)

**Y2 yazıldığı haliyle, hiçbir şeyin fazla gösterilmediği bir uçta durdurma istiyordu.** Deneme
`from` ucunu denememişti ve eşik ölçülmeden yazıldı. Yapımdan sonra ölçüldü: satırlar ödemeyi, iki
ödemenin (100 ve 200) paylaştığı 5 numarasıyla adlandırıyor, yol ödemeden siparişe yürüyor.

| Durum | Verilen (`by_line` ve `equal`, dört lehçe) |
|---|---|
| Tek satır (5 → sipariş 1) | 300'ün 300'ü |
| İki satır (5 → sipariş 1 ve 2) | 150 + 150, 300'ün 300'ü |

Her ödeme kendi tutarıyla gidiyor; ilk yapım bunu durduruyordu. İkinci düzeltme: satırın payı
yalnız **sayılan** kayıtlara veriliyor. İptal edilip aynı numarayla yeniden açılan siparişte 900'ün
900'ü sayılan siparişe gidiyor; ilk yapım onu da durduruyordu.

- **Y2 (şimdi).** Yolun bir `through` ile **vardığı** uç sorulur, `from` ya da `to`; satırları o
  uçtaki **sayılan** kayıtlardan ikisini adlandırıyorsa durdurur. Yolun ayrıldığı uç, kolonları ne
  olursa olsun sorulmaz. İki yol bağı iki yönde yürüyorsa iki uç da sorulur. Numaralar ayrıyken,
  ortak numarayı hiçbir satır adlandırmıyorken, numaralar boşken ve paylaşanlardan yalnız biri
  sayılıyorken geçer.

El durumları (`hand.yaml`) düzeltmeden ve koşudan önce yazıldı: sekiz durum, iki ayar, dört lehçe
ve gerçek PostgreSQL 16.16. Verilen tutarlar eski kodda da elle bulunanla aynıydı; değişen yalnız
kontrolün dediği. Y1–Y7 yeniden ölçüldü ve tuttu: önceki 7.608 cümle ve özetler yine aynı; süre
DuckDB'de 0,02 sn, PostgreSQL'de 0,09 sn (makine bu kez boştu, ilk ölçümle karşılaştırılmaz); takım
(`b745a6e`) 6.837 geçti, 11 atlandı.
