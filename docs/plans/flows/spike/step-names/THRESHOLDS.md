# Adımların adları: hiçbir tablonun taşımayacağı adlar — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Sahibi öneriyi onayladı (aynı gün); kural 11 gereği yapımdan önce denenir.

## Sorun

PR #45'ten beri, derleyicinin bir adımının adını taşıyan tabloyu okuyan akış reddediliyor (adım, tablonun önüne geçip yanlış sayı verdiriyordu). Reddedilen adların arasında olağan tablo adları var: `documents`, `visits`, `entries`, `moves`, `dates`, `totals`, `limits`. Çıkış yolu yok: akış görünümden okuyamıyor.

## Önerilen

Adımların adı `tj_` ile başlar (`tj_visits`, `tj_entries`, …). Başka hiçbir şey değişmez: adımların sırası, içeriği, kurallar, sayılar. Ret kuralı kalır, yeni adlar için (bir tablonun `tj_visits` adını taşıması beklenmez). Her ifadenin metni değişir; tanımların özeti değişmez (özet tanımındır, ifadenin değil).

Denemede paketin kodu değişmez: derleyicinin yazdığı ifadelerde adım adları, adımın yazıldığı ve okunduğu yerlerde (`WITH`, `), `, `FROM`, `JOIN`) metin olarak değiştirilir (`trial.py`); #45'in reddi deneme için kapatılır.

## Eşikler

| | Eşik |
|---|---|
| A1 | İki dünyanın üç akışında (tedarik `supply-chain`, `work-orders`; müşteri `lead-to-payment`), aşama ve yer görünümünde, dört lehçede, her sayının ve her denetimin satırları bugünkülerle aynı (`expected.yaml`'ın son anı ve son penceresi). Fark: 0 |
| A2 | Adı bugünkü 24 adım adından biri olan tablo (izlenen nesnenin tablosu; iki aşama, nesne başına 1'lik ölçü, iki nesne): tutar a 1, b 1; bekleyen a 1, b 1; sayılan 2. Dört lehçede ve gerçek PostgreSQL 16'da, 24 adın 24'ünde |
| A3 | Değiştirilen ifadelerde eski adı taşıyan adım kalmaz; her adım `tj_` ile başlar |
| A4 | Yeni adlar motorların kurallarına uyar: harfle başlar, en çok 30 karakter (Oracle 12.1'e kadar), ayrılmış sözcük değil |

## Denenmeyecek

Gerçek MySQL, SQL Server, Oracle (yapımda CI'ın entegrasyon testleri PostgreSQL, MySQL ve Oracle'ı koşar); süre (yalnız adlar değişiyor).

## Sonuç (2026-12-24; `evidence/step-names-trial.txt`)

| | Sonuç |
|---|---|
| A1 | **tuttu**: 288 ifade (üç akış, aşama ve yer görünümü, sayılar ve denetimler, dört lehçe), satırlar bugünkülerle aynı |
| A2 | **tuttu**: DuckDB'de 96'nın 96'sı (24 ad, dört lehçe), gerçek PostgreSQL 16'da 24'ün 24'ü doğru. Bugünkü adlarla aynı 24 tablonun 8'i PostgreSQL'de yanlış ya da veritabanınca reddediliyor |
| A3 | **tuttu**: yazılan 1.936 adımın hepsi `tj_` ile başlıyor |
| A4 | **tuttu**: 24 ad, en uzunu `tj_stage_entries` (16 karakter) |

İlk koşunun kusuru: iki denetim (`small_groups`, `clock_shift`) sayı da alır; deneme vermediği için karşılaştırılmamıştı (268 ifade). Sayı verilince 288.

## Yapım için

- Adlar adımın yazıldığı yerde değişir; ret kuralı (`STEPS`, `_refuse_steps`, `_query`'deki denetim) yeni adlarla kalır.
- Bayt bayt tutan testlerin özetleri (`before_places.json` ve benzerleri) yeni metinle yeniden alınır; eski metinle fark yalnız adlar olmalı (test bunu söylemeli).
- `CHANGELOG`: #45'in reddettiği tablolar artık okunur; yeni reddedilenler `tj_…`. Kılavuzdaki paragraf buna göre.
- Tanımların özeti değişmemeli (test).
