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
