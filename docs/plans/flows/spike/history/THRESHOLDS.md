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

## Sonuç (2026-12-23; `evidence/history-trial.txt`, PostgreSQL 16, iki çekirdek, başka iş koşmazken)

| Yol | İfade | 50.000 kayıt | 200.000 kayıt |
|---|---|---|---|
| İlk görüntü (30 gün, bütün sayılar) | 7 | 7,43 sn | 20,91 sn |
| T | 56 | 52,32 sn | 182,04 sn (tek tur) |
| Ö | 24 | 24,61 sn | 86,83 sn (tek tur) |
| Ö+ | 32 | 32,98 sn | 107,72 sn (tek tur) |
| K | 3 | 4,64 sn | 12,55 sn |

| | Sonuç |
|---|---|
| H1 | **tutmadı**: 7,43 sn (eşik 2 sn) |
| H2 | **hiçbir yol tutmadı**; en yakını K: 4,64 sn ve 12,55 sn (eşik 3 ve 10 sn) |
| H3 | tuttu: K, T'nin 0,089'u |
| H4 | tuttu (48 karşılaştırma): K'nın sayıları T'ninkilerle aynı |
| H5 | tuttu (64 karşılaştırma): iki dünya, dört lehçe |

Eşiklerden sapma: 200.000 kayıtta T, Ö ve Ö+ tek tur ölçüldü, atılan tur olmadan (üç tur bir saatten uzun sürerdi); ilk görüntü ve K yazıldığı gibi ölçüldü. İlk koşu aynı anda koşan testlerle çakıştığı için atıldı ve baştan koşuldu; atılan koşunun 50.000'lik sayıları yakındı (7,25 / 60,23 / 25,88 / 28,54 sn).

Denemenin iki kusuru (koşudan önce düzeltildi): DuckDB'de Oracle'ın tek satırlı tablosu (`DUAL`) yok, deneme onu kendi kurdu; derleyicinin adımları yeniden yazdırılınca Oracle lehçesinde değer yer tutucuları bozuldu, adımlar artık harfi harfine alınıyor.

## Ne anlama geliyor

- **Süreyi kova sayısı değil, ifade sayısı belirliyor.** Her ifade girişleri baştan hesaplar: 50.000 kayıtta ifade başına bir saniye kadar. K sekiz haftayı üç ifadeye indirir ve T'nin on birde biri sürer; yine de eşiğin üstünde.
- **H1 panonun değil, bugünkü rotanın bulgusudur:** `/metrics` yedi ifade okur ve bu büyüklükte, ifadeler art arda koşunca, 7 saniye sürer. Servisin aynı anda okuması (`READS_AT_ONCE`) ölçülmedi; iki çekirdekli bu makinede kaynak da aynı makinedeydi.
- Yazıldığı gibi: hiçbir yol H2'yi tutmadığı için pano geçmişi ilk görüntüden sonra doldurur. Geçmişin yolu K'dır (rota: bekleyen, sayılan, giren; sekiz an, üç ifade).
- **Sıradaki deneme (eşikleri ayrıca, ölçümden önce):** bütün sayıları, adımları paylaşan **tek ifadede** okumak. PostgreSQL birden çok kez okunan adımı bir kez hesaplar; öbür motorlar farklı davranır. Tutarsa hem ilk görüntü hem geçmiş bir ifadenin süresine iner.

## Yapım (2026-12-24; `feat/a2.1a-history`)

`GET …/flows/{ad}/history?to=&every=&count=&by=`: sekiz an, bekleyen, sayılan ve giren tek ifadede (`tj_moments`; anlar bağlı değer, metne yalnız sayıları yazılır). Her motor bu ifadeyle okur; başka yolu yoktur. Servis üzerinden ölçüm (`measure_build.py`, `evidence/history-build.txt`; üç koşu): 50.000 kayıtta 1,79–2,03 sn (eşik 3 sn), 200.000 kayıtta 8,24–8,71 sn (eşik 10 sn): **H2 tuttu**, 200.000'de pay dar (en yavaş tek tur 9,13 sn). 104 sayının hepsi sekiz anda `Flows.read`'inkiyle aynı; sekiz ayrı okuma 8,7–10,8 sn ve 36–37 sn sürüyor.

Kendi girdimle (`verify_build.py`, `evidence/history-build-verified.txt`, 13 kontrolün 13'ü): rotanın sekiz haftası, tasarım denemesinde `main`'den hafta hafta alınan dökümle aynı (aşamaya göre bekleyen, giren, sayılan; yere göre bekleyen); yere göre her an, o pencerenin `/metrics?by=place` yanıtıyla aynı; sınır dışı istekler 422, bugünün durumunu tutan akış 409.

Yapımın seçimleri: `to` verilmezse sunucunun saatiyle şimdi; yanıtta `database` ve `least` de var; `tj_moments` adlı tablo reddedilir; Oracle'da anlar `DUAL`'dan okunur. Geçmiş bugünkü satırlardan hesaplanır: sonradan düzeltilen kayıt geçmiş anları değiştirir (kılavuz söylüyor).

Koşulmadı: MySQL ve Oracle entegrasyon testleri (yazıldı; CI koşar), SQL Server, PostgreSQL dışında süre.
