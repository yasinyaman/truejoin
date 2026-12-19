# Otomatik keşif → profil → Superset dashboard: geliştirme analizi (v2)

2026-12-19, Truejoin `5751343`. Yanındakiler: `TODO.md` (iş listesi), `spike/` (çalışan referans).

**v2'de değişen:** Hedef artık belirli bir ERP değil. Hedef **herhangi bir ilişkisel şema, en az elle müdahaleyle**. Odoo 19 ve ERPNext 15 ürünün parçası değil; sistemi sınayan iki gerçekçi şema. Profil elle yazılan bir dosya değil, **keşfin onaylanıp saklanan çıktısı**.

**Nasıl okunmalı:** "Ölçüldü" gerçek kurulumda denendi. "Karar" öneridir. "Doğrulanmadı" koda dökülmeden önce denenmeli.

## 1. Amaç ve ölçüt

Bir veritabanına bağlan, işlem tablolarını bul, onaylı tanımlarla Superset dashboard'u üret.

Akış: **keşif** (kural + veri + model önerir) → **kontrol** (gerçek veride) → **tek onay** → **profil saklanır** → **yayın**. Aynı şema tekrar görüldüğünde keşif atlanır, profil yeniden kullanılır.

Başarı ölçütü iki sayıdır ve ikisi birlikte raporlanır:

- **Doğruluk:** dashboard sayıları hakem raporla tutuyor mu
- **Müdahale sayısı:** bunun için insandan kaç karar istendi

Hedef (karar, ölçümden önce yazıldı): işlem tablosu başına **1 onay + en çok 3 soru**, sıfır DBA adımı.

### Kapsam dışı (şimdilik)

Superset eklentisi/yaması, Truejoin'in Superset'e veri kaynağı olması, ERP'ye özel hazır profil dağıtmak, modelin serbest SQL yazması.

## 2. Ölçülenler

### 2.1 Yayın hattı çalışıyor

Aynı 6 grafikli dashboard iki şemada açıldı; metrikler, grafikler ve düzen aynı, yalnız veri tanımı farklı.

| | Odoo 19 / PostgreSQL | ERPNext 15 / MariaDB |
|---|---|---|
| Dashboard: ciro, sipariş | 27.660,50 / 19 | 373.000 / 6 |
| Hakem (ürünün kendi raporu) | 27.660,50 / 19 | 373.000 |
| Filtresiz, kur çevirmeden toplam | 34.870,50 (%26 fazla) | 398.752 (%7 fazla) |
| Tablo / bildirilmiş FK | 540 / 1.879 | 707 / **0** |
| Kolon açıklaması | %84 | 15.433'te 20 |

### 2.2 View'sız mod çalışıyor (yeni)

Dataset'in SQL'i Superset'te saklandığında (sanal dataset) veritabanında hiçbir şey oluşturmadan aynı sayılar çıktı (27.660,50 / 19), ikinci yayında kopya oluşmadı. DBA adımı gerekmiyor. Bedeli: Superset'in veritabanı kullanıcısı ilgili taban tabloları okuyabilmeli.

### 2.3 Adlara bakmadan işlem tablosu bulma (yeni, ilk deneme)

Yalnız biçime bakan puanlama: sayısal kolon sayısı, tarih kolonu, başka tabloya işaret eden kolonlar, satır sayısı. Ürüne özgü hiçbir kelime yok.

| | Satırı olan tablo | İlk 8 aday |
|---|---|---|
| Odoo | 540'tan 158 | Yevmiye satırı, stok hareketi, fatura, fırsat, satın alma satırı, sipariş, satın alma, **sipariş satırı** |
| ERPNext | 707'den 97 | Satış faturası, **sipariş satırı**, satın alma, sipariş, alış faturası, stok defteri, fatura satırları |

İki şemada da ilk 8'in tamamı gerçek işlem tablosu. Ama **hangisinin önemli olduğunu** biçim söylemiyor; sıralama için veri hacmi ve kullanım gerekir. Demo verisi çok küçük olduğundan hacim sinyali burada sınanmadı.

Durum kolonları veriden çıkıyor: Odoo `state` (draft 4, sent 1, sale 19), ERPNext `docstatus` (0, 1, 2) ve `status`. Hangisinin "sayılacağını" veri **söylemiyor**; bu, insana sorulacak sorudur.

### 2.4 İki şemanın farkı: keşfin çözmesi gerekenler

