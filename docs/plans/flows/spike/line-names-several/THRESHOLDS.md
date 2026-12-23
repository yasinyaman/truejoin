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
