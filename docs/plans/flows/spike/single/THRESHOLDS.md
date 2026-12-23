# Tek ifade: bütün sayılar, adımları paylaşarak — eşikler

Yazıldı: 2026-12-23, ölçümden önce. Geçmiş denemesinin (`spike/history/`) bulgusundan doğdu: süreyi ifade sayısı belirliyor, çünkü her ifade girişleri baştan hesaplıyor.

## Önerilen

Bir okumanın bütün sayıları **tek ifadede** okunur: derleyicinin bugün her sayı için ayrı ayrı yazdığı adımlar (`WITH`) adlarıyla birleştirilir (aynı adlı adım aynı metindir), son SELECT'ler `UNION ALL` ile alt alta konur; her satır hangi sayıya ait olduğunu söyler. Kaynak, birden çok kez okunan adımı bir kez hesaplarsa (PostgreSQL böyle yapar) bütün okuma bir ifadenin süresine iner. Sayıların kendisi, adımların metni ve kuralları değişmez.

Denemede paketin kodu değişmez; tek ifade, derleyicinin yazdıklarından denemede kurulur (`trial.py`). Yalnız PostgreSQL lehçesi.

## Eşikler

| | Eşik |
|---|---|
| S1 | İlk görüntü (son 30 günün bütün sayıları) tek ifadede: 50.000 kayıtta ≤ 2 sn (A2.0'ın ve H1'in eşiği). 200.000 kayıt raporlanır |
| S2 | Tek ifadenin her sayısı, bugünkü ayrı ifadelerinkiyle aynı: büyütülmüş durumda (50.000 ve 200.000) ve iki dünyada (`expected.yaml`'ın son anı ve son penceresi; müşteri dünyası PostgreSQL lehçesine çevrilerek, DuckDB'de). Fark: 0 |
| S3 | Sekiz haftanın geçmişi (bekleyen, sayılan, giren) tek ifadede: 50.000 kayıtta ≤ 3 sn, 200.000 kayıtta ≤ 10 sn (H2'nin eşikleri) |
| S4 | Tek ifade, aynı sayıları okuyan ayrı ifadelerin en çok yarısı kadar sürer; değilse derleyiciyi değiştirmeye değmez |

Ölçüm: gerçek PostgreSQL 16, `spike/sameday/measure.py`'nin büyütülmüş durumu; bir atılan turdan sonra üç turun ortancası; başka iş koşmazken.

Eşik değil, raporlanır: PostgreSQL'in planında paylaşılan adımların bir kez hesaplandığı (`EXPLAIN`'de `CTE Scan`).

## Denenmeyecek

SQL Server (adımı her okuyuşta yeniden hesaplar: kazanç olmayabilir), Oracle, MySQL; servisin ve rotanın payı; gecikme (`late`) ve tarihli belgeli ölçüler büyütülmüş durumda (o akışta yok; iki dünyada S2 ile denenir).

## Sonuç (2026-12-23; `evidence/single-trial.txt`)

| | 50.000 kayıt | 200.000 kayıt |
|---|---|---|
| İlk görüntü, yedi ayrı ifade | 7,20 sn | 23,68 sn |
| İlk görüntü, **tek ifade** | **1,52 sn** | 5,06 sn |
| Sekiz hafta, K'nın üç ifadesi | 4,35 sn | 13,43 sn |
| Sekiz hafta, **üçü tek ifadede** | **1,86 sn** | 9,31 sn |

| | Sonuç |
|---|---|
| S1 | **tuttu**: 1,52 sn (eşik 2 sn) |
| S2 | **tuttu**: büyütülmüş durumda iki boyutta ve iki dünyada (tedarik 8 sayı 37 satır, müşteri 11 sayı 54 satır) aynı |
| S3 | **tuttu**: 1,86 sn ve 9,31 sn (eşik 3 ve 10 sn) |
| S4 | **tuttu** (50.000'de 0,21 ve 0,43 kat). 200.000'de geçmiş 0,69 kat: yarının üstünde, eşik 50.000 için yazılmıştı; raporlanır |

PostgreSQL'in planı: `visits` bir kez hesaplanıyor, altı kez okunuyor.

Denemenin üç kusuru (koşudan önce düzeltildi; öneriyi değil, denemenin kurduğu ifadeyi ilgilendirir): yeniden yazdırılan ifadede adlı değerler `%(ad)s` biçimine dönüyordu; geçmişin tek ifadesine tanımın değerleri verilmemişti; alt alta konan SELECT'lerin kolonları adsızdı ve DuckDB'nin satırında üst üste biniyordu.

## Yapım için

- Derleyici bugün her sayıya bir ifade yazıyor ve adımları adlarıyla zaten paylaşıyor; tek ifade o adımların birleşimi ve son SELECT'lerin alt alta konmasıdır. İkinci bir ölçünün aynı adlı adımı (`documents`, `totals`) kendi adını almalı.
- `:from` ve `:to` ayrıştırıcıya anahtar sözcüktür: tek ifade metin birleştirerek değil, derleyicinin ağaçlarından yazılmalı.
- "Bir sayıya bir toplam ifade" (`CLAUDE.md`, Flows) kuralı "bir okumaya bir ifade" olur: bu, kuralın metnini değiştirir ve sahibin onayını ister.
- Denenmeyenler yapımda denenir: MySQL ve Oracle (CI'da), SQL Server (adımı her okuyuşta yeniden hesaplar: kazanç olmayabilir; ölçülüp yazılır), `READS_AT_ONCE` ile ilişkisi, bir sayı okunamayınca bütün okumanın düşmesi (bugün sayı sayı düşüyor).
