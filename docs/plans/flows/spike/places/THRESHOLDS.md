# Yerler: aşamaları yere toplayan görünüm (B yolu) — eşikler

Yazıldı: 2026-12-23, ölçümden önce. Sahibi B yolunu onayladı (aynı gün); kural 11 gereği yapımdan önce denenir.

## Önerilen

Bir aşama bir **yer** adı taşıyabilir (`place`; ad, ifade değil). Yer görünümünde:

- Bir nesnenin girişleri (derleyicinin `entries` adımı: kurallar uygulandıktan sonra kalan girişler) yere çevrilir.
- Art arda aynı yere düşen girişlerin **ilki** kalır: yer bir kez girilir; içindeki adımlar arası geçiş yer değiştirmek değildir. Nesne yerden çıkıp geri dönerse yeniden girmiş olur.
- Sonrası aynıdır: bekleyen, giren, çıkan, geçiş, gün ve tutar aynı adımlarla (`visits` ve ötesi) okunur. Eklenen **bir adımdır**; var olan adımların SQL'i değişmez.
- Yeri olmayan aşama kendi başına bir yerdir.
- Gecikme (`late`) bir aşamanın sayısıdır ve öyle kalır; yer görünümünde o aşamanın yerinde gösterilir, yere göre yeniden hesaplanmaz.

Denemede paketin kodu değişmez: `FlowWriter._entries` koşu için sarılır (`trial.py`).

## Eşikler

Hepsi iki dünyada (tedarik `supply-chain`, müşteri `lead-to-payment`), `expected.yaml`'daki her an ve her pencerede; yerler aşağıda, koşudan önce yazıldı.

