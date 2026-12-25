# Veriden akış ekranı: geliştirme analizi (v1)

Tedarik zinciri ve müşteri akışı gibi süreçleri, Truejoin'in çıkardığı ontoloji ve ilişkilerden çizen, durumu canlı gösteren ve Apache Superset grafiklerine inen ekran. Bu belge gerekçeyi, ölçümleri ve gereklilikleri taşır; iş listesi `TODO.md`'de, karar taslağı `0018-flows-from-a-certified-definition.md`'de.

Depo durumu (2026-12-22): `main` @ `d84e1a0`. Konsoldan dashboard işi (PR #13) `main`'de **değil**: PR #13, `feat/f5.7-unseen-result` dalına, o dal PR #12 ile `main`'e girdikten dört dakika sonra birleşti. O sekiz commit `feat/f5.7-unseen-result` @ `86d39dc`'de duruyor. Aşağıda okunanlar o daldandır; `main`'de olmayanlar ayrıca işaretli.

## 1. Amaç ve ölçüt

Bir kişi konsolda bir akışı açar: aşamalar düğüm, aşamalar arası geçişler kenar. Her aşamada şu an kaç şey beklediğini, kenarlarda ne kadarının ne hızla geçtiğini görür; değerler yenilendikçe ekran değişir. Bir aşamaya tıklayınca o aşamanın dashboard'u Superset'ten açılır.

Başarı iki sayıyla birlikte raporlanır (ADR 16'daki gibi): **akışın sayıları hakemle tutuyor mu** ve **kişiye kaç karar soruldu**. Üçüncü ölçü ekrana aittir: gecikme ve kare süresi (§3, eşikler `TODO.md` A2.0 ve A4.0'da, ölçümden önce yazılır).

### Kapsam dışı (şimdilik)

- **Veritabanına yazan aksiyonlar.** Referans görseldeki "workflow" okları (pompa frekansını artır) Truejoin'in sözüne aykırı: tek, salt-okunur ifade. Ayrı bir ADR ister.
- Tahmin ve optimizasyon modelleri (görseldeki MODELS katmanı).
- Coğrafi harita görünümü.
- Simülasyon: yalnız ekranda "bu aşamanın hızı şu olsaydı" hesabı olarak, en sonda (A7).

## 2. Depoda bulunanlar

| Bulgu | Nerede | Plana etkisi |
|---|---|---|
| Konsol build'siz düz JS; Carbon web components vendor edilmiş | `adapters/inbound/http/console/`, `vendor/README.md` | React tabanlı kütüphane giremez; her kütüphane `vendor/` altına tek dosya olarak, sürümü ve lisansıyla girer |
| CSP: `default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'` | `console/__init__.py` | Satır içi stil ekleyen kütüphane ihlal üretir; başka kökenden iframe açılmaz (§3'te ölçüldü) |
| Konsol başlıkla kimlik doğruluyor (`X-API-Key` ya da `Authorization: Bearer`), `sessionStorage`'da | `console.js` `api()`, `withAuth()` | `EventSource` başlık gönderemez; akış `fetch` ile okunur (§3) |
| Ontoloji ekranı var: elle SVG, dairesel yerleşim, 80 tablo sınırı, kenar sınıfları `declared / ok / bad / unchecked` | `console/ontology.js` `diagram()` | Çizim dili ve erişilebilirlik kalıbı (`tabindex`, `role`) buradan alınır |
| Ontoloji veritabanı başına: `GET …/{db}/ontology`; `JoinGraph` kenarının iki ucu da aynı kaynakta | `routes/catalog.py`, `domain/catalog/join_graph.py` | **Veritabanları arası bağ diye bir kavram yok.** Çok kaynaklı akış için yeni bir bağ türü gerekir (G4) |
| Keşif durum kolonunu, sayılan değerleri, iş tarihini, belge–satır bağını buluyor; kanıtlayamadığını soruyor | `application/dashboards/{discovery,reconciliation,linking,asking}.py`, ADR 17 | Akışın yapı taşları hazır; soru modeli (`domain/dashboards/questions.py`) yeniden kullanılır |
| Tek kalıp `transactions`; bir seferde tek olgu tablosu | `patterns/transactions.yaml`, TODO "Aynı anda kaç işlem tablosu: 1" | Belgeler arası zincir (sipariş → sevkiyat → fatura) keşfedilmiyor (G2) |
| Geliştirme dünyalarında tek belge, tek durum kolonu, tek tarih var | `tests/dashboards/fixtures/{odoo,erpnext}/schema.sql`, `scripts/dashboard-demo/satis.sql` | Akış bu dünyalarda **sınanamaz**; zincirli yeni dünyalar gerekir (G12) |
| Tezgâhın harcanmış dünyalarından `northwind`'de siparişin üç tarihi var (sipariş, istenen, sevk); `dolibarr`'da sipariş ve fatura ayrı tablolar ama aralarında bağ kolonu yok | `bench/discovery/heldout/*/schema.sql` | `milestones` için küçük bir örnek var; `chain` için yok. Bu klasörü keşif kodu ve testleri okuyamaz (bir test denetliyor) |
| Dashboard rotaları `admin` ister ve satır kuralı ya da maskesi olan çağıranı reddeder | `routes/dashboards.py` `unrestricted()` (`main`'de yok) | Akış rotaları için aynı soru açık (G6) |
| Superset tarafı yalnız yayın: `assets/import`, okuma, `chart/data`. Embed, misafir jetonu yok | `adapters/outbound/superset/client.py`, `ports/dashboard_host.py` | Derinleşme yeni kod; port genişler |
| Superset veritabanını kendi hesabıyla okur; satır kuralları, maskeler, denetim kaydı kapsamaz | ADR 16 | Derinleşme bir sınır geçişidir; ekranda söylenir, jetona satır koşulu konur (G8) |
| WebSocket ve olay akışı yok; yalnız dışa aktarmada `StreamingResponse` | `routes/export.py` | Canlı değer yeni bir uç |
| Tek süreç, tek replika; `API_WORKERS=1` zorunlu (OLAP açıkken) | `cli/main.py`, `helm/truejoin`, ADR 10 | Süreç içi yayın yeter; aracı (Redis, Kafka) gerekmez. Bağımlılıklarda da yok |
| `Scheduler` portu ve `ThreadingScheduler`; `mv_*` görünümleri `every N seconds` ile yenilenir | `ports/scheduler.py`, `domain/olap/views.py` | Zamanlanmış hesap için yer var |
| nginx örneğinde `proxy_buffering on`, `proxy_read_timeout 60s` | `docker/nginx/nginx.conf` | Akış ucu için ayrı `location` gerekir (G10) |
| Kural: dashboard kodu DuckDB'ye tablo yüklemez; toplam kaynakta hesaplanır | `docs/plans/dashboards/ANALIZ.md` 5.8, TODO kural 9 | Akış ölçüleri de kaynakta toplanır; DuckDB yalnız kaynaklar arası birleştirmede |
| Planlayıcı filtre varken önce tam tabloyu yüklüyor (500.000 satıra kadar) | dashboards `TODO.md` "Çekirdek notları" | Çok kaynaklı akıştan önce düzelmeli (A6.0) |

## 3. Ölçülenler

Konsolun CSP'si harfi harfine kopyalanmış bir sayfada, kütüphaneler `npm pack` ile indirilip aynı kökenden sunularak denendi. Betikler `spike/` altında; sonuçlar `spike/results.jsonl`.

**Koşul:** Chrome for Testing 159 (headless), 2 çekirdekli bulut konteyneri, GPU yok, 1200×800. Depoya hiçbir şey eklenmedi. Yerleşim karşılaştırması dışında her deneme iki kez koştu; aşağıdaki sayı kaydedilen koşudan, aralık iki koşunun farkıdır. Bu sayılar seçenekleri ayırmak içindir, eşik değildir: kare süreleri sahibin makinesinde yeniden ölçülmeli.

| Deneme | Sonuç |
|---|---|
| Cytoscape 3.35.1 (ESM), 300 düğüm / 540 kenar | Çiziyor (150 ms), ama sayfaya satır içi `<style>` ekliyor: **`style-src-elem` ihlali** |
| ELK 0.12.2 (`elk.bundled.js`), katmanlı yerleşim | 300 / 540: 630 ms; 1.000 / 1.800: 2,8 sn (2,5–2,8). İhlal yok |
| dagre 3.1.5 (ESM) | 300 / 540: 422 ms; 1.000 / 1.800: 4,5 sn (3,7–4,5). İhlal yok |
| ECharts 6.1.0, sankey, canvas | İhlal yok. HTML ipucu açılınca **5 `style-src-attr` ihlali**; `renderMode: richText` ile ihlal yok |
| d3 7.9.2, yalnız yol üretimi | İhlal yok |
| SVG'de hareket eden jeton: 200 / 1.000 / 5.000 | 60 / 60 / 43 fps (37–43); p95 kare 16,8 / 16,7 / 33 ms |
| Canvas 2D'de jeton: 200 / 1.000 / 5.000 / 20.000 | 60 / 60 / 42 (42–49) / 18 fps |
| Düz bir katmanlı yerleşim (en uzun yol + ağırlık merkezi, ~80 satır Python) ile ELK, aynı altı rastgele katmanlı çizgede (22–118 düğüm) | Kenar kesişmesi: 6 / 74 / 252 / 165 / 496 / 32'ye karşı ELK 6 / 68 / 239 / 162 / 477 / 26 (ELK'dan %0–23 fazla). Süre: ≤ 4 ms'ye karşı 32–207 ms |
| ELK ile yeniden yerleşim: 48 düğüme 1 düğüm eklendi | Ortak kayma çıkarıldıktan sonra eski 48 düğümün **43'ü yer değiştirdi**; ELK'ya eski konumlar ve `INTERACTIVE` seçenekleri verilince 35'i |
| `fetch` ile olay akışı, `X-API-Key` başlığıyla | 5 olayın 5'i okundu, ihlal yok. `EventSource`: 401, başlık gönderemiyor |
| Başka kökenden iframe | Engellendi: `frame-src` ihlali (`default-src 'none'`) |

**Bunlardan çıkan:**

1. ELK ve dagre CSP'ye uyuyor, ama 1.000 düğümde ikisi de saniyeler sürüyor: yerleşim her veri gelişinde yeniden hesaplanamaz.
2. Yeniden yerleşim düğümleri yerinden oynatıyor. "Şema veriye göre şekillensin" isteği yerleşimi baştan hesaplayarak karşılanamaz: konumlar saklanır, yeni düğüm var olanların arasına yerleştirilir (G11). `INTERACTIVE` seçeneklerini yalnız bir kez, bir biçimde denedim; daha iyi ayarı olabilir.
3. **Yerleşim sunucuda hesaplanabilir.** Düz bir katmanlı yerleşim ELK'nın kesişme sayısına %0–23 yaklaşıyor, milisaniyeler sürüyor, Python'da sınanıyor ve vendor dosyası gerektirmiyor. Sınırı: denediğim çizgelerde kenarlar yalnız komşu katmanlar arasındaydı; geri dönen kenar (iade, yeniden açılma) ve katman atlayan kenar denenmedi. Öneri: yerleşim `domain/flows/layout.py`'de. ELK kullanılmaz (sahibin kararı, 2026-12-22; G18); gerçek akışlarda yetmezse yedek dagre'dir (MIT), A2.1 bunu ölçer.
4. 1.000 jetona kadar SVG de Canvas da 60 fps veriyor; 5.000'de ikisi de düşüyor ve bu ortamda aralarında fark yok. Canvas'a geçmek için elimde kanıt yok: ilk sürüm SVG (ontoloji ekranıyla aynı dil), jeton sayısı sınırlı.
5. Cytoscape ve ECharts'ın HTML ipucu CSP'yi gevşetmeden giremez.
6. Canlı değer için `fetch` ile okunan olay akışı çalışıyor; `EventSource` konsolun kimlik doğrulamasıyla çalışmıyor.

## 3b. Superset Truejoin üzerinden okuyabiliyor mu (deneme, 2026-12-22)

**Soru.** Bugün Superset veritabanını kendi hesabıyla okuyor; satır kuralları, maskeler ve denetim kaydı o okumaları kapsamıyor (ADR 16). Superset veritabanına değil Truejoin'e bağlanırsa ve her okuma grafiği açan kişinin adıyla giderse bu sınır kalkar mı?

**Ne koştu.** Betikler `spike/superset/`, çıktılar `evidence/`. Ürün kodu `main` @ `d84e1a0`; Apache Superset 6.1.0 kendi sanal ortamında (Python 3.11); PostgreSQL 16; veri `docker/smoke/init.sql` (kiracı `a`: 3 satır, 350,00; kiracı `b`: 1 satır, 999,00). Üç örnek anahtar: `ayse` (kiracı `a`'nın satırları), `burak` (kiracı `b`'nin), `admin`.

Önerilen yol (diyagram öneriyi gösterir; çalıştığının kanıtı aşağıdaki tablodur):

```mermaid
sequenceDiagram
    participant K as Kişi (ayse)
    participant S as Superset
    participant T as Truejoin
    participant D as Veritabanı
    K->>S: grafiği aç
    S->>S: bağlantıya soranın kimliği (DB_CONNECTION_MUTATOR)
    S->>T: POST /olap/query, ayse olarak
    T->>T: satır kuralları ve maskeler
    T->>D: yalnız gereken dilim
    D-->>T: satırlar
    T->>T: denetim olayı (actor: ayse)
    T-->>S: ayse'nin görebildiği
    S-->>K: grafik
```

**Görülen.**

| Deneme | Sonuç | Kanıt |
|---|---|---|
| Aynı dataset, aynı soru (duruma göre tutar), üç kullanıcı. Superset üçüne de aynı SQL'i üretti | `ayse` 350,00 · `burak` 999,00 · `admin` 1.349,00 | `evidence/same-question-three-users.json` |
| Aynı kayıtlı grafik, iki kullanıcının oturumunda | 350,00 ve 999,00 | aşağıdaki görüntüler |
| Kişisel kolon (`tc_kimlik`) | Maskeli geldi (`***0146`); satırlar yine kurala göre | `evidence/mask-and-unknown-user.json` |
| Truejoin'in tanımadığı bir Superset kullanıcısı | Reddedildi: `Truejoin 401: API key required` | aynı dosya |
| Truejoin'in denetim kaydı | Her okuma soranın adıyla: 33 olayın 11'i `ayse`, 9'u `burak`; ikisinin bütün okumalarında `row_filtered: true` | `evidence/truejoin-audit.jsonl` (son 14 olay) |

| `ayse` olarak | `burak` olarak |
|---|---|
| ![Toplam tutar, ayse olarak: 350,00](evidence/superset-total-as-ayse.png) | ![Toplam tutar, burak olarak: 999,00](evidence/superset-total-as-burak.png) |
| ![Duruma göre tutar, ayse olarak](evidence/superset-by-state-as-ayse.png) | ![Duruma göre tutar, burak olarak](evidence/superset-by-state-as-burak.png) |

Görüntüler `spike/superset/shots.py` ile, çalışan Superset'ten, her kullanıcı için ayrı oturum açılarak alındı (headless Chrome, 2026-12-22).

**Önbellek: denemenin bulduğu açık.** Superset'in sonuç önbelleği açıldığında, varsayılan ayarlarla ikinci kullanıcı birincinin satırlarını aldı. Sıra: `ayse`, `burak`, yine `ayse`; aynı soru. Kanıt: `evidence/cache.jsonl`.

| Ayar | `ayse` | sonra `burak` |
|---|---|---|
| Önbellek açık, başka ayar yok | 350 | **350, önbellekten: yanlış** |
| `CACHE_IMPERSONATION` bayrağı açık, bağlantıda `impersonate_user` kapalı | 350 | **350, önbellekten: yanlış** |
| `CACHE_IMPERSONATION` açık **ve** bağlantıda `impersonate_user` açık | 350 | 999, kaynaktan; `ayse` yeniden sorunca 350 önbellekten |

İki ayar birlikte şarttır (G25).

**Neden tek süreç olamıyor.** İki ortamda kurulu sürümler: Superset'te SQLAlchemy 1.4.54, sqlglot 28.10.0, pyarrow 16.1.0; Truejoin'de sqlglot 30.29.0, pyarrow 25.0.1. Superset 6.1.0 `sqlglot<29` ve `pyarrow<19` ister, Truejoin `sqlglot>=30` ve `pyarrow>=25`. "Proje içine almak" aynı kurulumda ikinci bir süreç demektir.

**Bu denemenin göstermedikleri.**

- Kişinin kimliği bir anahtar tablosuyla taklit edildi (`superset_config.py`). Üründe bunun yerini neyin alacağı denenmedi (G24).
- Superset'teki dört kullanıcı da Superset yöneticisiydi; Superset'in kendi rolleriyle birlikte davranış denenmedi.
- Yalnız SQL'den yapılmış dataset denendi. Denenmedi: tablo listesinden dataset, SQL Lab, zaman dilimi ve tarih filtreleri, gömülü panel, zamanlanmış rapor ve uyarılar (kimin adıyla koşarlar), eşzamansız sorgular.
- Veri dört satır; süre ve yük ölçülmedi.
- Truejoin'in doğrulayıcısı Superset'in ürettiği SQL'i bu iki soru biçiminde kabul etti; her biçimde edeceği gösterilmedi.
- Sürücü deneme kodudur: parametre almaz, tipleri değerlerden çıkarır (`/olap/query` cevabı kolon tiplerini taşımıyor).

## 4. Dışarıdan doğrulananlar

- **Superset belgesi dashboard gömmeyi anlatıyor**; `@superset-ui/embedded-sdk` ile yapılır. Önkoşullar: `EMBEDDED_SUPERSET` özellik bayrağı açık; gömen alan adı ve izinli kökenler bir yönetici tarafından tanımlı. ([Superset belgesi](https://superset.apache.org/user-docs/using-superset/embedding))
- **Misafir jetonu:** gömen uygulamanın sunucusu `POST /security/guest_token` ile ister, tarayıcıya verir; jeton hangi dashboard'a erişim verdiğini ve satır koşullarını (`rls: [{clause}]`) taşır. SDK sayfaya bir iframe ekler. ([SDK README](https://apache.googlesource.com/superset/+show/HEAD/superset-embedded-sdk/README.md))
- **Sürüm:** depo Superset 6.1.0 ile sınandı; Apache'nin yayın kataloğunda tarihi 2026-05-13. Dış araştırma raporuna göre 7.0.0 üçüncü sürüm adayında ([etiket](https://github.com/apache/superset/releases/tag/7.0.0rc3)) ve tek grafiğin misafir jetonuyla gömülmesi henüz açık bir PR ([apache/superset#43769](https://github.com/apache/superset/pull/43769)). Bu ikisini kendim doğrulamadım; plan 6.1.0'a ve dashboard gömmeye dayanır.
- **Değişiklik günlüğü tutan ürünler** (`history` türü için, aynı rapordan): Odoo izlenen alanların eski ve yeni değerini `mail_tracking_value`'da, ERPNext "Track Changes" açık belgelerin farkını `tabVersion`'da tutuyor. İkisi de her kurulumda açık değil ve Odoo'da silinen kaydın günlüğü de siliniyor: varlığı varsayılmaz, veriden bakılır ve sorulur.
- **OCEL 2.0** (nesne merkezli olay günlüğü, RWTH Aachen, 2023): olay–nesne ve nesne–nesne ilişkilerini ve nesne özniteliklerinin zamanla değişimini taşır; ilişkisel, XML ve JSON biçimleri var. ([belirtim](https://arxiv.org/abs/2403.01975)) Akış tanımının kavramları bununla örtüşecek biçimde seçildi (§5.1); OCEL dışa aktarımı kapsamda değil.
- **Bu planın eklediği çalışma zamanı bağımlılığı yok.** Dayandıkları: Truejoin'in kendisi (Apache-2.0), DuckDB (MIT), Carbon web components (Apache-2.0) ve IBM Plex (OFL), ikisi de zaten `vendor/` altında; dışarıda Apache Superset (Apache-2.0). Yerleşim kendi kodumuz.
- Kütüphane sürüm ve lisansları npm kaydından (2026-12-22): ELK `elkjs` 0.12.2 **EPL-2.0 OR GPL-3.0-or-later**; dagre `@dagrejs/dagre` 3.1.5 MIT; Cytoscape 3.35.1 MIT; ECharts 6.1.0 Apache-2.0; d3 7.9.2 ISC; `@xyflow/react` 13.1.0 MIT (React ister).

## 5. Tasarım

### 5.1 Kavramlar

| Kavram | Anlamı | OCEL karşılığı |
|---|---|---|
| **Nesne** | Akıştan geçen şey: sipariş, sevkiyat, fatura, fırsat | object |
| **Aşama** | Bir nesnenin bulunabileceği yer; düğüm | (olaydan türeyen durum) |
| **Olay** | Bir nesnenin bir aşamaya girdiği an | event |
| **Geçiş** | İki aşama arasında gözlenen hareket; kenar | directly-follows |
| **Bağ** | Bir nesnenin başka bir nesneyle ilişkisi (siparişin sevkiyatı) | object-to-object |
| **Akış tanımı** | Bunları bir veritabanının tablolarına bağlayan, onaylanan dosya | – |

Akış tanımı profilin kardeşidir: keşif önerir, kişi onaylar, onay tanımın özetine bağlıdır, parmak iziyle saklanır ve yeniden tanınır. Geçişler tanımda **yazılmaz**, veriden hesaplanır; tanım yalnız aşamaların nereden okunacağını söyler.

### 5.2 Bir aşamaya giriş anı dört yerden gelebilir

Sıra kanıtın gücüne göredir; her aşama hangisinden geldiğini söyler.

| Tür | Veride ne var | Ne hesaplanabilir | Ne sorulur |
|---|---|---|---|
| `milestones` | Tek tabloda birden çok tarih kolonu (sipariş, sevk, fatura tarihi) | Stok, geçiş, aşamada geçen süre | Hangi tarih hangi aşama (sıra veriden: bir tarihin ötekinden önce geldiği satır payı) |
| `chain` | Birbirine bağlı belgeler, her birinin kendi tarihi | Stok, geçiş, süre; bölünme ve birleşme | Belgeler arası bağ (ADR 17 listesi), her belgede hangi satırlar sayılır |
| `history` | Değişiklik günlüğü tablosu (nesne, eski, yeni, an) | Hepsi, geri dönüşler dahil | Hangi tablo günlük, hangi kolon nesneyi gösterir |
| `snapshots` | Yalnız bugünkü durumu tutan kolon | Stok; geçiş yalnız iki okuma arasındaki **net** fark; süre yok | Hangi değerler hangi aşama |

Son satır bir gerekliliktir, tercih değil: geçmişi tutmayan bir tablodan geçmiş çıkmaz (G1). O durumda Truejoin her yenilemede aşama sayılarını kendisi kaydeder; grafik ilk kayıttan itibaren dolar.

### 5.3 Akış tanımı (taslak, A1.0'dan sonra düzeltildi)

A1.0'ın iki dünyası ilk taslakla yazılırken beş şey açıkta kaldı (`GUNLUK.md`, A1.0). Aşağıdaki biçim onları kapatır. Denemesi: iki dünyanın üç akışı bu biçimde yazıldı (`spike/format/*.yaml`) ve ürün kodu olmayan bir denetimden geçti (`spike/format/check.py`): adı geçen her tablo ve kolon şemada var, her nesnenin yolu bağ bağ izlenen nesneye varıyor, her aşamanın türü alanlarıyla tutarlı. Çıktı `evidence/format-check.txt`; yollar elle yazılmış hakem sorgularının join'leriyle aynı.

```yaml
format: truejoin-flow/0
name: supply-chain
dialect: postgres
follows: order                       # sayılan şey; nerede durursa dursun bir kez
objects:
  order:
    table: purchase_order
    key: id
    counts: [{expr: "state <> 'cancel'", evidence: human}]
  production:
    table: mrp_production
    key: id
    counts: [{expr: "state = 'done'", evidence: human}]
    via: [[material_of_production, move_of_receipt, receipt_of_order]]
  delivery:
    table: stock_picking
    key: id
    counts: [{expr: "picking_type_code = 'outgoing'", evidence: human}]
    via:                             # siparişine iki yoldan varır
      - [delivery_of_production, material_of_production, move_of_receipt, receipt_of_order]
      - [delivery_of_order]
links:
  receipt_of_order: {from: receipt, to: order, match: {purchase_id: id}, evidence: schema}
  invoice_of_order:                  # satır tablosundan geçen bağ (müşteri dünyasından)
    from: invoice
    to: order
    through: {table: tabSales Invoice Item, from: {parent: name}, to: {sales_order: name}}
logs:                                # değişiklik günlüğü (müşteri dünyasından)
  order_log:
    table: tabVersion
    of: order
    match: {docname: name}
    at: creation
    old: old_value
    new: new_value
stages:                              # nesnenin geçtiği sırayla
  - {id: requested, object: order,      kind: milestones, at: date_order,    evidence: human}
  - {id: produced,  object: production, kind: chain,      at: date_finished, evidence: human}
  - {id: cancelled, object: order,      kind: history,    log: order_log, becomes: Cancelled}
  # yalnız bugünkü durumu tutan nesne ayrı bir akıştır (work-orders):
  # - {id: waiting, object: workorder, kind: snapshots, where: "state = 'ready'"}
measures:
  amount: {object: order, expr: amount_total, unit: currency}
late:
  - {stage: received, after: {object: order, column: date_planned}, evidence: human}
layout:
  positions: {requested: [0, 0], produced: [240, 0]}
drill:
  produced: {profile: postgres-stock-move-1a2b3c4d5e6f}
certification: {by: ayse, at: 2026-12-22, definition: …, questions_asked: 4}
```

Bu örnek iki dünyadan parçaları yan yana gösterir ve bu hâliyle geçerli bir tanım değildir (nesneleri eksik). Geçerli üç tanım `spike/format/` altındadır.

| Açık kalan | Karar | Neden |
|---|---|---|
| Hangi nesne izlenir ve sayılır | `follows`: bir akış tek bir nesneyi izler. Başka bir nesneyi saymak ayrı bir tanımdır (tedarikte iş emirleri) | "Aşama stokları toplamı = sayılan nesne" ancak böyle tutuyor |
| Aşama sırasının anlamı | Liste sırası tanımın parçasıdır: tarih ve belge aşamaları nesneyi yalnız ileri götürür, geri yalnız günlük götürür | A1.0'ın geriye tarihli kayıt tuzağı bu kuralla doğru sayılıyor |
| Bir nesne izlenen nesneye nasıl varır | Nesne yolunu kendisi söyler (`via`), bağ bağ; birden çok yol olabilir | En kısa yol tahmini yanlış çıkıyor: üretimden siparişe en kısa yol sevkiyat üzerinden (2 bağ), doğrusu hammadde hareketi ve mal kabul üzerinden (3 bağ). Sevkiyatın iki yolu da geçerli |
| Günlüğün kolonları | `logs`: tablo, hangi nesne, an, eski ve yeni değer. Aşama `log` ve `becomes` ile bağlanır | İlk taslakta günlük bir nesne gibi yazılmıştı; eski değer hiç geçmiyordu |
| Satır tablosundan geçen bağ | Bağda `through`: ara tablo ve iki ucu | Satır tablosunu nesne yapmak aşamasız nesne doğuruyordu |
| `late.after` kimin kolonu | Nesnesiyle yazılır: `{object, column}` | Tedarikte siparişin, müşteride faturanın |

Kurallar (A1.1 bunları denetler, A1.2 bunlara göre sayar):

- İzlenen nesnenin kendi tarihi `milestones`, başka bir nesnenin tarihi `chain`, günlükten gelen `history`, yalnız bugünkü durum `snapshots`'tır; `snapshots` yalnız izlenen nesnede olur.
- Aşamaya giriş, orada sayılan **ilk** belgenin anıdır (kısmi sevkiyatta ilk sevkiyat).
- Yoldaki her nesnenin `counts` koşulu geçerlidir: sayılmayan bir belge nesneyi taşımaz.
- İşe yaramayan nesne reddedilir: izlenmeyen, aşaması olmayan, başka bir nesnenin yolunun uğramadığı ve bir ölçünün ya da `late.after`'ın okumadığı nesne.
- `snapshots` aşamaları başka türlerle aynı akışta olmaz: anı olmayan bir aşama ile anı olan bir aşama yan yana durursa nesne aynı anda iki aşamada görünür.
- `late`, `snapshots` aşamasına yazılamaz: karşılaştırılacak bir giriş anı yoktur.
- İfadeler profildekiyle aynı izinli listeden geçer (`adapters/outbound/sqlglot_dataset.py`); yeni bir ifade dili yok.
- Tablo ve kolon adları örnektir. Keşif kodunda ürün kelimesi geçmez.
- `layout` ve `drill` anlatımdır: değişince onay düşmez. `follows`, `objects`, `links`, `logs`, `stages` (sırasıyla), `measures`, `late` tanımdır: değişince taslak olur.

A1.0'ın veride olmayan durumları burada da denenmedi: aynı gün iki aşama, kısmi iade, parça parça ödeme, bir adaydan iki fırsat.

### 5.4 Ölçüler

Hepsi kaynakta, tek satır ya da kova başına tek satır dönen toplam sorgularıdır; satır taşınmaz.

| Ölçü | Tanım | Hangi türde |
|---|---|---|
| Stok | Şu an aşamada bekleyen nesne sayısı (ve tutarı) | hepsi |
| Giriş, çıkış | Bir zaman kovasında aşamaya giren, aşamadan çıkan | `snapshots` hariç (orada yalnız net fark) |
| Geçiş hacmi | Kovada A'dan B'ye geçen | `milestones`, `chain`, `history` |
| Aşamada süre | Ortanca ve yüzde 90 | `milestones`, `chain`, `history` |
| Geç payı | `late` koşulunu sağlayan pay | `late` tanımlıysa |

**Hakem:** akışın kendi mutabakatı. Bir pencerede `giriş − çıkış = stok farkı` her aşamada tutmalı; aşamaların stok toplamı sayılan nesne sayısına eşit olmalı. Tutmuyorsa eksik bir aşama ya da yanlış bir koşul vardır; kontrol `stop` der (§5.9).

#### Sayma kuralları ve denemesi (A1.2'den önce, 2026-12-22)

İki dünyanın hakem sorguları elle, dünya dünya yazıldı ve birbirine benzemiyor (biri kendine join, öteki pencere fonksiyonu). Üretici ise her tanımdan aynı kurallarla sorgu çıkarmak zorunda. Soru: tek bir kural kümesi, yalnız tanıma bakarak, elle çıkarılmış bütün sayıları verir mi?

Deneme: `spike/measures/trial.py` her sorguyu tanımdan kurar (yalnız DuckDB lehçesi, anlar metne yazılı; üretici değil), dünyada çalıştırır ve `expected.yaml` ile karşılaştırır.

1. Bir nesne kendi `counts` koşulları tutuyorsa sayılır; bir belge izlenen nesneyi ancak yoldaki her nesne sayılıyorsa taşır.
2. Tarihli aşamaya (`milestones`, `chain`) bir kez girilir: sayılan belgelerden **ilkinin** anında. Günlük aşamasına, öyle diyen her satırda girilir.
3. Tarihli bir giriş, daha ilerideki **tarihli** bir aşamaya aynı anda ya da daha önce girilmişse düşer: tarih nesneyi yalnız ileri götürür. Günlük girişi hiç düşmez ve hiçbir girişi düşürmez. (İlk yazımda "tarihli" sözü yoktu; deneme zaten yalnız tarihlilere bakıyordu, üretici yazılırken fark edildi: sözüne uyulsa kaybedilen bir fırsatın sonraki teklifi düşerdi.)
4. Kalan girişler zaman sırasıyla nesnenin yoludur: bir aşamadan, sonrakine girdiği an çıkar. Aynı anda iki giriş varsa tanımda önce gelen aşama öncedir.

| Koşu | Sonuç | Kanıt |
|---|---|---|
| Dört kuralla, üç akış | 34 sayı kümesinin 34'ü elle çıkarılanla aynı (stok üç anda, giriş, çıkış ve geçişler iki ayda, tutar, iki ortanca süre, geç payı, sayılan nesne) | `evidence/measures-trial.txt` |
| Kural 3 olmadan | 4 küme farklı | `evidence/measures-trial-without-a-rule.txt` |
| Kural 1 olmadan | 19 küme farklı | aynı dosya |
| Kural 2 olmadan (ilk yerine son belge) | 5 küme farklı | aynı dosya |

Kural 2 ilk koşuda **hiçbir** sayıyı değiştirmedi: A1.0'ın verisi ilk ile son belgeyi ayırmıyordu (kısmi sevkiyatın iki teslimi de aynı aydaydı). Tedarik dünyasına okuma anından sonraya düşen bir teslim satırı eklendi (`OUT27`); elle çıkarılmış sayıların hiçbiri değişmedi, kural artık 5 kümeyi taşıyor.

Ölçülerin tanımı (denemede böyle kuruldu): stok, `at` anından önce girilmiş ve henüz çıkılmamış; giriş ve çıkış, pencerenin içinde (başı dahil, sonu hariç); geçiş, çıkışların gittiği yere göre dökümü; tutar, stoktaki nesnelerin ölçüsü (başka nesnedeyse yol boyunca toplanır, yoksa sıfır); süre, bir aşamadan sonrakine geçen gün, bütün geçişler üzerinden ortanca; geç payı, aşamaya girenlerde giriş anının `late.after` kolonundan (başka nesnedeyse yoldakilerin en erkeninden) sonra olduğu pay.

Üretici yazılırken (A1.2) denemenin göstermediği iki şey çıktı, ikisi de sahibin kararına açık: başka nesnedeki ölçü denemede bir belgeyi ona varan **satır sayısı kadar** topluyordu (dünyaların tek ölçüsünde görünmüyor); üretici her belgeyi izlenen nesne başına bir kez toplar. Geç payında deneme, karşılaştırılacak belgesi olmayan girişi dışarıda bırakıyordu; üretici yukarıdaki tanıma uyar (paydada, geç değil). Ayrıntı ve öteki açık noktalar `GUNLUK.md`, A1.2 girişinde.

Denenmedi: DuckDB dışındaki lehçeler (ortanca ve gün farkı her motorda ayrı yazılır), anların parametre olarak bağlanması, ifadelerin izinli listeden geçmesi, aynı ana düşen iki giriş (kural 4'ün ikinci cümlesi veride yok), yüzde 90 (dünyalarda yalnız ortanca var), büyük veri.

#### Sahibin dört kararı ve denemesi (2026-12-22)

A1.2 dört soruyu açık bırakmıştı; sahibi dördünü de karara bağladı:

1. İki nesnenin paylaştığı belge **bölüştürülür** (bütünüyle ikisine de yazılmaz).
2. **Tarihsellik önemli:** tutar bir ana aittir; belge kendi tarihinden itibaren sayılır.
3. Ortanca süre ve geç payı **tarih aralığı alır**.
4. **Tarih olmalı;** tarihi olmayan kaydın tarihi **ilgili kayıtlarından** alınabilir.

Kural 11 gereği yapılmadan önce denendi. `spike/decisions/hand.yaml` iki dünyanın verisinden elle çıkarıldı ve denemeden **önce** commit edildi (`c40f24c`); `spike/decisions/trial.py` aynı sayıları tanımdan kurup DuckDB'de çalıştırdı. İlk koşuda 45 sayının 45'i tuttu; ardından bir durum daha eklendi (bir payın kimseye gitmemesi), 47'nin 47'si: `evidence/decisions-trial.txt`. Yanlış yazılmış bir el sayısı yakalanıyor (bir sayı bozulup koşuldu: 1 "NOT MET").

**Bir belge nasıl bölünür.** Yol boyunca her adım, bırakılan kaydı vardığı kayıtlara paylaştırır: o kayda giden satırların ağırlığı bölü kaydın bütün satırlarının ağırlığı. Satırın ağırlığı pay kolonudur (`share`), yoksa 1. Paylar yol boyunca çarpılır, satırlar üzerinden toplanır. Sayılmayan bir kayda giden satırın payı **kimseye gitmez** (yeniden dağıtılmaz). Birden çok yolu olan belge, yolların **ayrıldığı kayıtta** aralarında eşit bölünür. (İlk yazımda "önce yolları arasında" diyordu ve deneme de öyle yapıyordu; yapım sırasında yanlış çıktı: iade nesnesinin iki yolu aynı bağla başlayıp teslimatta ayrılıyor, sözüne uyulunca P002 kendi iadesinin yarısını alıyor ve toplam tutmuyor. Yolları ilk bağda ayrılan belgede iki okuma aynıdır; `hand.yaml`'ın hiçbir sayısı buna bağlı değil.)

```mermaid
flowchart LR
  INV["INV-01<br/>3000"] -- "satır 1000<br/>pay 1/3" --> SO1["SO-01"]
  INV -- "satır 2000<br/>pay 2/3" --> SO2["SO-02"]
  SO1 -- "satır 1000<br/>pay 1/1" --> Q1["QTN-01"] --> L1["LEAD-01<br/>1000"]
  SO2 -- "satır 2000<br/>pay 1/1" --> Q2["QTN-02"] --> L2["LEAD-02<br/>2000"]
```

| Karar | Denenen | Sonuç |
|---|---|---|
| 1 | Faturalanan tutar, aday başına: bütün (bugünkü) / satır sayısıyla / satırın tutarıyla | 3000+3000+1500+900 = **8400** (belgeler 5400) / 1500+1500+1500+900 = 5400 / **1000+2000**+1500+900 = 5400 |
| 1 | Teslimatlar, sipariş başına (iki siparişin malzemesini kullanan üretim; satır tablosu yok) | bütün **8** (siparişe varan 6) / satırla 6 / miktarla (15:5) 1,5 + 0,5, toplam 6 |
| 1 | İki yolu birden olan teslimat (25'e üretim de yazıldı) | iki yola yarım yarım, toplam yine 6 |
| 1 | Bir satırı sayılmayan siparişe giden fatura (SO-02 taslak) | LEAD-01 1000'ini korur; 2000 kimsenin değil (5400'ün 3400'ü dağıtıldı) |
| 2 | Faturalanan tutar aşamaya göre, 1 Haziran | anla: faturalandı 1500, ödendi 3000. Ansız: ayrıca **açık 900** (22 Haziran'ın faturası) |
| 2 | Teslimatlar aşamaya göre, okuma anı | anla: teslim 4 (6 Temmuz'un teslimi yok). Ansız: 5 |
| 3 | Ortanca gün, pencereyle (geçiş, yapıldığı pencereye aittir) | teklif→sipariş: Mayıs 7, Haziran 6,5 (bütün geçmiş 7). onay→teslim alma: Mayıs 22, Haziran 11,6 (bütün geçmiş 21) |
| 3 | Geç payı, pencereyle (giriş, olduğu pencereye aittir) | ödeme: Mayıs 1,00, Haziran 0,00 (bütün geçmiş 0,67). teslim alma: 0,50 ve 0,50 (0,43) |
| 4 | Vadesi olmayan fatura (INV-01) | bugün: 3 girişin 0'ı geç (**iki geç ödeme zamanında görünüyor**). Dışarıda: 1'in 0'ı, tarihsiz 2. Siparişin tarihinden: 3'ün 2'si, tarihsiz 0 |
| 4 | Planlanan tarihi olmayan sipariş (P002) | bugün 0,29 (7'nin 2'si); dışarıda 0,33 (6'nın 2'si), tarihsiz 1 |
| 4 | Tarihi olmayan fatura (INV-02), tutarın anı | dışarıda: 1500 hiçbir anda sayılmaz, tarihsiz 1. Siparişin tarihinden: 1 Haziran'da "sipariş" aşamasında 1500 |

**Eşikler** (`hand.yaml`'ın sonunda, koşudan önce): bir bölme yolu, (a) nesnelerin aldıkları bir nesneye varan belgelerin toplamını kuruşu kuruşuna veriyorsa (iki dünyada ve iki yolda) ve (b) satırlar tutar taşıyorsa her nesne satırlarının dediğini alıyorsa geçer. "Bütün" (a)'yı, "satır sayısı" (b)'yi tutmuyor; "pay kolonu" ikisini de tutuyor, pay kolonu olmayan yerde satır sayısına düşüyor.

**Biçime gelenler** (`truejoin-flow/0`, hâlâ taslak):

```yaml
links:
  invoice_of_order:
    from: invoice
    to: order
    through: {table: tabSales Invoice Item, from: {parent: name}, to: {sales_order: name}, share: amount}
  material_of_production: {from: move, to: production, match: {raw_material_production_id: id}, share: product_uom_qty}
measures:
  billed:
    object: invoice
    expr: grand_total
    at: [{object: invoice, column: posting_date}, {object: order, column: transaction_date}]   # sırayla: ilk tarihi olan
late:
  - {stage: paid, after: [{object: invoice, column: due_date}, {object: order, column: transaction_date}]}
```

**Benim seçtiğim varsayılanlar** (sahibin dediğinin içinde değildi; sahibi 2026-12-22'de hepsini onayladı, yalnız gün tutan vadenin günün başı sayılması dahil):

- Pay kolonu yazılmamışsa her satır 1 sayılır (satır sayısıyla bölünür).
- Sayılmayan bir kayda giden pay kimseye yazılmaz, kalanlara dağıtılmaz; ne kadarının dağıtılmadığını A1.3 raporlar.
- Sıradaki hiçbir kayıtta tarih yoksa giriş (ya da belge) hesabın **dışında** kalır ve "tarihsiz" diye sayılıp yanında verilir; zamanında sayılmaz.
- İzlenen nesnenin kendi ölçüsü (siparişin tutarı) tarih istemez: nesne ilk aşamasına girdiği andan beri vardır. Başka nesnedeki ölçü `at` olmadan kabul edilmez.
- Bir geçiş yapıldığı pencereye (çıkış anı), bir giriş olduğu pencereye aittir.

Bu kararlarla §5.4'ün yukarıdaki "süre: bütün geçişler üzerinden" ve "geç payı: aşamaya girenlerde" tanımları eskidi: ikisi de pencere alır, geç payı tarihsiz girişi dışarıda bırakır.

Deneme `b99873b`'de koştu (2026-12-22, `.venv/bin/python docs/plans/flows/spike/decisions/trial.py`). Yapım tanım biçimini değiştirdiği için (`late.after` artık liste) deneme sonraki commit'lerde olduğu gibi koşmaz; yeniden koşmak için o commit'e dönülür. Aynı sayıları artık `tests/flows/adapters/test_flow_decisions.py` üreticiden okuyor.

Denenmedi: DuckDB dışındaki lehçeler; ileri yönde yürünen bir bağda pay kolonu (kayıt tek bir kayda gider, pay hep 1); ikiden çok yol; bölünen payların çok satırlı gerçek veride yuvarlanması; pencereyle yüzde 90.

#### Aynı güne düşen aşamalar ve değişmeyen günlük satırı (faz A1 sonu, 2026-12-22)

Faz sonu kod incelemesinin iki bulgusu sayma kurallarının kendisindeydi (`evidence/phase-a1.md`):

- **Aynı gün.** Müşteri dünyasına aynı gün kesilmiş bir sipariş, fatura ve ödeme eklenince nesnenin yolu `new, quoted, paid` çıkıyor: sipariş ve fatura düşüyor. Sebep kural 3'ün "aynı anda **ya da** daha önce" sözü ve yalnız günü tutan kolonların (tarih) gece yarısı diye okunması. Gerçek veride aynı gün kesilen belge olağandır; `order_holds` kontrolü de aynı yüzden haksız yere durduruyordu.
- **Değişmeyen satır.** Her kayıtta satır yazan bir günlükte, aynı aşamayı yeniden söyleyen satır yeni bir giriş sayılıyor: nesne aşamaya üç kez girmiş, bekleme süresi üçe bölünmüş görünüyor.

Elle çıkarılan on durum (`spike/sameday/hand.yaml`) ve eşikler denemeden **önce** yazıldı (`954e737`): bir sayma yolu, on durumun hepsinde elle çıkarılan yolu verirse geçer; bugünkü yol en az incelemenin durumunda düşmeli.

| Yol | Ne yapar | Elle çıkarılanla aynı |
|---|---|---|
| A | bugünkü: ileride tarihli bir aşamaya aynı anda ya da önce girilmişse düşer | 10'da 5 |
| B | yalnız **kesin önce** girilmişse düşer | 10'da 6 |
| C | B, ve ikisinden biri yalnız günü tutuyorsa günle karşılaştırılır; gün içinde tanımın sırası | 10'da 8 |
| D | C gibi düşürür; sırada, yalnız günü tutan giriş o günün **kendinden önceki aşamalara ait son saatli girişinden** hemen sonra durur (yoksa günün başında) | 10'da 9 |
| D+E | ve nesnenin zaten durduğu aşamaya giriş, giriş değildir | **10'da 10** |

Kanıt: `evidence/sameday-trial.txt` (`4d00bb9`, `.venv/bin/python docs/plans/flows/spike/sameday/trial.py`). C'nin düştüğü durum: kaybedildi (09:00), yeniden açıldı (15:00), aynı gün teklif verildi; tanımın sırası teklifi kayıptan önceye koyuyor. D bunu doğru verir, çünkü teklif "açık"ın o günkü son saatli girişinden sonra durur.

```mermaid
flowchart TD
  G[Bir giriş: aşama, an] --> K{Tarihli mi?}
  K -- hayır, günlük --> S[Hiç düşmez]
  K -- evet --> Y{İleride tarihli bir aşamaya<br/>daha önce girilmiş mi?<br/>biri yalnız gün tutuyorsa günle,<br/>ikisi de saatliyse anla, kesin önce}
  Y -- evet --> X[Düşer]
  Y -- hayır --> S2[Kalır]
  S --> O[Sıra: saatli girişler anlarıyla;<br/>yalnız gün tutan, o günün kendinden önceki<br/>aşamalara ait son saatli girişinden hemen sonra]
  S2 --> O
  O --> E{Nesnenin durduğu<br/>aşamaya mı?}
  E -- evet --> N[Giriş değil]
  E -- hayır --> P[Yolun bir adımı]
```

Yapılabilirlik de denendi: D+E tek bir SQL ifadesi olarak (DuckDB, pencere fonksiyonlarıyla) on durumda aynı yolu verdi. "Yalnız günü tutar" bilgisi tanımdan değil **değerden** okunarak da (anı tam gece yarısı olan giriş) on durum tuttu; böylece tanım biçimi ve özeti değişmez. Bedeli: tam gece yarısı atılmış gerçek bir saat damgası gün gibi okunur (o gün içinde aşamasının sırasına göre yerleşir, günler arası sırası değişmez).

Yapılacak kural (kural 3 ve 4'ün yeni hali, kural 5 eklenir):

3. Tarihli bir giriş, daha ilerideki tarihli bir aşamaya **daha önce** girilmişse düşer. İkisinden biri yalnız günü tutuyorsa günler, ikisi de saatliyse anlar karşılaştırılır; eşitlik düşürmez.
4. Kalan girişler zaman sırasıyla nesnenin yoludur. Yalnız günü tutan giriş, o günün kendinden önceki aşamalara ait son saatli girişinden hemen sonra, öyle bir giriş yoksa günün başında durur; aynı yere düşenler tanımın sırasıyla.
5. Nesnenin zaten durduğu aşamaya giriş, giriş değildir (aynı aşamayı yeniden söyleyen günlük satırı).

Yapımın eşiği (denemenin gösteremediği): iki dünyanın `expected.yaml` sayıları **hiç değişmeden** tutmalı, on durum dört lehçede üreticiden aynı çıkmalı, `order_holds` aynı gün kesilmiş belgelerde durdurmamalı.

**Yapımdan sonra (`93e3348`, kanıt `evidence/sameday-build.txt`).** Eşiklerin altısı da tuttu: iki dünyanın sayıları hiç değişmedi; on durum dört lehçenin metninde ve gerçek PostgreSQL 16'da elle çıkarılanı verdi; incelemenin üç senaryosu düzeldi (verilen 5 siparişin 5'i `placed`'e giriyor; aynı gün kesilmiş sipariş, fatura ve ödeme üç aşama, `quoted > paid` yok; iki bekleyen talep için `waiting` girişi 2, bekleme 3 gün). Kurallar tek tek kör edildi: kural 3 için 37, kural 4 için 34, kural 5 için 25 test düştü. Ayrıca elle çıkardığım beş yeni durum dört lehçede tuttu.

Yapımın gösterdiği, denemenin göstermediği:

- **Denemenin SQL'i bir biçimde kuraldan ayrılıyor:** aynı saniyede açılıp kaybedilen ve o gün teklif verilen kayıtta deneme teklifi kayıptan sonraya koyuyor, kural açılışın hemen ardına. On durumda bu yok. Kural yapıldı, deneme değiştirilmedi.
- **Bir girişin iki anı var:** durduğu yer (pencere, stok, süre) ve kolonun söylediği (gecikme, saat kontrolü). Gecikme durduğu yerden okunsaydı, vadesinde ödenen bir belge geç görünürdü.
- **İlk yazım yanlış değil ama yavaştı:** kendine join ile 50.000 kayıtta sayı başına DuckDB'de 50 ila 60 sn. Dünyalar bunu göstermedi; pencere fonksiyonuyla yeniden yazıldı. Büyük veride bir sayı öncekinin 1,5 ila 3 katı sürüyor (50.000 kayıt ve yaklaşık 160.000 günlük satırı: DuckDB 0,62 sn → 1,56 sn, PostgreSQL 4,0 sn → 7,8 sn; 7 sayı ve `order_holds`).
- **Hiçbir şey değiştirmeyen satır, araya tarihli bir aşama girmişse nesneyi geri götürür** (açık, tarihle teklif, yeniden "açık" diyen satır). Kural 5 bunu kapsamaz; yeni kural uydurulmadı. Günlüğe bir koşul (`eski IS NULL OR eski <> yeni`) çözer; A1T'nin ayarlarına aday.

Denenmedi: DuckDB dışındaki lehçelerde ifadenin kendisi; anları saat dilimi taşıyan kolonlar (gece yarısı hangi dilimde); bir günde ikiden çok yalnız-gün aşaması ile araya giren birden çok günlük satırı (on durumda en çok biri var); büyük veride pencere fonksiyonlarının süresi.

### 5.5 Canlı değerler

- **Kaynak:** zamanlanmış toplama. `Scheduler` her `flows.refresh_interval` saniyede ölçü sorgularını kaynakta koşturur. CDC varsayılan değil (G3).
- **Yayın:** süreç içi; yeni port `FlowFeed` (yayınla, abone ol). Bugün tek uygulama; aracı gerekirse aynı portun arkasına gelir.
- **Uç:** `GET {api_prefix}/flows/{name}/feed`, `text/event-stream`, `fetch` ile okunur.
- **İletiler:**

| Olay | İçerik | Ne zaman |
|---|---|---|
| `snapshot` | `seq`, tanımın özeti, her aşamanın ve geçişin ölçüleri, verinin anı | Bağlanınca; `seq` boşluğunda |
| `delta` | `seq`, yalnız değişen ölçüler | Her yenilemede, değişen varsa |
| `unknown` | Tanımın bilmediği bir durum değeri ya da bağ, sayısıyla | Görülünce |
| `stale` | Kaynak okunamadı; son iyi anın zamanı | Hata olunca |
| `retired` | Tanımın özeti değişti; istemci tanımı yeniden okur | Yeniden onayda |
| (yorum satırı) | Kalp atışı | 15 sn'de bir |

- Sunucu konuşma tutmaz (dashboard yürüyüşündeki gibi): yeniden bağlanan istemci son `seq`'i söyler, sunucu ya eksik deltaları ya da tam `snapshot` gönderir.
- **"Veriye göre şekillenme":** onaylı tanımın bilmediği bir değer geldiğinde akış kendiliğinden değişmez. Değer ekranda **onaysız** diye, kesik çizgiyle ve sayısıyla görünür; onaylayana soru olur. Sessizce eklenen bir aşama ADR 13'ün önlediği şeydir.

### 5.6 Ekran

- Konsolda yeni görünüm: **Flows / Akışlar** (`#flows/<ad>`); tanımlama ve onay **Administration** altında (`#admin/flows`), dashboard yürüyüşünün kalıbıyla.
- Çizim: elle SVG. Düğüm = aşama (ad, stok, kendi ortalamasına göre doluluk); kenar = geçiş (kalınlık = hacim); jeton = kenarda hareket eden nokta.
- **Jeton bir satır değildir.** Bir jeton `k` nesneyi temsil eder; `k` lejantta yazar. Hız, geçişin ortanca süresinden gelir. Böylece kişi tek tek izlenmez ve jeton sayısı sınırlı kalır (en çok 1.000; §3).
- Zaman: **canlı** (son pencere) ve **yeniden oynat** (önceden hesaplanmış kovalar üzerinde kaydırıcı).
- Yerleşim: sunucuda hesaplanır (§3, madde 3), tanıma yazılır; kişi sürükleyip saklayabilir. Yeni düğüm komşularının yanına konur, var olanlar oynamaz.
- Mantık sunucuda kalır: konumlar, bir jetonun kaç nesne ettiği ve deltalar sunucudan gelir; tarayıcı çizer. Konsolun JavaScript'i için bir test düzeni yok (G23).
- Aşama kartı: ölçüler, kanıt (`schema / data / reconciliation / human`), okunma anı, "Superset'te aç".
- Erişilebilirlik: `prefers-reduced-motion` açıksa jeton yok, sayılar var; her düğüm klavyeyle seçilir; gecikme yalnız renkle değil etiketle de söylenir; grafiğin altında aynı verinin tablosu.
- Referans görseldeki izometrik çizim işlev için gerekmez ve ikon seti ister; ilk sürüm Carbon'un düz dili. Tasarım onayı (🛑) ekran kodundan önce.

#### Çizim: düğüm, kenar, kart, lejant (A2.0, 2026-12-23; sahibinin onayını bekliyor)

Bir öneridir, ekran değildir: konsolun kodu kullanılmadı, yalnız yazı tipi ve renkleri (Carbon g10 ve g100). Çizimdeki her sayı, iki örnek dünya için `GET /flows/{ad}` ve `/metrics` rotalarının verdiği yanıttan gelir (`spike/design/dump.py` → `spike/design/data.json`, `main` `99f8d1b`); hiçbiri uydurulmadı. Çizen: `spike/design/draw.py`; resimler başsız Chrome ile alındı.

| | |
|---|---|
| Tedarik akışı, açık tema (en küçük grup 1'e indirilerek: dünya 11 sipariş) | ![](evidence/design/flow-screen-tedarik-light.png) |
| Aynısı, koyu tema | ![](evidence/design/flow-screen-tedarik-dark.png) |
| Müşteri akışı: yan şerit ve geri dönüş | ![](evidence/design/flow-screen-musteri-light.png) |
| Müşteri akışı, varsayılan en küçük grupla (5): her sayı eşiğin altında | ![](evidence/design/flow-screen-musteri-least5-light.png) |

Önerilen:

- **Düğüm:** aşamanın adı ve o an bekleyen sayı; gecikme varsa adın altında yazıyla (`geç %50`), yalnız renkle değil. Seçili düğümün çerçevesi vurgu rengi.
- **Kenar:** kalınlık pencerede geçen nesne sayısıyla; üstünde "geçen · ortanca gün". Aşama atlayan geçiş kutuların üstünden yay; tanımın sırasına ters giden kesikli.
- **Jeton:** kenar üstünde nokta; bir noktanın kaç nesne ettiği lejantta (`TOKEN`, sunucudan gelecek).
- **Kart:** seçili aşamanın bekleyeni, gireni, çıkanı, tutarı, gecikme payı (kaç belgede yargılandığıyla) ve kanıtı; grafiğin altında, konsolun ontoloji ekranındaki ayrıntı kutusunun yerinde.
- **Lejant:** yalnız çizimde görünenler; eşiğin altındaki sayı `< 5` diye yazılır ve lejantta söylenir.
- **Tablo:** grafiğin altında aynı sayılar.

Çizimde olmayan ve nedeni:

- **Doluluk** ("kendi ortalamasına göre"): rota bir aşamanın ortalama stokunu vermiyor; uydurulmadı. Ekranda istenirse önce sayı gelmeli (A2.2'den önce karar).
- **"Superset'te aç":** A3'ün işi; düğmesi olmayan bir şeyin düğmesi çizilmedi.
- **Zaman denetimi** (pencere, yeniden oynatma): A2.4; kovaların verisi yokken kaydırıcı çizilmedi. Pencere başlıkta tarih olarak duruyor.
- **Hareket:** resim durağan; jetonlar yerlerinde duruyor.

**Daha soyut adımlar (satıcı, depo, fabrika, müşteri): sahibinin sorusu, 2026-12-23.** İki yol denendi, tedarik dünyasında, en küçük grup 1 iken (`spike/design/places.py`; hangi aşamanın hangi yere ait olduğu koşudan önce yazıldı):

| | A: daha kaba bir tanım | B: yedi aşamayı yerlere toplamak |
|---|---|---|
| Ne ister | Hiçbir şey: aynı nesneler ve bağlarla beş aşamalı ikinci bir tanım; ürün onu olduğu gibi onaylıyor ve okuyor | Aşamaya bir "yer" alanı ve sunucuda yere göre sayılar |
| Bekleyen (satıcı, depo, fabrika, müşteri, iade) | 3, 2, 1, 4, 1 | 3, 2, 1, 4, 1 |
| Tutar | 800, 1.800, 900, 3.800, 2.000 | aynı |
| Yerler arası geçiş | 2, 3, 3, 1, 1 nesne; ortanca 14,3 / 21 / 7 / 28 / 14 gün | nesne sayıları aynı; **ortanca süre çıkarılamaz** (ortancaların ortancası ortanca değildir) |
| Eşiğin altındaki sayılar | sunucu yerin kendi sayısını yargılar | toplanamaz: `< 5` ile `< 5` ne eder bilinmez |
| Ayrıntıya inmek | iki ayrı akış: özet ve ayrıntı, birbirine bağlı değil | tek akış: bir yere tıklanınca aşamaları açılır |

İkisi de aynı sayıları verdi. A bugün çalışıyor; B, özetten ayrıntıya tek akışta inmeyi sağlar ama yapım ister. Çizim A'nın sayılarıyla: ![](evidence/design/flow-screen-tedarik-places-light.png)

**Simgeli yerler (sahibi örnek olarak Palantir ürünlerindeki görselleştirmeyi gösterdi, 2026-12-23).** Alınan fikirdir, görünüm değil: yerler birer simgeyle, aralarındaki akışla ve bir yere inilebilmesiyle gösterilir; çizim konsolun kendi dilinde (Carbon, düz) kalır. Simgeler Carbon'un simge setinden (`@carbon/icons` 11.94.0, Apache-2.0): `delivery-truck`, `inventory-management`, `industry`, `customer`, `return`. Set çizim için geçici bir klasöre indirildi; **depoya eklenmedi**, eklenmesi (konsola vendor) sahibinin kararıdır.

| | |
|---|---|
| Açık tema | ![](evidence/design/flow-screen-tedarik-places-icons-light.png) |
| Koyu tema | ![](evidence/design/flow-screen-tedarik-places-icons-dark.png) |

Çizilmeyen: bir yere tıklanınca aşamalarının açılması (B yolunu ister); harita ya da coğrafi yerleşim; mağaza gibi tanımda olmayan yerler (tedarik dünyasında mağaza yok).

Denenmedi: gerçek boyutta bir akış (50 aşama).

#### Genel durum panosu: hareketli öneri (A2.0, 2026-12-23; sahibinin onayını bekliyor)

Sahibi çizimin "mümkün olduğunca etkileyici, genel durumu gösteren gösterişli bir pano" olmasını istedi ve doluluğun ilk sürümde olmasını onayladı. Öneri tek sayfadır ve hareket eder: `evidence/design/dashboard.html` (kendi içinde, ağ istemez; tarayıcıda açılır). Yine konsolun kodu değil; yazı tipi ve renkler konsolun (Carbon g10 ve g100, sistemin temasını izler).

**Veri.** `spike/design/buckets.py` tedarik dünyasında iki onaylı akışı (yedi aşamalı `supply-chain` ve beş yerli `supply-places`, A yolu) rotalardan okur: son 30 gün için birer, sekiz haftanın her biri için birer `/metrics` çağrısı (toplam 18 çağrı, DuckDB'de 9 saniye; kaynağa yükü ölçülmedi). Sonuç `spike/design/buckets.json`; sayfayı ondan `spike/design/prototype.py` yazar. Sayfadaki her sayı bu yanıtlardandır. Sayfanın kendi hesapladığı iki şey vardır ve ikisi de sayfada söylenir: bir yerin sekiz hafta sonundaki bekleyeninin **ortalaması**, ve noktaların hızı (ortanca süreyi izler, 2,6 ile 9 saniye arasında; bir siparişin o anki yeri değildir).

| | |
|---|---|
| Son 30 gün, koyu tema | ![](evidence/design/dashboard-dark.png) |
| Aynısı, açık tema | ![](evidence/design/dashboard-light.png) |
| Bir hafta seçilince (2–9 Haziran): sayılar, şeritler ve seçili sütun o haftanın | ![](evidence/design/dashboard-week.png) |
| Telefon genişliği (412 px): tuval yana kayar | ![](evidence/design/dashboard-phone.png) |

Önerilen:

- **Üst sıra:** akıştaki sipariş, müşteriye teslim, depoya geç gelenlerin payı (kaç belgeden), teslim bekleyen tutar; her birinin yanında sekiz haftalık çizgisi, seçili hafta noktayla.
- **Tuval:** yerler simgeleriyle; aralarında **kalınlığı geçen sipariş sayısı olan şeritler** ve şeridin içinde, her sipariş kendi kulvarında hareket eden noktalar. Şeridin üstünde geçen sayı, altında ortanca süre. Yer atlayan geçiş (satıcıdan müşteriye) yay. O hafta hiçbir şeyin geçmediği bağ ince noktalı çizgi.
- **Doluluk:** her yerin içinde son sekiz haftanın bekleyeni sütunlarla, ortalaması kesik çizgiyle; büyük sayı o anki bekleyen, yanında `ort.`. "Kendi ortalamasına göre" böylece bir oranla değil, verinin kendisiyle görünür.
- **Gecikme:** yerin altında uyarı simgesi ve yazıyla ("%50 geç, 2 belgeden"); yalnız renkle değil.
- **Yer × hafta tablosu:** bekleyen sayılar, koyuluğu sayıyla artan tek renkle; aynı zamanda zaman denetimi: bir sütuna ya da hücreye basınca pano o haftaya geçer, "Haftaları oynat" sekiz haftayı sırayla gösterir.
- **Seçili yer:** bekleyen, giren, çıkan, tutar ve **içindeki adımlar** (Depo: Kabul → Depo), ayrıntılı akışın sayılarıyla.

Denenen (`evidence/design/dashboard-tried.txt`, `spike/design/try_dashboard.mjs`): noktalar hareket ediyor; bir yer seçilince kart değişiyor ve odak yerde kalıyor (klavyeyle Enter ve boşluk da seçer); "Haftaları oynat" sekiz haftayı gösterip duruyor; sayfa hatası yok. Hareketi azaltmayı isteyen sistemde noktalar durur.

**Design Slop Cop** (`github.com/AdrianKrebs/design-slop-cop`, daha önce incelenen `e2fab6c` commit'inde; `spike/design/slopcop.mjs` onu bu makinenin Chrome'uyla çalıştırır, başka commit'te ya da değişmiş bir kopyada çalışmaz; yeni bir şey kurulmadı). Sonuç `evidence/design/slopcop.txt`: sistemin temasında **14 örüntünün 0'ı**. Koyu tema adresle zorlanınca 1 ("Perma dark"): **bırakıldı**, çünkü sayfa kalıcı koyu değildir, sistemin temasını izler; bayrak zorlamanın kendisinden gelir. Araç açılış sayfaları için yazılmıştır; bir panonun kötü olabileceği yerlerin çoğunu ölçmez.

Bu denemenin bulduğu:

- **Sonda duran yerde "ortalamaya göre doluluk" bir şey söylemez.** Müşteri ve İade'de bekleyen yalnız artar; son hafta hep ortalamanın üstündedir. Çizildi, ama ürüne böyle girmemeli: öneri, ortalama çizgisinin yalnız bir şeyin çıktığı yerlerde çizilmesi. Sahibin kararı.
- **`/metrics` geçişleri her çağrıda aynı sırayla vermiyor.** `buckets.py` iki kez koşuldu; sayılar aynı, `transitions` listesinin sırası farklıydı (`evidence/design/buckets.txt` ikinci koşudur). Ekran sıraya güvenmemeli; rotanın sırayı sabitlemesi ayrı bir düzeltmedir (önce başarısız olan bir testle), A2.2'den önce.
- **Haftalık seri 18 çağrı ister.** Ürün için tek çağrıda seri veren bir yol A2.4'te denenmeli; denenmedi.
- **Özetten ayrıntıya inmek iki onaylı akışla yapıldı** (A yolu, yanına ayrıntılı akış). İkisinin birbirine ait olduğunu bugün yalnız bu betik biliyor; ürün için B yolu (aşamaya "yer" alanı) ya da iki akışı bağlayan bir alan gerekir. Sahibin kararı.

Sayfada olmayan: eşiğin altındaki sayıların gösterimi (en küçük grup 1 iken çizildi; `< 5` hali yukarıdaki durağan çizimde); "Superset'te aç" (A3); müşteri akışı; kişinin sürüklediği konumlar; canlı değer (sayfa kayıtlı yanıtları gösterir).

Denenmedi: gerçek boyutta bir akış; ekran okuyucu; Safari ve Firefox; gerçek bir kaynakta haftalık çağrıların süresi.

#### Yerler: aşamaları yere toplayan adım (B yolu; A2.0a, 2026-12-23)

Sahibi panoyu ve B yolunu onayladı. Öneri: bir aşama bir `place` adı taşır; yer görünümünde nesnenin girişleri yere çevrilir ve art arda aynı yere düşenlerin ilki kalır. Beş sayma kuralı bundan sonra aynen uygulanır; derleyiciye eklenen bir adımdır.

```mermaid
flowchart LR
  E["entries<br/>(kurallardan sonra kalan girişler)"] --> P["in_place<br/>aşama → yer"]
  P --> T["place_turns<br/>önceki giriş hangi yerdeydi"]
  T --> N["entries<br/>yere ilk giriş"]
  N --> V["visits ve ötesi<br/>(değişmez)"]
  E -. yer verilmemişse .-> V
```

Eşikler ve elle sayılar ölçümden önce yazıldı (`spike/places/THRESHOLDS.md`, `hand.yaml`, commit `c8aa34a`); deneme paketin kodunu değiştirmeden adımı koşu için ekledi (`spike/places/trial.py`). Sonuç `evidence/places-trial.txt`:

| | Sonuç |
|---|---|
| Yerin bekleyeni, tutarı = aşamalarınınkinin toplamı; geçişler = yerler arası ayrıntılı geçişlerin toplamı; giren ve çıkan, yer içi geçişler düşülünce (iki dünya, her an ve pencere) | tuttu (42 karşılaştırma) |
| Yerler arası ortanca gün, girişlerden Python'da bağımsız okunanla | aynı |
| Elle sayılar (bir yerin ilk aşamasını atlayan sipariş dahil), dört lehçe ve gerçek PostgreSQL 16 | aynı |
| Yer verilmeyince yazılan SQL | bayt bayt aynı |
| Büyütülmüş durumda süre (50.000 kayıt, PostgreSQL) | 1,07 kat (eşik 1,5) |
| Dört lehçede aynı sayılar | **yazıldığı gibi tutmadı:** Oracle lehçesinin gün sayısı DuckDB'de tam güne iniyor; aşamaların kendi sayısı da aynı biçimde ayrışıyor (adımdan değil, denemenin DuckDB'sinden). Gerçek Oracle'da denenmedi |

İki şey öğrenildi. **A yolu genel olarak yanlış:** yeri ilk aşamasından okuyan kaba tanım, o aşamayı atlayan siparişi yerde görmez (elle durumda bekleyen P 2, Q 1; doğrusu P 1, Q 2). Panonun önerisi tedarik dünyasında A'nın sayılarıyla çizildi ve orada B ile 17 sayının 17'si aynı, çünkü hiçbir sipariş bir yerin ilk aşamasını atlamıyor. **Yerden çıkıp dönmek** (kayıptan yeniden açılan aday) ayrı bir giriş olarak sayılıyor.

Denenmedi: yalnız bugünü tutan akış; `place` alanının tanımdaki biçimi, özeti ve denetimleri; yerlerin konumu; gerçek SQL Server, Oracle, MySQL.

#### Geçmiş: panonun sekiz haftası (A2.0a, 2026-12-23)

Pano her yerde son sekiz haftanın bekleyenini gösterir. Dört yol ölçüldü (`spike/history/THRESHOLDS.md`, ölçümden önce; `spike/history/trial.py`; `evidence/history-trial.txt`), gerçek PostgreSQL 16'da, büyütülmüş durumda:

| Yol | İfade | 50.000 kayıt | 200.000 kayıt |
|---|---|---|---|
| İlk görüntü: son 30 günün bütün sayıları (bugünkü `/metrics`) | 7 | 7,4 sn | 20,9 sn |
| T: bugünkü rota sekiz kez | 56 | 52,3 sn | 182 sn |
| Ö: yalnız bekleyen, sayılan, tutar; sekiz an | 24 | 24,6 sn | 86,8 sn |
| K: sekiz an **bir ifadede** (bekleyen, sayılan, giren) | 3 | 4,6 sn | 12,6 sn |

**Eşikler tutmadı:** ilk görüntü 2 saniyenin (7,4), geçmiş 3 ve 10 saniyenin (en iyisi K: 4,6 ve 12,6) üstünde. Tutanlar: K'nın sayıları T'ninkilerle aynı (48 karşılaştırma) ve dört lehçede iki dünyada bugünkü ifadelerle aynı (64).

Süreyi ifade sayısı belirliyor: her ifade girişleri baştan hesaplıyor, 50.000 kayıtta ifade başına bir saniye kadar. İlk görüntünün 7 saniyesi panonun değil bugünkü rotanın bulgusudur. Geçmiş için K seçildi ve pano onu ilk görüntüden sonra doldurur. Sıradaki deneme, bütün sayıları adımları paylaşan tek ifadede okumaktır; denenmedi.

Ölçülmedi: servisin aynı anda okuması; kaynağın başka bir makinede olması; SQL Server, Oracle, MySQL.

**Tek ifade (aynı gün; `spike/single/`, eşikler ölçümden önce `2380593`, `evidence/single-trial.txt`).** Bütün sayılar, adımları paylaşan tek ifadede okundu: derleyicinin bugün yazdığı adımlar adlarıyla birleştirildi, son SELECT'ler alt alta kondu. Dört eşik de tuttu:

| | Ayrı ifadeler | Tek ifade |
|---|---|---|
| İlk görüntü, 50.000 kayıt | 7,20 sn | **1,52 sn** (eşik 2) |
| İlk görüntü, 200.000 kayıt | 23,68 sn | 5,06 sn |
| Sekiz hafta, 50.000 kayıt | 4,35 sn (K) | **1,86 sn** (eşik 3) |
| Sekiz hafta, 200.000 kayıt | 13,43 sn (K) | 9,31 sn (eşik 10) |

Sayılar ayrı ifadelerinkiyle aynı (büyütülmüş durum ve iki dünya). PostgreSQL paylaşılan adımı bir kez hesaplıyor (`visits`: bir kez hesaplanır, altı kez okunur). Bu, "bir sayıya bir toplam ifade" kuralını "bir okumaya bir ifade" yapar: yapımı sahibin onayını ister. Denenmedi: MySQL, Oracle, SQL Server (adımı her okuyuşta yeniden hesaplar; kazanç olmayabilir).

#### Yerleşim ve yeniden tanıma denemesi (A1.4'ten önce, 2026-12-22)

Soru üçtü: aşamalar nereye konur; yeni bir aşama gelince eskiler yerinde kalır mı; bir veritabanı, akışın ondan okuduklarıyla yeniden tanınır mı. `spike/store/hand.yaml` elle çıkarılıp denemeden önce commit edildi (`8d1a566`); `spike/store/trial.py` geçişleri ürünün üreticisinden (iki dünya, DuckDB), akışın okuduklarını üreticinin `touched`'ından, parmak izini dashboards'ın kendi `fingerprint_of`'undan aldı.

**Yerleşim kuralı.** Bir aşamanın katmanı, nesnelerin ona geldiği aşamaların en uzağından bir sonrasıdır; yalnız tanımın sırasında ileri giden geçişler sayılır. Henüz hiçbir şeyin gelmediği aşama, tanımda kendinden önceki aşamanın ardına konur. Aynı katmandakiler, geldikleri aşamaların şeridine göre, eşitlikte tanımın sırasıyla şeritlere dizilir. Tanımın sırasına ters giden geçiş (kayıptan yeniden açığa) geri geçiştir: katmanı etkilemez, ayrı çizilir. Katman 240, şerit 120 birim.

**Yeni aşama.** Konumu olan hiçbir aşama oynamaz. Yeni aşama kaynaklarının bir katman sağına konur; orası bir hedefinin soluna düşmüyorsa ikisinin ortasına. Bir şerit, bir katman genişliğinden yakın bir aşama varsa doludur.

| Çizim (bu koşunun çıktısı) | |
|---|---|
| Müşteri akışı: `lost` ve `cancelled` yan şeritte, kesikli çizgi geri geçiş | ![](evidence/store-layout-lead-to-payment.svg) |
| Tedarik akışı: tek şerit, iki atlayan geçiş | ![](evidence/store-layout-supply-chain.svg) |
| Araya giren aşama, **ilk koşu**: kutu iki komşusunun üstünde | ![](evidence/store-layout-a-stage-in-between-first-run.svg) |
| Araya giren aşama, düzeltilmiş kuralla | ![](evidence/store-layout-a-stage-in-between.svg) |

| Koşu | Sonuç | Kanıt |
|---|---|---|
| İlk | 32'nin 32'si, **ama kural yanlıştı** | `evidence/store-trial-first-run.txt` |
| Düzeltilmiş kuralla | 32'nin 32'si | `evidence/store-trial.txt` |

İlk koşuda bütün sayılar tuttu ve yanlışı hiçbiri göstermedi; **resim gösterdi.** Araya giren aşama iki katmanın ortasına, onların şeridine konuyordu ve kutusu iki komşusunun üstüne biniyordu. "İki aşama aynı konumda olmasın" eşiği bunu görmüyordu, çünkü üst üste binen iki kutunun konumu aynı değildir. Eşik "üst üste binmesin" oldu, kural yukarıdaki "bir katman genişliğinden yakın" halini aldı; düzeltme `hand.yaml`'da tarihiyle yazılı.

| Denenen | Sonuç |
|---|---|
| İki dünyanın yerleşimi | elle çıkarılan konumlarla aynı; ileri geçişlerin hepsi sağa gidiyor; kesişen geçiş 0 |
| Sona eklenen aşama; yana eklenen iki aşama | eskilerden oynayan 0; yeni aşama, baştan yerleşimin koyacağı yerde |
| Araya giren aşama | eskilerden oynayan 0 (baştan yerleşim 4 aşamayı oynatırdı); yeni aşama alt şeritte |
| 50 aşamalı uydurma akış, beşer beşer büyütülerek | baştan yerleşim 0,4 ms; hiçbir eski aşama oynamadı, üst üste binen yok, sola bakan ileri geçiş yok |
| Aynı akışta kesişen geçiş (eşiksiz, yalnız rapor) | 68 geçişin 55'i baştan, 59'u büyütülerek kesişiyor: şerit sıralaması tek geçişli, büyük akışta kötü |
| Yeniden tanıma (tedarik akışı 4 tablonun 23 kolonunu okuyor) | değişmemiş şema: `exact`. Okumadığı kolon eklenmiş ya da türü değişmiş: `compatible`. Okuduğu kolonun (pay kolonu dahil) türü değişmiş ya da kolon gitmiş: `none`. Kolon adları büyük harfle: `exact` |

**Bulunan iki sınır:**

- **Tablo adı büyük harfle gelirse tanınmıyor** (`none`). `fingerprint_of` kolon adlarını harf büyüklüğüne bakmadan karşılaştırıyor, tablo adlarını öyle değil. Dashboards'ta da böyle; tanım tabloyu veritabanının bildirdiği adla yazdığı sürece (ADR 15) sorun çıkmaz. Değiştirilmedi, yazıldı.
- **Atlayan geçiş düz çizilirse aradaki kutuların içinden geçer** (talep → teslim alma, onayın içinden). Çizimde yay olmalı (A2.2); resimlerdeki yaylar denemenin, ürünün değil.

Yapımın (A1.4) eklediği ve gösterdiği:

- İki aşama, yatayda bir katman genişliğinden **ve** düşeyde bir şerit yüksekliğinden yakınsa üst üste biner. Deneme yalnız aynı şeritteki aşamalara bakıyordu; kişinin sürüklediği, ızgaraya oturmayan konumları kapsamıyordu.
- Kişi bir hedefi kaynağının soluna sürüklemişse, ikisinin arasına konan yeni aşama yine ortaya gider ve ileri geçiş sola bakar. Düzeltilmedi; kişinin koyduğu yer oynatılmaz.
- Tanım değişip yeniden onaylanınca eski dosya depoda kalır (dosya adı özetten gelir). Aynı adla iki akış olunca hangisinin gösterileceği A1.5'in kuralıdır.
- **Depo klasörü imajda ve Helm'de yazılabilir bir yerde değil** (okuyarak, çalıştırmadan): varsayılan `./flows` `/app/flows` eder; Helm kök dosya sistemini salt okunur bağlıyor ve yalnız `/app/catalogs`, `/app/data`, `/app/logs`, `/tmp` yazılabilir. Dashboards'ın `./profiles`'ı da aynı durumda. Depo A1.5'te açılmadan önce çözülmeli ve imajın duman testiyle gösterilmeli.

Denenmedi: depo (dosyaya yazıp okuma: `FileProfileStore`'un kalıbı, ayrıca denenecek bir öneri yok; testleri yapımla gelir); kişinin sürükleyip sakladığı konumlar; gerçek bir akışta kesişmeler (A2.1); geri geçişlerin çok olduğu akış.

### 5.7 Superset'e derinleşme

Superset iki yoldan okuyabilir:

- **Doğrudan** (bugünkü, ADR 16): Superset veritabanını kendi hesabıyla okur; Truejoin'in kuralları o okumaları kapsamaz.
- **Truejoin üzerinden** (§3b'deki denemeden sonra önerilen): Superset Truejoin'e bir sürücüyle bağlanır ve her okuma grafiği açan kişinin adıyla gider. Satır kuralları, maskeler ve denetim kaydı grafikte de geçerlidir; maskesi olan çağıran da paneli açabilir; veritabanları arası birleştirme Superset'te de çalışır. Misafir jetonuna satır koşulu çevirmek gerekmez.

Akış ekranının paneli ikinci yolu kullanır:

1. Aşamanın bağlı olduğu dashboard tanımda yazar (`drill`).
2. Konsol dashboard'u bir iframe'de açar. CSP'ye yalnız `superset.url` kökeni `frame-src` olarak eklenir; ayar yoksa eklenmez.
3. Tıklanan aşama ve zaman aralığı dashboard'a bağlam olarak geçer.
4. Panelin başında okumanın hangi yoldan yapıldığı yazar.

Denenmedi: gömülü panelde kişinin kimliğinin Superset'e ve oradan Truejoin'e taşınması (A3.2), bağlamın filtreye geçişi, ve kimliğin anahtar tablosu olmadan taşınması (A3.1). Önbellek koruması (G25) olmadan bu yol açılmaz.

### 5.8 Katmanlar

| Katman | Yeni | Yeniden kullanılan |
|---|---|---|
| `domain/flows/` | `flow.py` (tanım, onay özeti), `metrics.py`, `checks.py`, `messages.py`, `layout.py` | `dashboards/fingerprint.py`, `questions.py`, `seal.py` |
| `ports/` | `flow_store.py`, `flow_feed.py`, `flow_sql.py`; `dashboard_host.py`'ye `guest_token` | `table_profiler.py`, `scheduler.py`, `audit.py` |
| `application/flows/` | `service.py`, `metrics.py`, `feed.py`, `discovery.py`, `checker.py` | `dashboards/asking.py`, `linking.py`, `reconciliation.py` |
| `adapters/outbound/` | `flows/flow_files.py`, `flows/flow_store.py`, `flows/inproc_feed.py`, `sqlglot_flow.py` | `superset/client.py` (genişler), `db/profiler.py` |
| `adapters/inbound/` | `http/routes/flows.py`, `console/flows.js`, `cli/flows.py` | `console/ontology.js`'in çizim yardımcıları |

Bağımlılık kuralı aynı test tarafından denetlenir; `flows` ayrılmış veritabanı adı olur (`dashboards` gibi).

### 5.9 Kontroller

Her kontrol kaynağın yanıtladığı tek bir toplam sorgudur; sonuç dili dashboards ile aynı: `pass / info / warn / stop`. `stop` varken tanım onaylanmaz (adıyla kabul edilmedikçe).

A1.0 her tuzağın yanına onu yakalaması gereken kontrolü yazmıştı; o günden beri tanım biçimi değişti (tek izlenen nesne, yollar, dört sayma kuralı, bölüştürme). Bu yüzden A1.3'ten önce şu soru denendi: **bir tanım bugün hangi tuzağa hâlâ düşebilir, ve düşünce ne söyler?**

```mermaid
flowchart LR
  T["tanım"] --> N["nesneler<br/>ve koşulları"] --> Y["yollar<br/>ve bağlar"] --> G["girişler"] --> Z["ziyaretler"] --> S["sayılar"]
  N -.- c1["has_objects<br/>excluded, unclaimed<br/>units"]
  Y -.- c2["routes_reach<br/>link_fans<br/>nobodys, log_orphans"]
  G -.- c3["order_holds<br/>undated<br/>clock_shift"]
  Z -.- c4["stages_cover<br/>small_groups"]
```

**Deneme** (`spike/checks/`, kural 11): `hand.yaml` elle çıkarılıp denemeden önce commit edildi (`29733df`); `trial.py` her kontrolü tanımdan tek toplam sorgu olarak yazdı (DuckDB), yanlış tanımların yanlış sayılarını ise ürünün kendi üreticisinden aldı.

| Koşu | Sonuç | Kanıt |
|---|---|---|
| İlk | 77'nin 73'ü; **4'ü tutmadı** | `evidence/checks-trial-first-run.txt` |
| Düzeltilmiş el sayılarıyla | 79'un 79'u | `evidence/checks-trial.txt` |

Tutmayan dördü de aynı şeydi ve hata eldeydi, sorguda değil: `unclaimed`'ı yalnız birkaç nesnenin paylaştığı tablo için elle saymış, tek nesneli tabloları atlamıştım. Düzeltme `hand.yaml`'da tarihiyle yazılı.

**Kontroller ve ne dedikleri** (eşikler benim seçimim; politika, ölçüm değil):

| Kontrol | Baktığı | Ne der |
|---|---|---|
| `has_objects` | sayılan nesne var mı; her aşamaya hiç giren oldu mu | nesne yok: stop. Hiç girilmemiş aşama: warn |
| `stages_cover` | sayılan ama hiçbir aşamada durmayan nesne; `snapshots`'ta birden çok aşamada duran | hiçbirinde: warn. Birden çoğunda: stop |
| `order_holds` | kural 3'ün düşürdüğü girişlerin payı, aşama başına | var: info. Beşte bir: warn. Yarı: stop |
| `link_fans` | bir kayıttan birden çok kayda giden bağ | info. Bir ölçünün yolundaysa ve pay kolonu yoksa: warn |
| `lines_name_one` (A1T sonunda eklendi) | bir ara tablo satırının, yolun vardığı nesnenin sayılan kayıtlarından birden çoğunu, anahtarı olmayan kolonlarla adlandırması | birden çok: stop |
| `routes_reach` | sayılan ama hiçbir yola çıkmayan belge; yalnız sayılmayana varan belge | yola çıkmayan: warn. Sayılmayana varan: info |
| `log_orphans` | nesnesi silinmiş günlük satırı | info |
| `nobodys` | bir ölçünün kimseye yazılmayan payı (sahibin istediği rapor) | var: info. Beşte bir: warn |
| `excluded`, `unclaimed` | her koşulun dışarıda bıraktığı satır; hiçbir nesnenin sahiplenmediği satır | hep info: kişinin gözüne koyar |
| `undated` | tarihi hiçbir yerden bulunamayan giriş ya da belge | var: info. Beşte bir: warn |
| `units` | bir ölçünün altında birden çok birim (para birimi) | stop |
| `small_groups` | `flows.min_group`'un altında kalan aşama | info |
| `clock_shift` | yerel günü kayıtlı günden farklı giriş (sabit dakika farkıyla) | var: info. Beşte bir: warn |

`conserved` (giriş − çıkış = stok farkı) **kontrol olmaktan çıktı:** üç sayı da aynı ziyaretlerden okunuyor, eşitlik kendiliğinden tutar ve hiçbir yanlışı yakalayamaz. Üreticinin bir özellik testi olarak kalır. `stages_cover` da eski anlamıyla (stokların toplamı = sayılan) kendiliğinden tutuyordu; yeni anlamı yukarıdaki.

**Olduğu gibi tanımlarda** hiçbir kontrol warn ya da stop demiyor; info diyenler gerçek şeyler: P008'in geri tarihli teslim alması (8 onayın 1'i), P006'nın gece yarısı girişleri (43 girişin 2'si), silinmiş fırsatın iki günlük satırı, iptal edilmiş siparişin dört belgesi.

**Bir yanlış ekilince:**

| Ekilen yanlış | Yanlış sayı | Söyleyen |
|---|---|---|
| Teslimatın doğrudan yolu yazılmamış (`skipped_stage`) | Haziran teslimi 3 (doğrusu 4) | `routes_reach`: 1 teslimat hiçbir yola çıkmıyor: warn |
| Satırların pay kolonu yazılmamış | faturalanan 1500 + 1500 (doğrusu 1000 + 2000) | `link_fans`: warn |
| Aşamalar yanlış sırada | | `order_holds`: 7 girişin 5'i düşüyor: stop |
| İlk tarihi olmayan nesne | | `stages_cover`: warn |
| `snapshots`'ta kapsanmayan durum | | `stages_cover`: warn |
| Günlük değeri yanlış yazılmış | aşama hep boş | `has_objects`: warn |
| Hiçbir şeyin tutmadığı koşul | | `has_objects`: stop |
| Sayılmayan siparişe giden pay | 5400'ün 2000'i yok | `nobodys`: warn |
| Vadesi silinmiş fatura | | `undated`: 3'ün 2'si: warn |
| İki para birimi | | `units`: stop |
| Sipariş koşulu dar yazılmış (`cancelled_order_forgotten`) | Mayıs siparişi 1 (doğrusu 2) | `has_objects`: `cancelled`'a hiç giren yok: warn. **Elle öngörmemiştim; koşu buldu.** `excluded` de 6'nın 1'ini gösteriyor |

**On üç tuzağın bugünkü yeri:**

| Yeri | Tuzaklar |
|---|---|
| Üreticide olamaz (doğru tanımdan doğru sayı; A1.2'nin testleri) | `partial_delivery`, `backdated_record`, `empty_date`, `consolidated_invoice` (pay kolonu yazılıysa; yazılı değilse `link_fans` warn der), `reopened_opportunity`, `deleted_record`, `status_of_today` (7) |
| Bir kontrol warn diyor | `skipped_stage`, `cancelled_order_forgotten` (2) |
| Yalnız info ile görünüyor | `day_shift` (`clock_shift`), `return` (`unclaimed`: 17 satırın 2'si sahipsiz) (2) |
| **Hiçbir şey göstermiyor** | `cancelled_after_shipping`, `draft_payment` (2) |

Son ikisi aynı yanlıştır: **yazılmamış bir koşul.** Yapım bir şey daha gösterdi: `cancelled_after_shipping`'te yanlış tanım doğrusundan **daha temiz** görünüyor. İptal edilmiş sipariş sayılınca belgeleri de bir yere varıyor ve `routes_reach` info'dan pass'e düşüyor; hiçbir kontrol daha fazlasını söylemiyor. İptal edilmiş sipariş ya da taslak ödeme sayılır, nesne bütünüyle bir sonraki aşamaya geçer, her şey toplanır ve gösterecek bir koşul da yoktur. Bunu hiçbir toplam yakalayamaz; yeri keşfin sorusudur ("`state`'in hangi değerleri sayılır?", A5.5, ADR 17). Elle yazılmış bir tanımda bu soruyu kimse sormaz; ekran ve belge bunu adıyla söylemeli.

Yapımın gösterdiği sınırlar: `clock_shift` yalnız gün tutan kolonlarda eksi farkla yanıltır (müşteri dünyasında −60 dakikada 48 girişin 21'i "kaymış" çıkıyor; yeri A0.4); `routes_reach`'in info'su silinmiş bir kaydı adlandıran ya da yolu ortada kopan belgeyi de kapsar; sorulamayan (sorgusu hata veren) kontrol stop sayılır ve hatanın metni rapora girmez (satır değeri taşıyabilir).

Denenmedi: DuckDB dışındaki lehçeler; `clock_shift`'te yaz saati (sabit fark; saat dilimi alanı A0.4'te); eşiklerin gerçek veride ne kadar gürültü yaptığı (dünyalar çok küçük: tek bir satır yüzde 12 ediyor); birden çok ölçü ve birden çok yolda `nobodys` (denemede eski bölme kodu, tek yollu faturada).

### 5.10 Güvenlik

- İfadeler izinli listeden geçer; değer SQL metnine yazılmaz.
- Her akış okuması ve her abonelik bir denetim olayıdır: kim, hangi akış, hangi tablolar, kaç nesne; SQL asla.
- Kişisel etiketli kolon aşama, kırılım ya da kart alanı olamaz (ADR 16 madde 7'nin uzantısı).
- Üretimde: `flows` açıkken kimlik doğrulama kapalıysa sunucu açılmaz; `superset.url` `https` değilse derinleşme kapalıdır.

#### A1.5'ten önce denenenler (2026-12-22)

Sayılar ilk kez dışarıya açılıyor. Bir okumanın yolu:

```mermaid
flowchart LR
  C["çağıran"] --> R["rota<br/>kimlik, yetki,<br/>satır kuralı varsa ret"]
  R --> S["servis"]
  S --> D["depo<br/>onaylı tanım"]
  S --> K["katalog<br/>parmak izi hâlâ tutuyor mu"]
  S --> Q["kaynak veritabanı<br/>ölçü başına bir toplam sorgu"]
  S --> M["küçük grup:<br/>sayı verilmez"]
  S --> A["denetim olayı<br/>adlar ve sayılar"]
```

**1. Depo klasörü.** İmaj ve Helm süreci `/app`'te, root olmayan bir kullanıcıyla, salt okunur kökte çalıştırıyor; yalnız `/app/catalogs`, `/app/data`, `/app/logs` ve `/tmp` yazılabilir. Burada imaj kurulamıyor (taban imajlar çekilemiyor), o yüzden aynı dosya sistemi elle kuruldu (`spike/service/readonly_root.sh`: ayrı bir bağlama alanında salt okunur kök, yazılabilir `data`, kullanıcı 1000) ve ürünün kendi deposu içinde çalıştırıldı:

| Klasör | Sonuç (`evidence/service-readonly-root.txt`) |
|---|---|
| `./flows` (A1.4'ün varsayılanı) | saklanamadı: "Read-only file system" |
| `./profiles` (dashboards'ın bugünkü varsayılanı) | saklanamadı: aynı hata |
| `./data/flows`, `./data/profiles` | saklandı ve onaylı olarak geri okundu |

Karar: `settings.flows.storage_path` varsayılanı `./data/flows` olur (henüz hiçbir kurulum eskisine yazmadı). Bu bir benzetimdir, imajın kendisi değil: gerçek kanıt, imajın duman testine eklenecek adımdır (salt okunur kökte bir akış onaylanır ve sayıları okunur; CI'da koşar). **Dashboards'ın `./profiles`'ı aynı durumda ve bu PR'da değiştirilmedi:** varsayılanı değiştirmek, profillerini bugün oraya yazmış kurulumların onları bulamaması demek; sahibin kararı.

**2. Küçük grubun sayısını vermemek onu gizlemiyor.** Müşteri dünyasının sayıları ürünün üreticisinden alındı, eşiğin (3) altındakiler çıkarıldı ve gösterilenlerden geri hesaplanmaya çalışıldı (`spike/service/masking.py`, `evidence/service-masking.txt`): gizlenen 7 aşama stokunun **5'i geri çıktı** (baştan beri giren eksi çıkan: 12 − 10 = 2), tek başına gizlenen bir aşama da sayılan toplamdan kalanlar çıkarılarak (12 − 9 = 3). Geçişler de aynı yoldan sızdırır; bunu kapatmak ikincil gizleme ister ve o bir araştırma alanıdır.

Sonuç: küçük grubu göstermemek **bir gösterim kuralıdır, koruma değildir** ve öyle yazılmalıdır. Koruma yetkidir: akışı yalnız, akışın okuduğu her tabloyu satır kuralı ve maske olmadan okuyabilen çağıran görür. ADR 18'in sonuçlarına bu cümle eklendi.

**3. Aynı adla iki onaylı akış.** Dosya adı özetten geldiği için tanım değişip yeniden onaylanınca eskisi depoda kalıyor. Kural: bir ad tek bir onaylı tanımı gösterir. Onay, aynı adlı öteki kayıtları depodan kaldırır (denetim olayı hangi özetin yerine geçtiğini söyler); elle kopyalanmış bir dosya yüzünden yine iki tane varsa en yenisi geçerlidir. Bu bir denemenin sonucu değil, seçimdir (benim; sahibi değiştirebilir).

**4. Rota daraltıldı.** `metrics` tek bir pencere (`from`, `to`) için sayı verir; `grain` (pencereyi kovalara bölmek) bu görevde yok. Her kova kaynağa ölçü başına bir sorgu daha demek ve kaynağa binen yük hiç ölçülmedi (G3); kovalar A2.4'te, yükün ölçümüyle gelir.

Denenmedi: imajın kendisi (CI'da duman testi gösterecek); bir okumanın kaynağa bindirdiği yük (bir okuma on kadar toplam sorgu); aynı anda çok okuma.

#### Maskeleme ve akışlar (faz A1 sonu, bulgu S1; 2026-12-23)

Bulgu: maskeleme açıkken akışlar, hiçbir maskeli kolonu okumasalar bile, maskeden muaf olmayan herkese (yönetici anahtarı dahil) kapalıydı; ret çağıran bazındaydı. Sahibin sözü: "akışı oluştururken maskelemeyi hariç tut." Bu iki türlü okunabiliyor (maskeleme akışlarda sayılmasın; ya da akış maskeli kolonları dışarıda bıraksın), o yüzden ikisi de, bugünkü durum ve bir dördüncüsü ölçüldü. Eşikler denemeden önce yazıldı (`ecb8f86`, `spike/masking/THRESHOLDS.md`).

| Kural | Ne yapar | E1 sızıntı | E2 karışmazlık | E3 bayatlama | E4 kullanılabilirlik | E5 kapalı düşme |
|---|---|---|---|---|---|---|
| R0 | bugünkü: maskelenen çağıran her akıştan reddedilir | tuttu | tuttu | tuttu | **tutmadı** | tuttu |
| R1 | maskeleme akışlarda hiç sayılmaz | **tutmadı** | **tutmadı** | **tutmadı** | tuttu | **tutmadı** |
| R2 | okurken, akış ve çağıran başına: akışın okuduğu bir kolon bu çağıran için maskeliyse ret | tuttu | tuttu | tuttu | tuttu | tuttu |
| R3 | onaylarken: maskeli kolon okuyan akış onaylanmaz; okurken bakılmaz | tuttu | tuttu | **tutmadı** | tuttu | **tutmadı** |

Kanıt: `evidence/masking-trial.txt` (`.venv/bin/python docs/plans/flows/spike/masking/trial.py`; sayılar ürünün kendi servisinden, en küçük grup 5).

- **R1 maskeyi korumuyor.** Tutarı maskeli 60 siparişin **57'sinin tutarı kuruşu kuruşuna** geri çıkarıldı: pencerenin sonu her gün bir gün kaydırılıp aşamanın tutarından bir önceki çıkarılınca. Küçük grup gizleme açıktı; yalnız ilk üç günü kapattı. ADR 18'in "gizleme gösterimdir, koruma değildir" sözünün ölçülmüş hali.
- **R3 tek başına bayatlar.** Onaydan sonra katalog bir kolonu maskeli diye etiketlerse akış sunulmaya devam ediyor; etiketi olmayan kaynakta da sunuyor. Ayrıca fazla kapatıyor: tutarı görmeye yetkili `finance` rolü ve muaf `auditor` da tutarlı akışı alamıyor (akış hiç onaylanamadığı için).
- **R2 hepsini tuttu.** Maskeli kolon okumayan akış herkese açık (S1 kapanır); tutarı okuyan akış, tutarı maskeli olana kapalı, tutarı görebilen role açık.
- **Karışmazlık ilk koşuda bir şey göstermiyordu** (`evidence/masking-trial-first-run.txt`): en küçük grup 5 iken bu küçük dünyanın bütün tutarları zaten gizli, yani değişen bir sayı görülemezdi. Aynı soru hiçbir şey gizlenmeden (en küçük grup 1) yeniden soruldu: tutarlı akışın 3 penceresinin 3'ü değişti, maskeli kolon okumayan iki akışın hiçbiri değişmedi. Üreticinin "okunan kolonlar" listesine (`touched`) bu yüzden güveniliyor.

```mermaid
flowchart TD
  I[Akış okuma isteği: çağıran, akış, veritabanı] --> S{Satır kuralı var mı?}
  S -- evet --> X[403, denetim izine yazılır]
  S -- hayır --> M{Çağıran maskeleniyor mu?}
  M -- hayır --> O[Sunulur]
  M -- evet --> E{Kaynağın etiketi var mı?<br/>onaylı katalog}
  E -- hayır --> X
  E -- evet --> K{Akışın okuduğu kolonlardan biri<br/>bu çağıranın rolleri için maskeli mi?}
  K -- evet --> X
  K -- hayır --> O
```

Yapılacak olan R2, ve onaylayana bir bildirim: akış, rolsüz bir çağıran için maskeli kolon okuyorsa `flow check` ve `flow certify` bunu söyler (durdurmaz: tutarı görebilenler için akış meşrudur). Sahibin sözünün güvenli okuması budur: akış maskeli bir şey okumuyorsa maskeleme onu kapatmaz; okuyorsa yalnız o kolonu göremeyenlere kapanır.

**Yapımdan sonra (`18bbe3f`, kanıt `evidence/masking-build.txt`).** On eşiğin onu da gerçek uygulama üzerinden tuttu (`create_app`, `AuthManager`, denetim izi): tablo üç çağıran × üç akış için liste, bakış ve sayılarda aynı; 30 pencere sonunda maskelenen çağırana hep 403; katalog HTTP üzerinden onaylanınca bir sonraki okuma yeniden başlatma olmadan 403; çalışırken eklenen veritabanı kendi etiketleriyle yargılanıyor. Koşullar tek tek kör edildi (çağıran bazlı ret geri gelince 17, maske sayılmayınca 14, etiketlerin kopyası tutulunca 3, liste süzülmeyince 12 test düştü). Kendi denemem: 40 sipariş, beş çağıran, pencere gün gün kaydırılarak: tutarı maskeli üç çağıran (rolsüz okur, `clerk`, rolsüz yönetici) 41 isteğin 41'inde 403 aldı; sonradan etiketlenen `stock_picking.date_done` rolsüz okura iki akışı kapattı, tutarı ve tarihi görebilen rollere kapatmadı.

Yapımın gösterdiği: liste, maskelenen çağıran için her akışın okuduğunu bilmek zorunda; bunun kendisi ucuz (100 akışta 5,8 ms), pahalı olan ilk derleme (100 akışta başlangıçtan sonraki ilk liste 20 sn'yi geçiyor, muaf çağıran için de: bu kuralın değil, derlemenin bedeli).

**R1 yapılmadı ve sahibi açıkça istemeden yapılmayacak**: maskelenen değerleri, verisi maskelenen kişilerin aleyhine açığa çıkarıyor.

Denenmedi: dashboards (aynı çağıran bazlı reddi kullanıyor; ayrı karar); maskeli bir kolonun **eşleştirme anahtarı** olduğu akış dışında bir yol (akış onu okuduğu için R2'de zaten ret); ret mesajından öğrenilen (akışın maskeli bir kolon okuduğu: kolon adı zaten tanımda görünüyor); gerçek motorlar (kural SQL üretmiyor).

### 5.11 İnce ayarlar: sektöre ve firmaya göre (öneri; yedi ayar denendi, A1T.0)

Sahibinin gerekliliği (G28): sayma kuralları sektöre ya da firmaya göre ayarlanabilmeli. Bugün üç katman var ve yalnız ilki kullanıcının: akışın tanımı (dosya, yeniden onayla değişir), iki ayar (`flows.min_group`, `flows.storage_path`) ve kodda sabit duran sayma kuralları ile denetim eşikleri.

Önerilen yapı:

```mermaid
flowchart LR
  V["varsayılanlar<br/>(bugünkü kurallar)"] --> S["sektör ön ayarı<br/>(adlandırılmış, dosya)"]
  S --> F["firmanın ön ayarı<br/>(kendi klasöründe)"]
  F --> T["tanımdaki rules<br/>(akışa özel)"]
  T --> C["çözülmüş kurallar<br/>onayın özetinde"]
  C --> Q["sayı sorguları<br/>ve denetimler"]
```

İlkeler:

1. **Ayar tanımın parçasıdır.** Çözülmüş kurallar onayın özetine girer; kural değişince akış yeniden onaylanır. Hiçbir ayar, onaylı bir akışın sayılarını kendiliğinden değiştirmez (ADR 13 ve ADR 18'in kapısı).
2. **Ön ayar bir kısayoldur, bağ değil.** Tanım `preset: <ad>` der ve üstüne yazabilir; onay, ön ayarın adını ve o andaki çözülmüş değerleri saklar. Ön ayar dosyası sonradan değişirse onaylı akış eski değerleriyle kalır, `flow check` farkı söyler.
3. **Her ayarın kapalı bir değer kümesi var.** Serbest ifade ya da kod yok (izinli listenin dersi). Her değerin iki dünyada elle hesaplanmış sayıları ve onu tutan bir testi olur; sayısı elle çıkarılmamış bir değer eklenmez.
4. **Varsayılan bugünkü davranıştır.** `rules` yazmayan tanım bugünkü sayıları verir; iki dünyanın `expected.yaml`'ı değişmez.
5. **Görünür.** `GET /flows/{ad}` ve ekran, yürürlükteki kuralları ve hangi ön ayardan geldiklerini gösterir: aynı adlı iki sayı farklı kurallarla hesaplanmışsa bu okunabilmeli.
6. **Denetim eşikleri kurulumun ayarıdır** (`settings.flows.checks.*`), sayıların anlamını değiştirmedikleri için özetin dışında.

İlk aday ayarlar (her biri bugüne kadar varsayılanla alınmış bir karar):

| Ayar | Değerler (ilk yazılan bugünkü) | Kim ister |
|---|---|---|
| Tarihli aşamaya hangi belgeyle girilir | ilk / son | üretim ve lojistik: teslim son sevkiyatla biter |
| Paylaşılan belge | satırın payıyla / eşit / bölmeden | danışmanlık, proje işleri |
| Geri tarihli giriş | düşer / veri sırasıyla kalır | kayıtları sonradan giren firmalar |
| Yalnız gün tutan vade | günün başı / günün sonu | tahsilat |
| Vade toleransı | 0 gün / N gün | sektörün ödeme alışkanlığı |
| Zaten durulan aşamaya giriş | sayılmaz / sayılır | her kayıtta günlük satırı yazan ürünler |
| Süre | geçen zaman / takvim günü / iş günü (firmanın takvimi) | iş günü: sonraya; takvim ister |
| Denetim eşikleri | beşte bir uyarı, yarı dur | kurulum |

#### Deneme (A1T.0, 2026-12-23)

Eşikler, el sayıları ve elle yazılmış üç ön ayar denemeden önce işlendi (`0952d4b`: `spike/tuning/THRESHOLDS.md`, `hand.yaml`, `presets/`). Deneme (`spike/tuning/trial.py`, çıktı `evidence/tuning-trial.txt`) her değeri, **ürünün kendi derlediği sorgunun adı verilen tek bir adımını** değiştirerek kurdu ve varsayılandan farklı çıkan sayıların kümesini elle yazılanla birebir karşılaştırdı (tedarikte 87, müşteride 96 sayı; fazladan değişen ya da eksik kalan tek sayı "tutmadı" olurdu).

| Ayar = değer | El sayıları | En az bir sayıyı değiştiriyor | Değişen adım |
|---|---|---|---|
| `entry = last` | tuttu (tedarikte 11 sayı) | evet | `firsts` |
| `backdated = kept` | tuttu (tedarikte 8) | evet | `kept` |
| `re_entry = counted` | tuttu (müşteride 4) | evet, eklenen bir satırla | `entries` |
| `days = calendar` | tuttu (tedarikte 1, müşteride 6) | evet | `moves` |
| `due_day = end` | tuttu (tedarikte 1) | evet, değiştirilen bir satırla | `limits` |
| `grace_days = 2`, `5` | tuttu (2, 2 ve 1) | evet | `limits` |
| `shared = equal` | tuttu | evet, eklenen bir satırla (iki lead ayrı durunca) | `documents` |
| `shared = undivided` | tuttu (müşteride 2) | evet | `documents` |

- **Varsayılan bugünkü sayıları veriyor**, ve `rules` yazmayan tanımın özeti bugünkü özet: onaylı akışlar onaylı kalır.
- **Biçim tuttu**: üç ön ayar (üretim, perakende, hizmet) çözülünce her ayarın kapalı kümesinden tek değeri var; bilinmeyen ayar ve küme dışı değer (`-1`, `"2"`, `true`, boş) reddediliyor; sıra varsayılan → sektör → firma → tanım; aynı çözülmüş kurallar ön ayardan da gelse tanımdan da gelse aynı özeti, farklı kurallar farklı özeti veriyor.
- **Ön ayarın değerleri bir arada** (ilk koşudan sonra eklendi): üç ön ayar iki dünyada, tek tek değerlerin el sayılarının birleşimini verdi (üretim tedarikte 21 sayı). Birleşim beklentisi, bu dünyalarda ayarların farklı siparişlere ve farklı sayılara dokunmasına dayanıyor; **aynı kayda iki ayarın birden dokunduğu durum denenmedi**.
- **İlk koşu** (`evidence/tuning-trial-first-run.txt`) iki yerde durdu ve ikisi de denemenin kendi hatasıydı, el sayılarının değil: eşik dosyası takvim günü için `timed` adımını söylüyordu, o adım yalnız MySQL sorgusunda var (PostgreSQL ortancayı son SELECT'te alıyor), değişiklik ikisinde de olan `moves`'a taşındı; özet denemesinde bir yazım hatası vardı. El sayılarına dokunulmadı.

Denemenin gösterdikleri, öneriyi değiştirenler:

- **`shared = undivided` bilinen yanlış toplamı seçilebilir yapar**: ortak faturanın tamamı her lead'e yazılır, aşamaların toplamı faturaların toplamını aşar (müşteride 4500 yerine 7500: `expected.yaml`'ın "consolidated_invoice" tuzağının verdiği sayı). İlk sürüme **önerilmiyor**.
- **`re_entry = counted`, faz sonu incelemesinin 7. bulgusunu ayar olarak geri getirir** (aynı aşamaya yeniden giriş, `open > open` geçişi, bölünen bekleme). İsteyen bir sektör örneği yok; ilk sürüme **önerilmiyor**.
- **`backdated = kept` altında `order_holds` denetimi anlamını yitirir** (düşen giriş kalmaz); yapımda denetim bu ayarı bilmeli.
- Takvim günü veritabanının saatinde alınır; saat dilimi taşıyan kolon denenmedi.

Denenmedi: `days: business` (firmanın takvimi gerekir); denetim eşikleri (sayı değiştirmez); T-SQL ve Oracle metinleri (deneme PostgreSQL ve MySQL metnini DuckDB'de koşuyor) ve gerçek motorlar; `entry = last` ile son belgenin daha ileri bir aşamadan **sonraya** düştüğü durum (kural 3 onu düşürür; dünyalarda yok); eşleştirme bağındaki pay kolonu (`material_of_production`): hiçbir ölçü ondan geçmiyor; ön ayar dosyası değişince onaylı akışın eski değerlerle kalması (depo gerekir, A1T.1).

**İlk sürümün ayarları: sahibi öneriyi onayladı (2026-12-23, "Onaylıyorum").** İçeride: `entry` (first, last), `backdated` (dropped, kept), `days` (elapsed, calendar), `due_day` (start, end), `grace_days` (0 ila 365), `shared` (by_line, equal). Dışarıda: `shared = undivided`, `re_entry = counted`, `days = business` (takvimle birlikte, sonra), denetim eşikleri (A1T.2'de kurulum ayarı olarak).

#### Yapım (A1T.1, 2026-12-23)

Altı ayar yapıldı (`26b15df`, kanıt `evidence/tuning-build.txt`). Dokuz eşiğin dokuzu tuttu:

- Kural yazmayan akışların sayıları, özetleri ve ürettikleri 372 sorgu (altı akış, dört lehçe, sayılar ve denetimler) bayt bayt aynı.
- Denemenin el sayıları bu kez tanımdaki `rules` bloğundan ve ürünün üreticisinden çıktı: iki dünyada, dört lehçenin metninde, tedarik ayrıca gerçek PostgreSQL 16'da. Kendi koşum da (her değer tanım dosyasına yazılıp okunarak) 15 durumun 15'inde el sayılarını verdi.
- **Denemenin denemediği, aynı kayda iki ayarın dokunması**, koddan önce elle çıkarılıp ayrı işlendi (`686c9fd`, `spike/tuning/together.yaml`) ve yapım ilk koşuda hepsini verdi. Dosyaya sonradan dokunulmadı. Kendi elle çıkardığım altı durum (gün sonu ve tolerans birlikte, tedarikte) da tuttu.
- Dışarıda bırakılan değerler, bilinmeyen ayar ve yanlış tür, ayarın adı ve izinli değerleriyle reddediliyor.
- Hiçbir ayar akışa yeni kolon okutmuyor (`touched` aynı); maskeleme kuralı etkilenmiyor.
- 50.000 kayıtta hiçbir değer varsayılanın iki katını aşmadı (en kötüsü 1,02 kat; `backdated: kept` daha hızlı).

Yapımın gösterdikleri:

- **`entry: last` geçmişi değiştirir**: temmuz tarihli ikinci bir sevkiyat, haziranın teslim sayısını siler.
- **`shared: equal` her adımda böler**, sonda bir kez değil: iki faturanın ödemesi, faturalardan biri iki siparişinse, o ikisine çeyrek verir.
- **Eşleştirme bağında `equal` satırların kendisine böler** (`material_of_production`'da siparişlere değil hareketlere).
- `backdated: kept` altında `order_holds` geriye giden girişleri sayar ve bilgi olarak söyler, durdurmaz.
- Ön ayar adı tanımda yazılabiliyor ama ürünün içinde ön ayar kaynağı henüz yok: ön ayar adı veren tanım, A1T.2 gelene kadar onaylanamaz.

Denenmedi: gerçek MySQL, SQL Server ve Oracle (üçünün metni DuckDB'de okundu); saat dilimi taşıyan kolonlar; bir aşamada çok belgesi olan büyük veride `entry: last`'in süresi.

#### Ön ayarlar, denetim eşikleri, kaynak (A1T.2 denemesi, 2026-12-23)

Beklenenler ve uydurma ön ayar dosyaları denemeden önce işlendi (`2a05f46`: `spike/presets/THRESHOLDS.md`, `hand.yaml`, `packaged/`, `firm/`). Deneme (`spike/presets/trial.py`, çıktı `evidence/presets-trial.txt`) biçimi küçük bir çözücüyle kurdu; kuralların kapalı kümeleri, akışın çözülmesi, özet ve denetimlerin dedikleri ürünün kendisinden (A1T.1).

| Eşik | Ne | Sonuç |
|---|---|---|
| P1 | On tanım: çözülmüş kurallar, her ayarın kaynağı, reddedilenler | tuttu (10'da 10) |
| P2 | İki klasörün listesi: 5 kullanılabilir, 9 reddedilen dosya nedeniyle, alt klasöre bakılmıyor | tuttu |
| P3 | Özet: ön ayardan gelen ile elle yazılan aynı; ad ve kaynak özete girmiyor; kuralsız tanım bugünkü | tuttu |
| P4 | Ad olmayan yedi ad (`../acme`, `acme.yaml`, `alt/gizli`, boş, 65 harf, büyük harf, boşluklu) hiçbir dosya açtırmıyor | tuttu |
| P5 | Denetimlerin dedikleri 19 pay ve eşik çiftinde; geçersiz eşik çiftleri | tuttu |
| P6 | Tedarikte `approved`: 8 girişin 1'i düşüyor; 0,2'de bilgi, 0,1'de uyarı, durdurma eşiği 0,125'e inince durdurma; öteki 37 sonuç değişmiyor | tuttu |

```mermaid
flowchart LR
  V[Varsayılanlar] --> S[Paketteki ön ayar<br/>örn. production]
  S --> F[Firmanın ön ayarı<br/>extends: production]
  F --> T[Tanımın rules bloğu]
  T --> C[Çözülmüş altı kural<br/>+ her birinin kaynağı]
  C --> O[Onay: kurallar özete girer;<br/>ön ayarın adı ve kaynaklar girmez]
```

Biçimin kararları, denemenin tuttuğu haliyle:

- Ön ayar dosyası dört anahtar taşır: `preset` (dosya adıyla aynı), `title`, `extends` (tek bir ön ayar), `rules`. Başkası reddedilir.
- **Firma, paketteki bir adı alamaz**; paketteki ön ayarı `extends` ile temel alır. Bir ad tek bir şeyi söyler.
- Kaynak, o değeri söyleyen **son** katmandır: tanım ön ayarın söylediğini yinelerse kaynak tanımdır.
- **Ad yola çevrilmez**: klasörler listelenir, tanımdaki ad bulunan adlarla karşılaştırılır.
- Bozuk bir dosya ötekileri düşürmez; nedeniyle listelenir ve adını veren tanım o nedenle reddedilir.
- Eşikler: `0 < warn_share ≤ stop_share ≤ 1`; eşiğe eşit pay eşiği geçmiş sayılır (bugünkü davranış).

Denemenin gösterdiği bir kusur (yapımda düzeltilecek): halkadaki ikinci dosyaya "öyle bir ön ayar yok" dendi, çünkü ilki çoktan düşmüştü. İkisine de halkada oldukları söylenmeli.

**Pakete konacak sektör ön ayarlarının içeriği bir denemeyle kanıtlanamaz**: hangi sektörün hangi değeri istediği alan bilgisidir. Üç ön ayar (`production`, `retail`, `services`) "başlangıç noktası" diye konur, belgede öyle anlatılır ve değerleri sahibindedir.

Denenmedi: konsol (A2); imajın salt okunur kökünde firmanın klasörü; eşiklerin konsoldan değişmesi (ayar altyapısı var, bu ayarlar yok); çalışırken klasöre dosya eklenmesi.

**Sahibin kararı (2026-12-23): "Ön ayarlar örnek olarak şu anlık dursun."** Üç ön ayar (`production`, `retail`, `services`) pakette örnek, başlangıç noktası olarak duruyor; değerleri sonra değişebilir.

**Yapımdan sonra (`ddfbfa5`, kanıt `evidence/presets-build.txt`).** Dokuz eşiğin dokuzu tuttu; denemenin el beklentileri bu kez ürünün kendisinden çıktı (liste, on tanım, özetler, ad olmayan adlar, 19 derecelendirme, tedarikte `approved`). Halkadaki her dosyaya halkada olduğu söyleniyor. Kendi denemem (firmanın klasöründe pakete dayanan iki katlı zincir, üçlü halka, alınmış ad, klasörün dışına çıkan bağlantı, aralık dışı değer): çözülen kurallar, her birinin kaynağı ve özet elle yazdığımla aynı; `truejoin flow presets` kaynaktan çalışınca 5 kullanılabilir ve 6 reddedilen dosyayı nedenleriyle listeledi.

Yapımın gösterdikleri:

- Ön ayarlar her denetimde, onayda ve listede yeniden okunuyor, hiçbir şey önbelleğe alınmıyor: düzeltilen dosyayı bir sonraki `flow check` görüyor. 500 dosyada liste 115 ms.
- **Klasörün içinde kalan bağlantı izleniyor, dışına çıkan reddediliyor**: Kubernetes her ConfigMap dosyasını bağlantı olarak bağladığı için hepsini reddetmek o kurulumda her dosyayı reddetmek olurdu.
- Eşiklerin ikisi de adı yazılarak değişiyor (yükseltmek bir denetimi gevşetir); konsolun "veriyi açığa çıkarabilir" sözü bu ayarlar için doğru olmadığından "ya da bir denetimi gevşetebilir" eklendi.
- Kaynaklar özetin dışında, tanımın da dışında tutuluyor: bir tanım kendi kaynağını iddia edemez. Bu değişiklikten önce kurallarla onaylanmış bir akış için kaynak "tutulmadı" deniyor, tahmin edilmiyor.
- Denemenin betiği (`spike/presets/trial.py`) artık bu kodda çalışmıyor: değiştirdiği sabitler (`WARN_FROM`, `STOP_FROM`) kalktı. Çıktısı `097f4bd`'ye ait ve duruyor.

Denenmedi: imaj (duman testine bir kontrol eklendi, 34 oldu; sonucu CI gösterir); ayar sayfası tarayıcıda; gerçek bir ConfigMap bağlaması; büyük-küçük harf ayırmayan dosya sistemi.

#### Onaylayan hangi kurallarla onayladığını görmeli (faz A1T sonu, güvenlik denetimi, 2026-12-23)

Eşikler denemeden önce işlendi (`a51ddcc`, `spike/certify-rules/THRESHOLDS.md`), deneme sonra koşuldu (`61ec847`, `spike/certify-rules/trial.py`, çıktı `evidence/certify-rules-trial.txt`).

| Aday | Ne yapar | Sonuç |
|---|---|---|
| M0 | Bugünkü: `certify` kuralları yazmaz, `kept` iken `order_holds` durdurmaz | iki dünyada da girişlerinin %100'ü geri giden aşaması olan tanım durdurulmadı |
| M1 | `certify` saklamadan önce kuralları, kaynaklarını ve farkı yazar; neyle geçtiği kaydedilir | denemesiz: onaylayanın görmediği kural onaylanmış sayılamaz |
| M2 | `order_holds`, `kept` iken de paya göre derecelenir | tuttu: yanlış sıra durdu, iki dünyanın akışları yeni durdurma almadı |

**Karar: M1 ve M2.** M2, A1T.1'de yapılanı **sıkılaştırır**: orada `kept` altında `order_holds` yalnız bilgi veriyordu; artık bir aşamaya girişlerin yarısı ya da fazlası daha ileri bir aşamadan sonra geliyorsa tanım, `backdated` ne derse desin, `--accept order_holds` ister. Yukarıdaki "durdurmaz" sözü o günün yapımını anlatır.

**Yapımdan sonra (`199321e`, kanıt `evidence/certify-rules-build.txt`).** `certify` ön ayarları bir kez okur ve yazdığını onaylar. Sayılar, sorgu metinleri ve özetler değişmedi. Denemenin koşmadığı `retail` ve `services` de bu kez üründe koşuldu: iki dünyanın akışları üç ön ayarla da `--accept` istemeden onaylandı.

#### `equal`, kaydın bir sonrakini kendisinin adlandırdığı bağda (A1T faz sonu, 2026-12-23)

**Deneme** (`spike/equal-match/THRESHOLDS.md`, el sayıları `hand.yaml`, çıktı `evidence/equal-match-trial.txt`). İncelemenin bulgusu: ödeme siparişi bir numarayla adlandırıyor ve numarayı üç sipariş taşıyorsa `equal` bölmüyordu, 950'nin 2750'si gösteriliyordu. Aday G1 (adlandırılan farklı kayıtlara eşit böl; yarım boş anahtarlı satırlar tek pay) altı örnekte, dört lehçede ve gerçek PostgreSQL 16'da elle bulunan sayıları verdi. G2 (bölme, yalnız uyar) seçilmedi.

**Yapım** (`50b8242`, kanıt `evidence/equal-match-build.txt`). El sayıları ürünün kendi üreticisinden, dört lehçede ve PostgreSQL 16.16'da çıktı. `by_line` değişmedi: bölünmez, `link_fans` uyarır. `equal` demeyen ya da böyle bir bağı olmayan 412 derlemenin 7.380 cümlesi bayt bayt aynı, hiçbir özet değişmedi; ötekilerin tutarları yeniden onaysız değişir. 50.000 ödeme ve 150.000 siparişte tutar `by_line`'ın 1,09 katı sürüyor (en kötüsü PostgreSQL'de `nobodys`: 2,03 kat).

Açık kalan (`spike/equal-match/not_unique.py`): `through.to` tekil olmayan bir kolonu adlandırınca her kayıt satırın bütün payını alıyor, iki ayarda da, ve hiçbir denetim söylemiyor. Bir sonraki başlıkta kapandı.

#### SQL sunucu açılırken yazılsın mı (2026-12-25)

Sunucu yeniden başlayınca (ya da konsoldan bir ayar değişince) akışların SQL'i ilk istekte yeniden yazılır ve ekran bir kez yavaş açılır. Denenen: bunu, kimse sormadan, arka planda yazmak. Eşikler: `spike/warm-start/THRESHOLDS.md`; çıktı: `evidence/warm-start-trial.txt`.

| Yol | Tutmayan |
|---|---|
| Kurulum sürerken başla | S3: sunucu daha geç hazır oluyor (3,2 / 2,7 sn) |
| Hazır olduktan sonra başla | S2: hemen gelen ilk liste iki kat bekliyor (2,4 / 1,2 sn) |
| Önce bütün akışların aşama görünümü | S2, S4, S5: istekle yarışıyor |
| **Ve akışlardan bir şey soran varken bekle** | S4, iki koşunun birinde |

Son yolda:

| | Bugün | Arka planda yazılınca |
|---|---|---|
| Yeniden başlatılmış sunucuda ekranın ilk açılışı (S9, üç koşu) | 2,04 1,67 1,43 sn | **0,72 0,55 0,64 sn** |
| Isınınca ilk liste (S1) | 1,02–1,29 sn | 0,10–0,15 sn |
| Sunucu hazır der demez sorulan ilk liste (S2, ortanca) | 1,07 ve 1,18 sn | 1,09 ve 1,43 sn |
| Farklı cevap (S6) | | 8'de 0 |

- **S4 tutmadı sayılır:** elli aşamalı elli akış varken (13–18 sn arka plan işi) `/health` en çok bir koşuda 0,23, ötekinde 0,37 sn bekledi; eşik 0,25. Bugün tek bir akışın ilk bakışı aynı kurulumda 0,22–0,23 sn bekletiyor. Dört akışta iş 1,4–1,6 sn sürer.
- Bozuk bir akış dosyası ötekileri durdurmadı (S7); yazarken durdurulan sunucu 0,2 sn geç kapandı (S8).

**Yapıldı (sahibin onayı 2026-12-25):** son yol. İş kuşağındır, onunla durur; kaynağa hiçbir şey sormaz. Çıktı: `evidence/warm-start-build.txt`.

- İlk iki koşuda S5 **tutmadı** (4,65 / 2,14 ve 4,44 / 2,34 sn): yapılan iş denemedekinden biraz erken başlıyor, kayıtlı dosyaları istekle aynı anda ikinci kez çözümlüyordu. Bir dosyayı aynı anda okuyan iki iş artık onu bir kez çözümlüyor; sonraki iki koşuda S5 tuttu (2,56 / 2,23 ve 2,33 / 2,32).
- S4 dört koşuda da tutmadı (0,26–0,34 sn; eşik 0,25). Yalnız "çok"ta ölçülür; sahibi bunu bilerek onayladı.
- Konsoldan ayar değişince yeni kuşak kendininkini yazar, eskisininki durur; iş sürerken onaylanan akış okunur. İkisi testle tutulur (`tests/flows/test_written_ahead.py`).

Yine ilk soruda yazılır: geçmişin (`/history`) ifadeleri.

#### Bir satırın iki kaydı adlandırması (A1T faz sonu, 2026-12-23)

**Deneme** (`spike/line-names-several/THRESHOLDS.md`, çıktı `evidence/line-names-several-trial.txt`). İki aday vardı: U1, sayılara dokunmadan böyle bir tanımı durduran bir kontrol; U2, satırın payını adlandırdığı kayıtlara bölmek. **U1 seçildi**: U2 `by_line` akışlarının cümlelerini değiştirir ve kılavuzda olmayan bir bölme kuralı getirirdi; koşulmadı.

**Yapım** (`48c1df8`, kanıt `evidence/line-names-several-build.txt`). Kontrolün adı `lines_name_one`: `link_fans`'tan ayrı, çünkü durdurma adıyla kabul edilir ve ikisi başka şey sorar. Önceki 7.608 cümlenin hiçbiri ve hiçbir özet değişmedi; iki dünyanın kontrol sonuçları aynı (hiçbir bağları kaydı anahtarı dışında bir şeyle adlandırmıyor, kontrol orada sorulmuyor). 150.000 sipariş ve satırda DuckDB'de 0,1, PostgreSQL'de 0,6 saniyenin altında.

**Yapımdan sonra düzeltildi** (`e1167a2`; el durumları `spike/line-names-several/hand.yaml`). Kontrol önce bağın iki ucunu da soruyor ve sayılmayan kayıtları da sayıyordu. Ölçülünce ikisi de doğru sayıları durduruyor çıktı: yolun **ayrıldığı** uçta (iki ödemenin paylaştığı numara) her ödeme kendi tutarıyla gidiyor, 300'ün 300'ü veriliyor; iptal edilip aynı numarayla yeniden açılan siparişte de 900'ün 900'ü. Artık yalnız yolun **vardığı** uç soruluyor ve yalnız sayılan kayıtlar sayılıyor.

İlk öneri metni (denemeden önce): bu bir öneriydi ve o gün hiçbiri denenmemişti: ne `rules` bloğunun biçimi, ne ön ayarın çözülmesi, ne de değerlerin sayıları. Kural 11 gereği önce denenir (TODO A1T): her ayarın her değeri için iki dünyada elle çıkarılmış sayılar, tanımdan kurulan sorguyla karşılaştırılır; ancak tutanlar yapılır. Hangi ayarların ilk sürüme gireceği denemenin sonucuyla sahibine gelir.

#### Akışın günü hangi saatte başlar (A0.4 denemesi, 2026-12-25)

Bugün gün ve ay veritabanının saatinindir; saati UTC tutan bir veritabanında İstanbul'un günü 03.00'te başlar. Aynı kayıtlar bir kez işin saatiyle, bir kez UTC ile yazıldı ve PostgreSQL 16'da okundu; doğru yol ikisinden aynı sayıları çıkarır. Eşikler: `spike/time-zone/THRESHOLDS.md`; çıktı: `evidence/time-zone-trial.txt`.

| Farklı satır (iki dilim, dört saat kaydırması; eksik ve fazla satır ayrı sayılır) | tedarik (2.984) | müşteri (4.180) | saatle günün karıştığı dünya (2.376) |
|---|---|---|---|
| Bugün | 304 | 129 | 1.957 |
| **S** bağlantının dilimi, `timestamp` | 304 | 129 | 1.957 |
| **S** bağlantının dilimi, `timestamptz` | 0 | 0 | 0 |
| **W** yalnız pencerenin uçları | 16 | 0 | 1.741 |
| **M** her an okunurken çevrilir | **0** | **0** | **0** |
| **N** M gibi, gece yarısı çevrilmez | 4 | 0 | 0 |

(`timestamp` satırları her değeri çevrilmiş kaynağındır, U1. S iki tipte ayrı davrandığı için iki satırdır.)

- **M eşiği tuttu:** U1 ve Z'de fark 0. Süre 50.000 kayıtta bugünkünün 1,06 ve 0,96 katı (eşik 1,25).
- **W en ucuzu ve yanlışı:** ilk koşuda neredeyse doğru göründü, çünkü iki dünyada saatli bir an ile yalnız günü bilinen bir tarih aynı güne düşmüyordu. Üçüncü dünya ilk ölçümden sonra bunun için eklendi. Yaz saati geçişinde de süreyi bir saat eksik verir.
- **M'nin tutmadığı yer:** saatli bir kolonda yalnız gün bilinen değerler çevrilmeden, gece yarısı olarak duruyorsa (U2) 4 satır farklı (Berlin). Veriden ayırt edilemez: UTC'nin gece yarısında gerçekten olmuş bir iş de aynı görünür. N bunu tersine çevirir, o da 4 satır.
- **Etkisi mesaiye bağlı:** dünyaların kendi saatlerinde (çoğu 08.00–10.00) İstanbul'da iki dünyada hiç fark yok, üçüncüde 18 satır. Fark akşam ve gece işlenen kayıtlardadır.

**Yapıldı (sahibin onayı 2026-12-25):** aşağıdaki öneri. Sayılar koddan önce elle çıkarıldı (`spike/time-zone/hand.yaml`) ve ilk koşuda tuttu; DuckDB'de ve PostgreSQL 16'da testle tutulur. T2 tuttu: saat söylemeyen tanımın SQL'i ve özeti aynı. T3 yapılmış kodda 1,05, 1,12 ve 0,99 kat (`evidence/time-zone-build.txt`). Kolonun türünü (`timestamp`, `timestamptz`, `date`) her okumada veritabanı söyler; metin tutan tarih kolonu reddedilir.

Öneri: M, tanımda söylenen iki bilgiyle: işin günü (`Europe/Istanbul`) ve dilim taşımayan kolonların saati (`UTC`). Sayıları değiştirdiği için veritabanı ayarında değil **tanımdadır**: özete girer, onaylayana söylenir, söylenmeyince hiçbir şey değişmez.

```mermaid
flowchart LR
  A["kolon: 21.30, UTC"] --> B["_moment: 00.30, İstanbul"]
  B --> C["gün kuralları, süre, gecikme"]
  P["pencere: işin saatiyle"] --> C
  D["DATE kolonu"] -->|çevrilmez| C
```

Denenmedi: MySQL, Oracle, SQL Server. Bunlarda dilim adları ve işlevleri farklıdır, Oracle'ın `DATE`'i saat de taşır. Bu yüzden ilk yapımda PostgreSQL dışındakiler ayarı reddeder. Yaz saati biterken iki kez yaşanan saat de denenmedi.

## 6. Gereklilikler (varsayımların dışında)

İsteğin kendisinde olmayan ama onsuz çalışmayacak olanlar. "Kanıt" sütunu §2 ya da §3'e işaret eder.

| # | Gereklilik | Neden | Ne yapılır |
|---|---|---|---|
| G1 | **Geçişin kaydı.** Geçmişi olmayan veriden akış çıkmaz | Üç geliştirme şeması da (iki dünya ve demo) yalnız bugünkü durumu ve tek tarihi tutuyor | Dört tür (§5.2); `snapshots` için Truejoin'in kendi kaydı, saklama süresi ayarıyla |
| G2 | **Belgeler arası bağ keşfi** | Keşif bugün tek olgu tablosu ve onun satırlarını buluyor | Yeni soru türü; bölünen ve birleşen belgeler (kısmi sevkiyat, toplu fatura) için çoka çok bağ |
| G3 | **Kaynağa yük sınırı.** Canlı değer, üretim veritabanında tekrarlanan sorgu demek | Kural 9: toplam kaynakta | Aralık alt sınırı, sorgu süre sınırı, eşzamanlılık sınırı; izlenen tarih kolonunda dizin yoksa uyarı. CDC (`wal_level=logical`, çoğaltma yetkisi) "DBA adımı yok" kararına aykırı: yalnız portun arkasında, sonra |
| G4 | **Veritabanları arası bağ ve kimlik eşlemesi** | `JoinEdge` tek kaynaklı | Tanımda `source` alanı; iki kaynağın aynı nesneyi nasıl adlandırdığı sorulur; birleştirme DuckDB'de dilimle (A6) |
| G5 | **Saat ve saat dilimi** | Kaynakların saatleri farklı olabilir; profilde saat dilimi alanı yok (dashboards F1.5b açık) | Kaynak başına saat dilimi; `clock_shift` kontrolü; ekranda verinin anı |
| G6 | **Satır kuralı olan çağıran.** Önceden hesaplanmış ortak toplam, kuralı olan birine gösterilemez | `unrestricted()` bugün reddediyor | Varsayılan: reddet. Sonrası sahibin kararı (§9) |
| G7 | **Küçük grup eşiği** | Tek nesnelik bir aşama ya da jeton bir kişiyi gösterebilir | `flows.min_group`; altındaki sayı "eşiğin altında" diye gösterilir |
| G8 | **Superset tarafında kurulum** | Gömme varsayılan olarak kapalı (§4) | `EMBEDDED_SUPERSET`, izinli köken, jeton sırrı, jeton verebilen en dar rol (F1.9'daki gibi tek tek çıkarılarak ölçülür), `https` |
| G9 | **Konsol CSP'sine `frame-src`** | iframe engelleniyor (§3) | Yalnız yapılandırılmış Superset kökeni; test bunu sabitler |
| G10 | **Ters vekilde akış ucu** | `proxy_buffering on`, okuma zaman aşımı 60 sn | nginx örneğine ve Helm'e akış `location`'ı; 15 sn kalp atışı |
| G11 | **Kararlı yerleşim** | Yeniden yerleşim 48 düğümün 43'ünü oynattı | Konum tanımda saklanır; artımlı yerleştirme; yerleşim sunucuda |
| G12 | **Zincirli test dünyaları ve ayrılmış dünyalar** | Var olanlarda akış yok; görülmüş şemalar yanıltmıştı (ADR 17) | En az iki geliştirme dünyası (tedarik, müşteri), elle hesaplanmış sayılar ve tuzaklarla; en az üç ayrılmış dünya, geliştiricinin okumadığı |
| G13 | **Uzun bağlantıda kimlik** | OIDC jetonu akış açıkken biter | Bitmeden önce yeniden bağlan (`freshToken()`); sunucu süresi dolan jetonda akışı kapatır |
| G14 | **Eşzamanlılık köprüsü** | DuckDB tek kilit arkasında eşzamansız değil (ADR 11) | Toplama zamanlayıcı iş parçacığında; akış ucu kilidi hiç tutmaz |
| G15 | **Geç ve SLA tanımı** | Veri neyin "geç" olduğunu söylemez | `late` kişiden gelir (`evidence: human`); yoksa renk yok |
| G16 | **Silinen ve geriye dönük değişen kayıtlar** | Tarih filigranıyla okuma bunları görmez | Her N yenilemede tam yeniden hesap; fark çıkarsa `snapshot` |
| G17 | **Paketleme** | Konsolun yeni dosyaları tekerleğe ve çevrimdışı imaja girmeli | `test_packaging`; bir kütüphane vendor edilirse `vendor/README.md` satırı, yenileme betiği, lisans dosyası |
| G18 | **Yalnız izin verici açık kaynak lisans** (sahibin kararı, 2026-12-22) | Proje Apache-2.0; `elkjs` EPL-2.0 OR GPL-3.0-or-later (açık kaynak, ama copyleft) | Pakete ve `vendor/` altına yalnız Apache-2.0, MIT, BSD ya da ISC lisanslı kod girer (yazı tipleri OFL). ELK ürüne girmez; denemede yalnız karşılaştırma ölçüsü olarak kaldı. Yedek dagre (MIT) |
| G19 | **İki dil ve kılavuz** | Depo kuralı | `tr.js`, `guide.js`, `docs/docs/flows.md`, README satırı ("deneysel"), `llms.txt`, CHANGELOG aynı PR'da |
| G20 | **Hareketi azalt ve klavye** | Animasyon tek anlatım yolu olamaz | §5.6 |
| G21 | **Yazma yeri** | Çalışma zamanı yalnız `/app/{catalogs,data,logs}` ve `/tmp`'ye yazar | `flows.storage_path` bunların altında; Helm'de kalıcı birim |
| G22 | **Yeniden başlatma** | Tek replika, `Recreate`: süreç ölünce akış kopar | İstemci yeniden bağlanır; `seq` süreçten bağımsız (yenileme anı) |
| G23 | **Tarayıcı mantığının sınanması** | Konsolda JavaScript testi yok; testler Python | Hesap sunucuda (yerleşim, jeton sayısı, delta); tarayıcıda yalnız çizim. Çizim için `spike/`daki headless düzeni bir duman testi olur |
| G24 | **Kişinin kimliğinin Superset'ten Truejoin'e taşınması** | Denemede bir anahtar tablosu vardı; üründe olamaz | İki yol, ikisi de denenmedi: aynı kimlik sağlayıcının jetonunu geçirmek, ya da güvenilen bir Superset hesabının adı verilen kişi adına sormasına izin vermek (yeni bir yetki; ADR ister). A3.1 |
| G25 | **Superset'te önbellek koruması** | Varsayılan ayarla ikinci kullanıcı birincinin satırlarını aldı (§3b) | `CACHE_IMPERSONATION` ve bağlantıda `impersonate_user` birlikte. Truejoin yayından önce ikisini de sınar, tutmuyorsa yayınlamaz. A3.4 |
| G26 | **Sürücü ayrı bir dağıtım** | İki ürün aynı Python ortamına kurulamıyor (§3b) | `truejoin`'i içe aktarmayan, SQLAlchemy 1.4 ile çalışan küçük paket; Superset'in ortamına kurulur; Apache-2.0. A3.3 |
| G27 | **Superset için motor tanımı ve kolon tipleri** | Zaman dilimi ve tarih işlevleri motora özgü SQL ister; `/olap/query` cevabı tip taşımıyor. İkisi de denenmedi | Sürücüyle birlikte bir motor tanımı; cevapta kolon tipleri. A3.3 |
| G28 | **Sektöre ve firmaya göre ince ayar** (sahibi, 2026-12-22) | Sayma kuralları ve denetim eşikleri kodda sabit: "ilk belge", "günün başı", "beşte bir uyarır" gibi her seçim tek bir varsayılan. Sektörler ayrışıyor (üretimde teslim son sevkiyatla, perakendede ilkiyle biter; vade toleransı firmadan firmaya değişir) | Ayar akışın **tanımına** yazılır ve onayın özetine girer; sektör için adlandırılmış ön ayarlar, firma için kendi ön ayarı; her ayarın kapalı bir değer kümesi ve elle hesaplanmış sayıları olur (§5.11). Varsayılanlar bugünkü sayıları değiştirmez |

## 7. Riskler

| Risk | Etki | Önlem |
|---|---|---|
| Zincir keşfi görülmemiş şemada tutmaz (dashboard keşfinde tutmadı) | Çok soru, yanlış akış | Önce elle yazılmış tanımla hat (A1); eşik önce; ayrılmış dünyalar; kanıtlanamayan sorulur |
| Canlı sorgular üretim veritabanını yorar | Kaynakta yavaşlama | G3; varsayılan aralık uzun; ölçüm A4.0'da |
| Animasyon yanlış anlam taşır (jeton = sipariş sanılır) | Yanlış karar | Lejantta `k`; sayı her zaman yanında |
| Derinleşmede yönetişim farkı gözden kaçar | Kuralın dışında okuma | G8; maskeli çağırana kapalı; ekranda yazılı |
| Kapsam büyür (aksiyon, simülasyon, harita) | Bitmeyen iş | §1 kapsam dışı; her biri ayrı ADR |
| Superset'in gömme davranışı sürümle değişir | Derinleşme bozulur | Gerçek Superset testi (dashboards F1.9 düzeni); sürüm sabit |

## 8. Sahibin kararına bırakılanlar

Veriden ya da denemeden çözülemeyenler. **Sahibi 2026-12-22'de tablodaki varsayılanların hepsini onayladı;** ADR 18 bu onayla kabul edildi (`docs/docs/adr/0018-flows-from-a-certified-definition.md`). Ölçüm gelince yeniden açılabilecekler ADR'de yazılı. Hâlâ açık olan tek seçim kimliğin Superset'ten Truejoin'e hangi yolla taşınacağıdır: iki yol denenecek ve kanıtıyla gelinecek (A3.1).

| Karar | Varsayılan | Neden karar |
|---|---|---|
| Satır kuralı olan çağıran akışı görebilir mi | Hayır (dashboard rotalarıyla aynı) | Görebilmesi kural kümesi başına ayrı hesap ister; bedeli ölçülmedi |
| `snapshots` kaydı neyi tutar | Yalnız sayıları | Nesne kimliklerini tutmak geçişi tam verir ama Truejoin'i veri saklayan yapar |
| `flows.min_group` | 5 | Ölçüm değil, politika |
| Kare eşiği hangi makinede ölçülür | Sahibin dizüstü bilgisayarı | Buradaki sayılar GPU'suz konteynerden |
| İzometrik görünüm | Yok | Tasarım; işlevi değiştirmez |
| Ayrılmış dünyaları kim yazar | Geliştiricinin okumadığı bir ajan (dashboards `unseen/` düzeni) | Bağımsızlık |
| Akışın adı (kod, komut, ekran) | `flows` / "Akışlar" | Ad |
| Superset hangi yoldan okur | Akış panelinde Truejoin üzerinden; ADR 16'nın doğrudan yolu olduğu gibi kalır | README "BI aracı değildir" diyor. Superset'i kurulumun parçası yapmak ve her okumayı Truejoin'den geçirmek ürünün sözünü değiştirir |

## 9. Bu analizin sınırları

- §3'teki süreler tek bir ortamdan; kare süresi yazılım çizimiyle ölçüldü. Yerleşim karşılaştırması altı rastgele çizgede yapıldı, gerçek bir akışta değil.
- Akış tanımı hiçbir veride denenmedi: geliştirme dünyalarında zincirli bir şema yok. §5.2'deki dört tür tasarımdır, ölçüm değil.
- Superset'te gömmeyi çalıştırmadım; §4'ün o kısmı belgelere dayanır. Çalıştırılan, Superset'in Truejoin üzerinden okuması (§3b); onun göstermedikleri orada yazılı.
- Yük (G3) hiç ölçülmedi.
- Süre tahminleri (`TODO.md`) tek kişi, tam zaman varsayımıyla tahmindir.
- Dış araştırma raporu bu belgeden sonra geldi. Ondan §4'e iki not alındı. Üç yerde bu plan rapordan ayrılır ve nedeni ölçümdür: rapor konsolun ön yüzünü doğrulayamadan React Flow, yedek olarak Cytoscape önerdi (konsol build'siz ve Cytoscape CSP'yi ihlal ediyor, §3); ELK'yı tarayıcıda önerdi (yerleşim sunucuda, §3 madde 3); nesne başına olay kaydını takma kimlikle önerdi (varsayılan yalnız sayılar, §8). Rapor Truejoin'de bir PostgreSQL üst veri deposu varsaydı; yok, konsolun depoları dosya.
