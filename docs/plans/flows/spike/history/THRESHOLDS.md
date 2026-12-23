# Geçmiş: panonun sekiz haftası — eşikler

Yazıldı: 2026-12-23, ölçümden önce.

## Soru

Onaylanan pano her yerde son sekiz haftanın bekleyenini (doluluk), üst sırada dört sayının sekiz haftalık çizgisini gösterir. Bugün bunun yolu `/metrics`'i hafta başına bir kez çağırmaktır: her çağrı bütün sayıları okur. Soru: sekiz hafta, bir kişinin bekleyeceği sürede okunur mu; okunmazsa en az neyle okunur?

## Denenen üç yol

- **T (tam):** sekiz hafta için bütün sayılar (bugünkü rota sekiz kez).
- **Ö (öz):** sekiz an için yalnız panonun geçmişte gösterdiği: bekleyen, sayılan, tutar (an sayıları); bir hafta seçilince o haftanın bütün sayıları ayrıca, bir kez.
- **Ö+:** Ö'ye ek olarak sekiz pencere için giren (teslim çizgisi) ve gecikme payı.
- **K (kova), ölçümden önce eklendi (aynı gün).** Yer denemesinin süreleri (`evidence/places-trial.txt`) bir ifadenin 50.000 kayıtta bir saniye kadar sürdüğünü gösterdi: T 56, Ö 24 ifade eder ve H2'yi tutmayacağı ölçmeden bellidir. K, sekiz anı **bir ifadede** okur: derleyicinin adımları (`visits`'e kadar) aynen kalır, son SELECT sekiz anın listesiyle birleştirilir. Üç ifade: bekleyen, sayılan, giren (sekiz pencere). Tutar ve gecikme K'da yok (belgenin tarihi ana göre değişir; ayrı iş). Paketin kodu değişmez; ifadeler denemede yazılır.

Ölçüm derleyicinin kendi ifadeleriyle, gerçek PostgreSQL 16'da, `spike/sameday/measure.py`'nin büyütülmüş durumunda (50.000 kayıt, 150.000 günlük satırı) ve onun dört katında (200.000 kayıt); ifadeler birbiri ardına, bir atılan turdan sonra üç turun ortancası. Rotanın, bağlantı havuzunun ve aynı anda okuma sınırının (`READS_AT_ONCE`) payı ölçülmez.

## Eşikler

| | Eşik |
|---|---|
| H1 | İlk görüntü (son 30 günün bütün sayıları, bir çağrı): 50.000 kayıtta ≤ 2 sn (A2.0'ın eşiği) |
| H2 | Sekiz haftanın geçmişi, seçilen yolla: 50.000 kayıtta ≤ 3 sn, 200.000 kayıtta ≤ 10 sn |
| H3 | Seçilen yol, T'nin en çok yarısı kadar sürer; değilse T kalır (yeni rota gerekmez) |
| H4 | Seçilen yolun sayıları T'nin aynı an ve pencerelerdeki sayılarıyla aynı. Fark: 0 |
| H5 | K'nın yazdığı ifadeler dört lehçede yazılır ve DuckDB'de aynı sayıları verir (iki dünya, `expected.yaml`'ın anları ve pencereleri) |

Tutmayan eşik tutmadı diye yazılır. Hiçbir yol H2'yi tutmuyorsa pano geçmişi ilk görüntüden sonra, hafta hafta doldurur ve bu ANALIZ'e yazılır.

## Denenmeyecek

Tutarın ve gecikmenin tek ifadede sekiz kovası; kaynağa yük (başka sorgular koşarken); SQL Server, Oracle, MySQL.