| | Eşik |
|---|---|
| Y1 | Yerin bekleyeni = aşamalarının bekleyenlerinin toplamı; sayılan nesne değişmez. Fark: 0 |
| Y2 | Yerin tutarı ve tutarda payı olan nesne sayısı = aşamalarınınkinin toplamı. Fark: 0 |
| Y3 | İki yer arasındaki geçiş = o iki yerin aşamaları arasındaki ayrıntılı geçişlerin toplamı; yer içi geçiş yer görünümünde yok. Fark: 0 |
| Y4 | Yerin gireni = aşamalarının girenleri − yere içeriden gelen geçişler; çıkanı = aşamalarının çıkanları − yer içi geçişler. Fark: 0 |
| Y5 | Yerler arası ortanca gün, ayrıntılı akışın `entries` satırlarından Python'da bağımsız okunan değerle aynı (1e-6) |
| Y6 | `hand.yaml`'daki elle sayılar (bir yerin ilk aşamasını atlayan nesne dahil) dört lehçede aynı; bulunursa gerçek PostgreSQL 16'da da |
| Y7 | Dört lehçede iki dünyanın yer sayıları birbirinin aynı |
| Y8 | Yer verilmeyince yazılan SQL bugünküyle bayt bayt aynı (iki dünya, dört lehçe, sayılar ve denetimler) |
| Y9 | Büyütülmüş durumda (`spike/sameday/measure.py`'nin 50.000 kayıt, 150.000 günlük satırı; PostgreSQL) yer görünümünün bütün sayıları, ayrıntılı görünümünkilerin en çok 1,5 katı sürer |

Eşik değil, raporlanır: A yolunun (yerin ilk aşamasını tutan kaba tanım) `hand.yaml`'da verdiği; tedarik dünyasında A ile B'nin farkı.

## Yerler (koşudan önce)

- tedarik: `vendor` = requested, approved; `warehouse` = received, stored; `factory` = produced; `customer` = delivered; `returned` = returned.
- müşteri: `lead` = new, open; `offer` = quoted; `order` = ordered; `cash` = invoiced, paid; `gone` = lost, cancelled.

## Denenmeyecek

Yalnız bugünü tutan akış (`snapshots`: yalnız bekleyen vardır, toplamdır); tanımın biçimi ve onayı (`place` alanının özeti, denetimler, konumlar); en küçük grup eşiği (sunucu yerin kendi sayısını yargılar, yeni bir şey yok); gerçek SQL Server, Oracle, MySQL.

## Sonuç (2026-12-23; `evidence/places-trial.txt`, ilk koşu `evidence/places-trial-first-run.txt`)

| | Sonuç |
|---|---|
| Y1 | **tuttu** (12 karşılaştırma) |
| Y2 | **tuttu** (18) |
| Y3 | **tuttu** (4) |
| Y4 | **tuttu** (8) |
| Y5 | **tuttu** (8): geçiş sayıları ve ortanca günler Python'da bağımsız okunanla aynı |
| Y6 | **tuttu**: dört lehçe ve gerçek PostgreSQL 16, elle sayılarla aynı |
| Y7 | **yazıldığı gibi tutmadı** (148 karşılaştırmanın 3'ü): Oracle lehçesinin `days` sayısı DuckDB'de tam güne iniyor (14,3 yerine 14). Aşamaların **kendi** `days` sayısı da aynı iki lehçe arasında aynı biçimde ayrışıyor: fark eklenen adımdan değil, DuckDB'nin Oracle'ın `DATE`'ini saatsiz okumasından. Öbür bütün sayılar dört lehçede aynı. Oracle'da yerlerin gün sayısı gerçek Oracle'da denenmedi |
| Y8 | **tuttu** (16): yer verilmeyince yazılan SQL bayt bayt aynı |
| Y9 | **tuttu**: 1,07 kat (bir önceki koşuda 1,28); 50.000 kayıtta bütün sayılar aşamalarla 8,0 sn, yerlerle 8,6 sn |

Eşik olmayanlar:

- **A yolu genel olarak yanlış.** `hand.yaml`'da yeri ilk aşamasından okuyan kaba tanım 2 numaralı siparişi Q'da görmüyor: bekleyen P 2, Q 1 (elle: P 1, Q 2). Tedarik dünyasında A ile B'nin 17 sayısının 17'si aynı, çünkü orada hiçbir sipariş bir yerin ilk aşamasını atlamıyor. Panonun önerisi A'nın sayılarıyla çizilmişti; o dünyada doğrular, kural olarak değil.
- Yerden çıkıp geri dönmek çalışıyor: müşteri dünyasında haziranda `gone > lead` (kayıptan yeniden açılan) bir geçiş.

İlk koşunun iki kusuru (denemenin, önerinin değil): eklenen adıma `placed` adı verilmişti, MySQL'in ortanca adımlarından biri de o adı taşıyor (yapımda adımın adı başka olmalı: `in_place`); ortanca gün, testlerin iki haneye yuvarlayan `ask()`'iyle okunup yuvarlanmamışla karşılaştırılmıştı.

**Bir yan bulgu, eşiklerin dışında:** büyütülmüş durumda bir ifade PostgreSQL'de bir saniyeden uzun sürüyor ve `/metrics` yedi ifade okuyor: bu makinede 8 saniye. A2.0'ın "ilk ölçüler ≤ 2 sn" eşiği 50 aşamalı bir akış içindi, 50.000 kayıt için değil; geçmiş denemesi (`spike/history/`) bunu ayrıca ölçüyor.

## Yapım (A2.1a) için

- Adım `entries`'ten sonra, `visits`'ten önce; adı `in_place` ve `place_turns`. Sıra aşamaların kendi sırası (`step`) ile kalır: yerler tanımda ardışık olmasa da aynı ana düşen girişler doğru sıralanır.
- `late` aşamanın sayısıdır: yer görünümünde ayrıntılı ifadeyle okunur.
- Elle sayılar `hand.yaml`; dört lehçede ve iki dünyada bu denemenin karşılaştırmaları test olur.
- Denenmeyenler yapımda denenir: `snapshots` akışı, tanımın biçimi (`place` özete girer), denetimler, konumlar, gerçek Oracle.
