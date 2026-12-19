# Günlük

Dal dal ne yapıldı, ne ölçüldü, ne açık kaldı. En yeni üstte. PR henüz açılmadı; dallar üst üste biner (her dal bir öncekinin üstünde).

| Dal | Görev | Durum |
|---|---|---|
| `feat/dashboards-plan-and-pg-keys` | Plan + F0.1 | Gönderildi, PR yok |
| `feat/f0.2-underscore-columns` | F0.2 | Gönderildi, PR yok |
| `feat/f0.3-included-tables` | F0.3 | Gönderildi, PR yok |

## 2026-12-19 — F0.3: tablo izin listesi (`feat/f0.3-included-tables`)

**Karar:** izin listesi veritabanı başına (`databases[].options.included_tables`), ad veya kabuk kalıbı (`sale_*`), büyük/küçük harfe duyarsız. Dışlama listesi eskisi gibi genel ve tam ad.

**Değişen:** yeni `domain/gateway/table_filter.py` (tek süzgeç); onu kullanan üç yol: `SchemaAnalyzer` (REST), `InProcessSource` (OLAP ve araçlar), `CatalogAnalysisService` (katalog). `DatabaseConfig.included_tables` ve yükleme anında doğrulama.

**Gerçek Odoo 19 ile (6 tablo dahil):**

| | Önce (534 tablo) | Sonra |
|---|---|---|
| Açılış | ~28 sn | ~4 sn |
| `/openapi.json` | 7,8 MB | 0,47 MB |
| Listede olmayan tablo, REST | – | 404 |
| Listede olmayan tablo, analitik sorgu | – | Reddedildi (tablo yok) |
| Hiçbir tabloyla eşleşmeyen kalıp | – | Açılışta log'da uyarı |

**Açık kalan:**
- `catalog analyze -t <tablo>` ile açıkça adı verilen tablo izin listesine bakmıyor; dışlama listesi için de öyleydi, davranışı değiştirmedim.
- Konsoldan veritabanı eklerken bu seçenek için alan yok; `options` içinde elle verilebiliyor.
- Keşif (Faz 2) izin listesiyle nasıl geçinecek: keşif bütün şemayı görmeli, servis yalnız seçileni. Tasarımda ele alınmalı.

## 2026-12-19 — F0.2: `_` ile başlayan kolon (`feat/f0.2-underscore-columns`)

**Değişen:** `application/gateway/schema_discovery.py` (`_field_names`, alias), `adapters/inbound/http/routes/crud.py` (`by_alias=True`, tablo atlama, `RouterFactory.skipped`).

**Önce düşen testler:** 5 hata `PydanticUserError`, 1 düşen (atlanması beklenen tablo). Sonra: hepsi geçti.

**Gerçek ERPNext 15 (MariaDB) ile:**

| | Önce | Sonra |
|---|---|---|
| Sunucu açılışı | Çöküyor | Açılıyor, 702 tablo, ~54 sn |
| `GET /tabCustomer?fields=name,_user_tags` | – | 200, kolon kendi adıyla |
| OLAP: boşluksuz tablo (`tabCustomer`) | – | Çalışıyor |
| REST: boşluklu tablo (`tabSales Order`) | – | **500** |
| OLAP: boşluklu tablo | – | Hata: `Invalid SQL identifier` |

**Açık kalan (F0.4'e not):**
- Boşluklu tablo adında REST 500 dönüyor. Güvenlik kuralı (`sanitize_identifier`) doğru çalışıyor ama cevap temiz bir 4xx olmalı; ya da bu tablolar baştan servis edilmemeli. F0.4 kararına bağlı.
- 702 tabloda açılış 54 sn. F0.3 (izin listesi) bunu kısaltmalı; ölçülecek.
- Alias yalnız `_` ile başlayan adlar için. Pydantic'in uyardığı diğer adlar (`schema`, `json`, `model_…`) hata değil uyarı veriyor; dokunulmadı.

## 2026-12-19 — Plan + F0.1 (`feat/dashboards-plan-and-pg-keys`)

**Değişen:** `adapters/outbound/db/postgres.py` (anahtarlar `pg_constraint`'ten), `tests/warp/integration/conftest.py` (`WARP_POSTGRES_HOST`).

**Önce düşen testler:** salt-okunur rolde PK yok; bileşik anahtarda çapraz çarpım. Sonra: geçti. Tüm paket 4.305 geçti.

**Gerçek Odoo 19 ile:** salt-okunur rolde `sale_order_line` için FK 0 → 12.

**Karar:** başka şemadaki tabloya giden anahtar eskisi gibi bildirilmiyor (testle sabitlendi).

## Ortam notları (Claude Code bulut)

- **Docker Hub erişimi kapalı** (`registry-1.docker.io` izinli değil; claude.ai → Ayarlar → Yetenekler'den açılır). Testcontainers tabanlı testler burada çalışmıyor: MySQL, SQL Server, Oracle entegrasyonu ve sorgu geçmişi testleri. GitHub CI'da koşarlar.
- Yerelde kurulu: PostgreSQL 16 (Odoo 19 demo: `odoo19`), MariaDB 10.11 (ERPNext 15 demo: `erpdb`), Superset 6.1.0 (ayrı sanal ortam, PostgreSQL meta veritabanı). Bunlar oturuma özeldir; kalıcı kurulum F1.4 (`docker/erp/`) ve F1.9 (`docker/superset/`) ile gelecek.
- PostgreSQL entegrasyon testleri: `WARP_POSTGRES_HOST=127.0.0.1 … pytest tests/warp/integration/test_postgres_adapter.py -m integration`.
