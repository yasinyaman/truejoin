# `shared: equal`, kaydın bir sonrakini kendisinin adlandırdığı bağda: eşikler

Yazıldığı an: 2026-12-23, ölçümden önce. Faz A1T'nin sonu kontrolünde, kodu yazmamış
inceleyici buldu; kendi sayılarımla yeniden üretildi (aşağıda "Bugün").

## Bugün (`main`, `e5bdc6e`)

Bağ bir `match` ve belgeden kayda doğru yürünüyorsa (ödeme, siparişi bir numarayla
adlandırıyor; aynı numarayı üç sipariş taşıyor) belge hiç bölünmüyor: her kayıt tutarın
tamamını alıyor. `shared: by_line` iken `link_fans` bunu `WARN` ile söylüyor. `shared: equal`
iken tanım "eşit bölünür" diyor, bölünmüyor ve uyarı `info`'ya düşüyor. Kendi örneğim: 900'lük
bir ödeme, numarası üç siparişte; 50'lik bir ödeme tek siparişte. Tabloda 950 var; dört lehçede
`opened` 1850, `sent` 900 çıkıyor: 950'nin 2750'si gösteriliyor. Kılavuz (`flows.md`) "Bir
belgenin vardığı kayıtlar sayılır" diyor.

İkinci, küçük bulgu: bileşik anahtarlı bir ara tabloda anahtarının bir yanı boş olan satırlar
hiçbir kaydı adlandırmaz; kılavuza göre "birlikte tek pay"dır, bugün ise her farklı yarım
anahtar ayrı pay sayılıyor.

## Adaylar

| Aday | Ne yapar |
|---|---|
| **G0** | Bugünkü |
| **G1** | `equal` iken böyle bir bağda belge, adlandırdığı farklı kayıtlar arasında eşit bölünür (sayılmayan kayda düşen pay kimsenin değildir); yarım boş anahtarlı satırlar tek paydır. `by_line` değişmez: bölünmez, `WARN` kalır |
| **G2** | Bölme yok; `equal` olsa da `WARN` kalır, kılavuz böyle bir bağın bölünmediğini söyler |

## Eşikler

- **K1.** `hand.yaml`'daki her sayı dört lehçede (her metni DuckDB okur) ve gerçek
  PostgreSQL 16'da elle bulunanla aynıdır.
- **K2.** Kuralları `equal` demeyen bir akışın hiçbir cümlesi değişmez (denemede: aynı
  örneklerin `by_line` cümleleri değişiklikten önceki ve sonraki derleyicide bayt bayt aynı).
- **K3.** `equal` iken her örnekte verilen paylar ile kimsenin olmayan, tablodaki tutarın
  toplamına eşittir: hiçbir tutar iki kez gösterilmez.
- **K4.** `link_fans`, `equal` iken yalnız bölmenin yapıldığı yerde `info` der; `by_line` iken
  `WARN` kalır.
- **K5.** Büyütülmüş örnekte (50.000 ödeme, 150.000 sipariş, numara başına 3 sipariş) `equal`
  tutar cümlesi DuckDB'de `by_line` cümlesinin en çok 3 katı sürer ve 10 saniyenin altındadır.

## Karar kuralı (ölçümden önce)

G1, K1–K5'i tutarsa yapılır. K1 ya da K3'ü tutmazsa G2 yapılır (uyarı geri gelir, kılavuz
düzeltilir). K5 tutmazsa süre raporda tutmadı diye yazılır ve sahibine sorulur.

## Sonuç (2026-12-23, `trial.py`, çıktı `evidence/equal-match-trial.txt`)

G1 pakete dokunmadan, derleyicinin iki yöntemi deneme dosyasında değiştirilerek koşuldu.
Altı örnek, dört lehçe ve gerçek PostgreSQL 16: 60 okuma.

| Eşik | G0 (bugün) | G1 |
|---|---|---|
| K1 elle bulunan sayılar | 20 okumada farklı (dört örnek, beş okuma) | **tuttu**: 30 okumanın 30'u |
| K2 `by_line` cümleleri aynı | – | **tuttu**: dört lehçede, sayı ve kontrol cümleleri bayt bayt |
| K3 paylar + kimsenin olmayan = tablo | tutmadı (950'nin 2750'si, 1200'ün 2400'ü) | **tuttu** |
| K4 `link_fans` | `equal` iken bölünmediği halde `info` | **tuttu**: `equal` `info`, `by_line` `WARN` |
| K5 süre | – | **tuttu**: `by_line` 0,68 sn, `equal` 0,74 sn (iki koşunun iyisi); 15.000.000'un tamamı dağıtıldı |

Karar kuralına göre **G1 yapılır**.

Denemenin kendi iki hatası, ikisi de kanıt olarak duruyor:

