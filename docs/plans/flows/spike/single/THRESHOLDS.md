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