| Konu | Odoo 19 | ERPNext 15 |
|---|---|---|
| Kesinleşmiş kayıt | `state = 'sale'` | `docstatus = 1` |
| Şirket para birimine çevirme | tutar **bölü** kur | hazır kolon (`base_…`) |
| Satır → başlık | tamsayı FK | `parent` + `parenttype`, FK yok |
| Görünen ad | JSONB, dile göre | düz metin |
| Kimlik | tamsayı | metin |
| Tarih | saat dilimsiz zaman damgası (kural olarak UTC) | yerel tarih |

## 3. Truejoin'de bulunanlar

> Düzeltme (v1'den): "kolon açıklamalarını okumuyor" yanlıştı; `CommentReader` okuyor.

| # | Bulgu | Durum |
|---|---|---|
| B1 | PostgreSQL'de salt-okunur kullanıcı PK ve FK göremiyor (`information_schema`) | Ölçüldü: FK 12 → 0 |
| B2 | Aynı sorgu bileşik anahtarda çapraz çarpım veriyor | Ölçüldü: 2 kolon → 4 satır |
| B3 | `_` ile başlayan kolon sunucu açılışını düşürüyor | Ölçüldü (ERPNext, 381 tablo). Komut satırını etkileyip etkilemediği **doğrulanmadı** |
| B4 | Boşluklu tablo adı satır okumada reddediliyor | Ölçüldü. Genel keşif taban tabloları okuyacağı için artık **önemli** |
| B5 | View'lar listelenmiyor | Kodda görüldü. View modu ikincil olduğundan ertelenebilir |
| B6 | Tablo izin listesi yok | Ölçüldü: 534 tabloda açılış ~28 sn, OpenAPI 7,8 MB |
| B7 | Truejoin veritabanı başına tek şema okur | Kodda görüldü |
| B8 | Metrik tek ifadenin tek toplamı; oran yok | Kodda görüldü |

B1+B2 düzeltmesi: `spike/pg_keys.sql` (salt-okunur kullanıcıyla denendi). Taban: `pytest` 4.305 geçti.

## 4. Superset 6.1.0 hakkında öğrenilenler (hepsi ölçüldü)

1. Yazma yolu `POST /api/v1/assets/import/`; sabit uuid kopyayı önler.
2. **Her yayında veritabanı şifresi gerekir.** Şifresiz yeniden yayın içe aktarmayı geçti ama grafik sorgusunu bozdu.
3. **Elle değişikliği uyarmadan ezer.** "Dışarıdan yönetiliyor" işareti konuyor ama API düzenlemesini engellemiyor; arayüz davranışı doğrulanmadı.
4. **Paketten çıkan grafik Superset'te artık olarak kalır.**
5. **Yarıda kalan içe aktarma veritabanı kaydı bırakır.**
6. **Aynı adla ikinci veritabanı kaydı 500 verir.** Veritabanı kimliği paketten bağımsız olmalı.
7. **CSRF jetonu yoksa 200 döner, hiçbir şey yazılmaz** (gövde HTML'dir).
8. sqlglot: Superset 28.10, Truejoin 30.x. Ayrı süreç şart.
9. MariaDB için Superset'te `mysqlclient` gerekir; meta veritabanı SQLite olmamalı; kurulumda `requirements/base.txt` sürümleri gerekir.

## 5. Tasarım

### 5.1 Kavramlar

| Kavram | Nedir | Nereden gelir |
|---|---|---|
| **Kalıp** | Şemadan bağımsız dashboard şablonu. İlki: `islem` (işlem tablosu: kimlik, tarih, ölçüler, boyutlar, durum) | Projeyle gelir |
| **Keşif** | Şemadan aday işlem tabloları, roller, join'ler, filtreler; her biri kanıtı ve güveniyle | Çalışma anında |
| **Profil** | Keşfin onaylanmış hali. Veritabanı adı içermez, **şema parmak iziyle** anahtarlanır | Keşif + onay; saklanır |
| **Kurulum** | Bir veritabanı + bir profil + kontrol sonuçları + yayın kaydı | Çalışma anında |

Alan kalıpları ("satış", "alacak") sonradan `islem` üzerine özelleşme olarak gelir.

### 5.2 Kanıt merdiveni: az müdahalenin yolu

Her öneri hangi basamaktan geldiğini taşır. Üst basamak varsa alt basamağa inilmez.

| # | Kaynak | Ne verir | Maliyet |
|---|---|---|---|
| 1 | Bildirilmiş şema: PK, FK, tür, açıklama | Join yolları, kolon anlamı | Yok |
| 2 | Veri profili: kardinalite, boşluk, dağılım, değer örtüşmesi | Durum kolonu adayı, boyut/ölçü ayrımı, bildirilmemiş ilişki | Sınırlı okuma |
| 3 | **Mutabakat:** satır toplamı başlık toplamını tutuyor mu | Kur yönü (çarp/böl denenir, tutan seçilir), eksik filtre, çoğalan join | Birkaç toplam sorgusu |
| 4 | Veritabanındaki view'lar ve sorgu geçmişi | Gerçekte kullanılan filtre ve ifadeler | Truejoin'de var: `catalog suggest` |
| 5 | Model | Ad, açıklama, belirsiz rollerde aday **seçimi** (numara seçer, SQL yazmaz) | Model çağrısı |
| 6 | İnsan | Yalnız üsttekilerin çözemediği | Müdahale sayılır |

Basamak 3 önemli: Odoo'daki "bölü kur" ile ERPNext'teki hazır kolon farkını soru sormadan çözebilir. **Doğrulanmadı:** Odoo demo verisinde kur hep 1; kurlu veride denenmeli.

Basamak 4: Odoo veritabanında 6 view var, ERPNext'te 0. Var olan yerde değerli, her yerde yok.

Otomatik **çözülemeyen** ve soru olarak kalan: "hangi durumlar sayılır?" Veri yalnız seçenekleri ve her birinin payını gösterir. Bu soru atlanırsa Odoo'da ciro %26 şişer.

### 5.3 Profil: saklanan ve yeniden kullanılan çıktı

```yaml
format: truejoin-profile/0
pattern: islem@0.1.0
fingerprint: sha256:…            # dokunduğu tablo+kolon+tür ailesi listesinden
status: certified                 # draft | certified
fact: {alias: l, table: sale_order_line}
joins:
  - {alias: s, table: sale_order, match: {id: l.order_id}, type: inner, source: fk}
filters:
  - {expr: "s.state = 'sale'", source: human, excluded_share: 0.21}
roles:
  tarih:  {expr: "CAST(s.date_order AS DATE)", source: data, confidence: 0.9}
  tutar:  {expr: "l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1)", source: reconciliation}
  boyut.urun: {expr: "COALESCE(t.name->>'tr_TR', t.name->>'en_US')", source: model}
questions_asked: 1
checks: {grain_unique: pass, header_matches_lines: pass}
```

Kurallar:

- **Parmak izi** profilin dokunduğu tablo, kolon ve tür ailelerinden hesaplanır; veritabanı adı ve satır içermez.
- **Yeniden kullanım:** yeni veritabanında parmak izi tutuyorsa profil **taslak** olarak uygulanır, kontroller yeniden koşar, tutarsa tek onay yeter. Hiç soru sorulmaz.
- **Şema değişirse** (kolon silindi, tür değişti) profil o kurulum için geçersiz olur; keşif yalnız değişen kısım için yeniden çalışır.
- **Dışa/içe aktarma** vardır; içe alınan profil her zaman taslaktır (ADR 13 kuralı).
- İfadeler kaynak veritabanının diliyle saklanır ve şu sınırda tutulur: yalnız bildirilen alias'ların kolonları; alt sorgu, toplam, pencere, tablo fonksiyonu yok.
- Profilde satır değeri saklanmaz. Filtrelerdeki sabitler (`'sale'`) durum kodudur; kişisel veri taşıyan kolondan sabit alınmaz.

Odoo ve ERPNext için elle yazdığım tanımlar (`spike/*.sql`) bu modelde **beklenen profil**dir: keşfin çıktısı bunlarla karşılaştırılır.

### 5.4 Kararlar

| # | Karar | Gerekçe | Bedeli |
|---|---|---|---|
| K1 | Kod Truejoin deposunda, Superset ayrı süreç | Katalog, kimlik, audit hazır; sqlglot çakışmaz | Depo büyür |
| K2 | **Varsayılan: sanal dataset** (DDL yok). View modu sıkılaştırma seçeneği | Sıfır DBA adımı; ölçüldü | Superset kullanıcısı ilgili taban tabloları okur |
| K3 | Superset'te **var olan veritabanı bağlantısı** yeniden kullanılır; yoksa oluşturulur | Şifre saklama ve ad çakışması sorununu kaldırır | Var olan bağlantıyla içe aktarma **doğrulanmadı** |
| K4 | Önce kural ve veri, sonra model, en son insan (5.2) | Aynı girdi aynı sonuç; müdahale ölçülebilir | Kural bakımı |
| K5 | Onay kapısı kalır: onaysız profil yayınlanmaz | "Az müdahale", "sıfır denetim" değildir | En az 1 insan adımı |
| K6 | Onaylanan profilin metrikleri kataloğa da **taslak ölçü** olarak yazılır | Dashboard ile MCP/soru-cevap aynı sayıyı verir | Katalog incelemesi büyür |
| K7 | Kişisel veri etiketli kolon boyut olamaz | Truejoin maskeleri Superset'te çalışmaz | Kişi bazlı kırılım yok |
| K8 | Kimlikler uuid5; veritabanı kimliği kalıptan bağımsız | Kopya ve çakışma önlenir (ölçüldü) | – |

Açıkça yazılması gereken sınır: Superset veriyi doğrudan okur. Truejoin'in satır kuralları, maskeleri ve **denetim kaydı dashboard okumalarını kapsamaz**.

### 5.5 Katmanlar

```
truejoin/
├── domain/dashboards/      pattern.py  profile.py  fingerprint.py  evidence.py
│                      checks.py  identity.py  plan.py
├── ports/             profile_store.py  dataset_sql.py  table_profiler.py
│                      dashboard_publisher.py
├── application/dashboards/ discovery.py  reconciliation.py  checker.py
│                      profiles.py (eşleştir, uygula, geçersiz kıl)  publishing.py
├── adapters/outbound/ packs/ (YAML deposu, data/patterns/*.yaml)
│                      sqlglot_dataset.py  db/profiler.py
│                      superset/ bundle.py (saf)  client.py (httpx)
└── adapters/inbound/cli/packs.py
tests/dashboards/ … fixtures/{odoo,erpnext}/ (şema + veri + beklenen profil + hakem sayılar)
```

### 5.6 Kontroller

| Kontrol | Ne arar | Sonuç |
|---|---|---|
| `grain_unique` | Join satır çoğaltmış mı | Durdurur |
| `header_matches_lines` | Satır toplamı = başlık toplamı | Fark > %0,5 durdurur |
| `excluded_share` | Her filtre neyi ne kadar dışladı | Onay ekranında gösterilir |
| `currency_mixed` | Çevrimsiz çok para birimi; farklı para birimli şirketlerin toplanması | Durdurur |
| `date_shift` | Saat dilimi günü kaydırıyor mu | Uyarı |
| `label_nulls`, `date_range` | Boş ad oranı, tarih aralığı | Uyarı |
| `published_matches` | Superset'teki sayı = Truejoin'in hesapladığı | Yayını başarısız sayar |

### 5.7 Güvenlik

- Şifre ve jeton zip'e, log'a, hataya, audit'e girmez.
- Profil ve kalıp YAML'ı **veridir**; içindeki SQL parçaları 5.3'teki sınırdan geçmeden çalışmaz. İçe alınan profil taslaktır.
- Keşif ve kontrol sorguları yalnız SELECT, süre sınırlı, tercihen replika üzerinde. Bunlar yönetici işlemidir; satır kuralına bağlı bir kullanıcı adına çalışmaz.
- Modele tablo/kolon adı ve etiket gider; satır değeri gitmez (mevcut `share_samples_with_cloud_llm` kuralı geçerli).
- Audit: `profile_certified`, `dashboard_published`. Ad, parmak izi; SQL ve değer yok.

### 5.7b Mutabakatın sınırı (F2.5'te ölçüldü)

Mutabakat (satırların başlığa toplanması) tutar kolonunu, satır türünü ve tutarsız satırları buluyor. **Kurun yönünü bulamıyor:** satır ve başlık aynı kurla çevrildiğinde yanlış yön de tutar. Yön için ya şirket para biriminde ayrı tutulan bir toplam gerekir ya da insan. Bu belgenin önceki bölümlerinde "mutabakat kur yönünü bulur" anlamına gelen ifadeler bu sınırla okunmalı.

### 5.8 DuckDB'nin yeri: kaynakta süz, az çek, orada birleştir

Truejoin'de DuckDB büyük bir OLAP deposu değildir. Amaçlanan kullanım: her kaynaktan yalnız sorgunun gerektirdiği satır ve kolonları (dilim) süzerek çekmek, farklı kaynaklardan gelenleri DuckDB'de birleştirmek, işi bitince bırakmak. Tabloyu bütünüyle yükleyip üstünde sorgu koşmak amaç değil.

Bu tasarımın dashboard işine etkisi:

| Parça | Nerede çalışır | DuckDB |
|---|---|---|
| Tek kaynaklı dashboard | Superset → kaynak veritabanı (profilin SELECT'i) | Yok |
| Kontroller (F1.5) | Kaynakta, tek satır dönen toplam sorguları | Yok |
| Keşif ve profilleme (F2) | Kaynakta: sayım, kardinalite, örnekleme | Yok |
| Çok kaynaklı profil (ileride) | Dilimler kaynaklardan, birleştirme DuckDB'de | Var, yalnız birleştirme için |

Kural: **dashboard kodu hiçbir tabloyu DuckDB'ye yüklemez.** Toplamı kaynak hesaplar; satır taşınmaz.

Çok kaynaklı dashboard ayrı bir iş: Superset tek veritabanı okuduğu için Truejoin'in sorgu yolunda olması gerekir (dilim + birleştirme). İlk sürümün kapsamı dışında.

Testlerdeki `DuckDbSpeaking` bununla karıştırılmamalı: o yalnız bir test çiftidir (birkaç satırlık dünyayı Docker'sız çalıştırmak için), ürün mimarisi değil.

## 6. Sistem testi şemaları

| Şema | Motor | Neyi sınar | Hakem | Eşleyici için |
|---|---|---|---|---|
| Odoo 19 | PostgreSQL | 540 tablo, JSONB adlar, ters kur, UTC tarih | `sale.report` | Görülmüş |
| ERPNext 15 | MariaDB | FK yok, boşluklu adlar, metin kimlik, `_` kolonlar | Sales Analytics | Görülmüş |
| `perakende` (depoda) | DuckDB/PostgreSQL | Türkçe adlar | Elle | Kısmen görülmüş |
| SQL Server örneği | SQL Server | Çok şemalı yapı, ODBC yolu | Seçilecek | **Ayrılmış** |
| Oracle örneği | Oracle | Büyük harfli adlar, thin sürücü | Seçilecek | **Ayrılmış** |

"Görülmüş" şemalar hattın doğruluğunu sınar; keşif başarısını **kanıtlamaz**, çünkü ilk kuralları onlara bakarak yazdım. Keşif, kurallar dondurulduktan sonra ayrılmış şemalarda ölçülür.

## 7. Riskler

| Risk | Olasılık | Önlem |
|---|---|---|
| Otomatik keşif yanlış ama emin sonuç verir | Yüksek | Mutabakat ve kontroller onayı durdurur; "emin değilim" ayrı sonuçtur |
| 3 soru yetmez, kullanıcı yorulur | Orta | Müdahale sayısı her testte raporlanır; aşılırsa tasarım gözden geçirilir |
| Hakemi olmayan şemada doğruluk bilinmez | Yüksek | Mutabakat tek iç hakemdir; başlık tablosu yoksa bu açıkça söylenir |
| Sanal dataset taban tabloları Superset'e açar | Kesin | Gereken GRANT listesi üretilir; view modu seçenek |
| Superset 7 içe aktarmayı değiştirir | Orta | Zip üretimi tek saf modül; sürüm başına gerçek test |
| Kapsam tek kişi için büyük | Yüksek | Faz 1 dar tutuldu; her fazın sonunda dur/devam kararı |

## 8. Bu analizin sınırları

- Veri küçük (24 ve 8 sipariş); hacme dayalı sıralama ve performans ölçülmedi.
- İşlem tablosu bulma tek denemedir ve yalnız iki görülmüş şemada yapıldı.
- ~~Kur yönünü mutabakatla bulma fikri denenmedi.~~ Denendi (F2.5): bulunamıyor; bkz. 5.7b.
- Superset'e yönetici hesabıyla yazıldı; yalnız 6.1.0 denendi.
- SQL Server ve Oracle'da hiçbir şey denenmedi.
- Gerçek bir kullanıcıyla hiçbir şey denenmedi.