- İlk koşu (`evidence/equal-match-trial-first-run.txt`) `hand.yaml`'ı okurken durdu: YAML 1.1
  çıplak `no` anahtarını `False` okuyor. `hand.yaml` değişmedi; deneme anahtarı kastedildiği
  gibi okuyor.
- İkinci koşu (`evidence/equal-match-trial-second-run.txt`) altı örneği bitirdi, büyütülmüş
  örneğin tablo cümlesinde (`//`) durdu. Altı örneğin sonuçları ikinci ve üçüncü koşuda aynı.

Denenmeyen: SQL Server, Oracle ve MySQL'in kendileri (yalnız metinleri, DuckDB okuyarak);
`through.to` tekil olmayan bir kolonu adlandırdığında ne olduğu (inceleyicinin şüphesi,
yeniden üretilmedi).

## Yapımın eşikleri (yapımdan önce, 2026-12-23)

- **Y1.** `hand.yaml`'ın her sayısı, derleyicinin kendisiyle, dört lehçede: önce başarısız
  olan test budur (bugün dört örnekte başarısız).
- **Y2.** Kuralları `equal` demeyen akışların bütün cümleleri `main`'dekiyle bayt bayt aynı
  (iki dünyanın akışları, dört lehçe); `equal` diyen ama böyle bir bağı ve bileşik anahtarı
  olmayan akışların cümleleri de aynı.
- **Y3.** `link_fans`: `equal` iken `info`, `by_line` iken `WARN`; `walked`'ın belge yazısı
  yapılanı söyler.
- **Y4.** Gerçek PostgreSQL'de `hand.yaml`'ın sayıları (`-m integration`).
- **Y5.** Büyütülmüş örnekte `equal`, `by_line`'ın en çok 3 katı ve 10 saniyenin altında.
- **Y6.** Kılavuz (`flows.md`), CHANGELOG (onaylı akışların sayıları değişebilir: `equal`
  diyen ve böyle bir bağı olanlar) ve CLAUDE.md yapılanı söyler.
- **Y7.** Bütün takım, ruff, biçim, mypy, belge derlemesi yeşil.

## Yapım (2026-12-23, `50b8242`, kanıt `evidence/equal-match-build.txt`)

G1 derleyicinin içine yazıldı (`_divided_by`, `_evenly`). Y1–Y7 tuttu.

| Eşik | Ölçülen |
|---|---|
| Y1 | Yeni testler eski kodda 28 düştü, 20 geçti; yapımdan sonra 48'i geçti |
| Y2 | `equal` demeyen ya da böyle bir bağı olmayan 412 derlemenin 7.380 cümlesi `main`'dekiyle bayt bayt aynı; özetlerin hiçbiri değişmedi |
| Y3 | `equal` `info`, `by_line` `WARN` |
| Y4 | PostgreSQL 16.16'da beş durum ve iki yollu dört durum |
| Y5 | Tutar: DuckDB'de 0,58'e 0,64 sn, PostgreSQL'de 3,2'ye 3,5 sn (1,09 kat). `nobodys`: 1,30 ve 2,03 kat |
| Y6 | Kılavuz, CHANGELOG, CLAUDE.md yazıldı; belge derlemesi `--strict` geçti |
| Y7 | Takım (`c13f5a2`): 6.701 geçti, 11 atlandı; ruff, biçim, mypy, belge derlemesi yeşil |

Denemenin adayından üç fark; denemenin sayıları üçünde de aynı:

- **Belgenin hangi yollardan ayrıldığı değişmedi.** Aday, iki yollu bir belgede adlandırılan
  kaydın var olup olmadığına bakıyordu. Yapım, `by_line`'da ve satırlarda olduğu gibi, belgenin bir
  şey adlandırıp adlandırmadığına bakıyor: hiçbir siparişin taşımadığı numaranın yarısı kimsenindir.
- **İki kolonu aynı kolonu adlandıran bağ** (`{ref: ref, other: ref}`): aday ikisinden birini
  düşürüyordu; yapımda ikisi de aranıyor.
- **Anahtarıyla adlandırılan kayıt bölünmüyor**: tek kayıttır, cümlesi eskisi gibi kaldı.

`through.to` tekil olmayan bir kolonu adlandırınca (`not_unique.py`, beklenen koşudan önce yazıldı)
şüphe **gerçek** çıktı, `main`'de de var ve burada düzeltilmedi: 900'lük ödeme, tek satır, numarası
iki siparişte: her sipariş 900 alıyor (`equal` ve `by_line`), `link_fans` "en çok 1" deyip geçiyor.

`trial.py` yapımdan sonraki kodda çalışmaz (değiştirdiği iki yöntemin biçimi değişti); çıktısı
`0fc9b79`'a ait ve duruyor.
