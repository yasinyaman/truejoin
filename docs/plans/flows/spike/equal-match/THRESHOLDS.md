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
