# Zaman: pencere ve kovalar (A2.4) — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Plan: son 30 gün dışında bir pencere seçimi ve hafta dışındaki kovalar (gün, ay).

## Bugün

Ekran son 30 günü ve onun sonunda biten sekiz haftayı gösteriyor; pencere tarayıcının **o anki saatinde** bitiyor. `/metrics` her pencereyi okur. `/history` anları `to`, `every` (1–92 gün) ve `count` (1–53) ile alır; ifadesi her anın başını ve sonunu bağlanan değer olarak alır (`from_k`, `to_k`), yani anların arasının kaç gün olduğu ifadeye yazılmaz.

## Önerilen

1. **Pencerenin sonu bir gündür.** Ekran pencereyi iki tarihle seçtirir (varsayılan: bugünle biten 30 gün); rotaya o günün bitimi (ertesi günün 00:00'ı) gider. Bugün olduğu gibi saat dilimi söylenmez: veritabanının kendi saatidir.
2. **Kova pencerenin sonunda biter ve bir birim uzunluğundadır**: gün, hafta (7 gün) ya da ay. Her zaman sekiz kova (kutulardaki sütunlar sekizliktir).
3. **Ay, takvim ayıdır**: k ay öncesi, sonun kendisinden k ay geri sayılır (aynı gün; o ayda o gün yoksa ayın son günü). Son, bir ayın ilk günüyse kovalar tam takvim aylarıdır.
4. Rotada: `/history?unit=days|months` (varsayılan `days`); `every` birim sayısıdır (gün 1–92, ay 1–3), `count` 1–53. **İfade değişmez**: yalnız bağlanan pencereler başka hesaplanır.

Denemede paketin kodu değişmez: ayın hesabı betiktedir ve pencereler, ifadenin bugünkü hâline bağlanır (`trial.py`).

## Eşikler

| | Eşik |
|---|---|
| T1 | **Ayın hesabı, elle** (ölçümden önce yazıldı): 2026-03-31'den geri: 02-28, 01-31, 2025-12-31. 2024-03-31'den: 2024-02-29. 2026-07-01'den: 06-01, 05-01. 2026-03-30'dan: 02-28, 01-30. 2026-01-15'ten: 2025-12-15. Saat korunur (21:00 ise 21:00). Pencereler boşluksuz ve çakışmasız art arda gelir |
| T2 | **Takvim ayı, elle tutulan sayılarla.** Müşteri dünyasında (saatini iş günüyle tutuyor) son 2026-07-01 iken iki aylık geçmiş: haziranın ve mayısın girişleri ile 1 Haziran ve 1 Temmuz'da duranlar, `expected.yaml`'da elle tutulanlarla aynıdır |
| T3 | **Her an, tek tek okunanla aynı.** İki dünyada, aşama ve yer görünümünde; sekiz gün, sekiz ay (son ayın ortasında), sekiz ay (son 31'inde: kısalan aylar) ve 53 gün için: geçmişin her satırı, o pencerenin kendi ifadeleriyle okunan bekleyen, sayılan ve girenle aynıdır (`support.history_as_apart`) |
| T4 | **Kova birimi süreyi değiştirmez.** Gerçek PostgreSQL'de büyütülmüş durumda (50.000 kayıt) sekiz gün ve sekiz ay, sekiz haftanın en çok 1,25 katı sürer (üçer ölçümün ortancası; makine boşken). 53 gün ayrıca ölçülür ve sekiz haftanın en çok 3 katı sürer |
| T5 | **Veritabanının saati iş günü değilse ay kayar (beklenen, gösterilecek).** Tedarik dünyası saatini UTC tutuyor ve ayları 21:00'de başlıyor: 06-30 21:00'den bir ay geri 05-30 21:00'dir, dünyanın ay başı olan 05-31 21:00 değil. Eşik: bu fark denemede görünür (rotanın ayı veritabanı saatinin ayıdır) ve dünyanın kendi ay başları açıkça verildiğinde sayılar elle tutulanlarla aynıdır. Bu bir sınırlamadır, düzeltme bu işte yok |

## Yapılacak olan (ölçümden önce yazıldı)

- T1–T4 tutarsa: yukarıdaki dört madde yapılır.
- T3 tutmazsa: ifade pencerelerin eşit aralıklı olmasına dayanıyor demektir; ay yapılmaz, gün ve hafta yapılır, bulgu sahibe gider.
- T4 tutmazsa: birim yapılır ama süre sahibe söylenir.
- T5 her durumda belgeye ve kılavuza yazılır.

## Denenmeyecek

Tutarın ve gecikmenin geçmişi (rotada yok); sekizden başka kova sayısı; pazartesiyle başlayan takvim haftası; veritabanı için saat dilimi ayarı (T5'in düzeltmesi); MySQL, Oracle, SQL Server (ifade değişmiyor; yapımda entegrasyon testi CI'da koşar); yaz saati geçişi olan bir veritabanı saati.

## Sonuç (2026-12-24; `evidence/time-trial.txt`)

İki dünya DuckDB'de, testlerin sorduğu gibi; süre gerçek PostgreSQL 16'da, 50.000 kayıt, makine boşken. Paketin kodu değişmedi.

| | Sonuç |
|---|---|
| T1 | **tuttu**: elle yazılan dokuz durumun dokuzu; saat korunuyor; dört ayrı sondan 53 ay geri, boşluksuz ve çakışmasız |
| T2 | **tuttu**: 2026-07-01'den iki ay geri haziran ve mayıs; girişler, duranlar ve sayılan elle tutulanlarla aynı |
| T3 | **tuttu**: 16 geçmiş (iki dünya, iki görünüm, dört pencere dizisi), 1.858 satır, her biri penceresinin tek tek okunanıyla aynı; 31'inden geri sayılan aylar 28, 30 ve 31 gün uzunluğunda |
| T4 | **tutmadı**: sekiz gün 1,98 sn ve sekiz ay 1,74 sn, sekiz haftanın (2,19 sn) 0,90 ve 0,79 katı (sınır 1,25: bu kısım tuttu); **53 gün 7,30 sn, 3,33 katı** (sınır 3). Bir kez ölçüldü |
| T5 | **tuttu** (beklenen sınırlama görüldü): tedarik dünyasının ayları 04-30 21:00 ve 05-31 21:00'de başlıyor; 06-30 21:00'den bir ay geri 05-30 21:00. Rotanın ayı veritabanı saatinin ayı; dünyanın kendi ay başları verilince girişler elle tutulanlarla aynı. Bu dünyada aradaki bir günde hiçbir giriş olmadığı için sayılar farklı çıkmadı |

**T4 hakkında.** Aşan, yeni birimler değil an sayısıdır: 53 an bugün de istenebiliyor (`count` 1–53) ve süre an sayısıyla büyüyor. Ekran sekiz an ister. Ölçümden önce yazılan kurala göre birim yapılır ve süre sahibe söylenir; 53 anın süresi faz sonu denetimine nottur.

Öyleyse, ölçümden önce yazıldığı gibi: pencerenin sonu bir gündür; kova pencerenin sonunda biter ve bir gün, bir hafta ya da bir takvim ayı uzunluğundadır; sekiz kova; rotada `unit=days|months`. T5 belgeye ve kılavuza yazılır.

## Denenmeyenler

- Yukarıda yazılanlar (tutarın ve gecikmenin geçmişi, sekizden başka kova sayısı, takvim haftası, veritabanı saat dilimi ayarı, öbür üç motor, yaz saati geçişi).
- Ayların süresi yalnız 50.000 kayıtta ölçüldü; 200.000'de ölçülmedi.
- Ekranın kendisi (tarih seçimi, birim değişince süre, klavye): yapımda, önceden yazılan eşiklerle (`bench/flows/thresholds.yaml`, `time`).
