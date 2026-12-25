# TODO (v2): otomatik keşif → profil → Superset dashboard

Claude Code için iş listesi. Gerekçe ve ölçümler `ANALIZ.md`'de; önce onu okuyun. `spike/` çalışan referanstır, üretim kodu değildir.

**Hedef:** herhangi bir ilişkisel şema, en az elle müdahale. Odoo ve ERPNext hedef değil, sistem testi şemalarıdır.

## Çalışma kuralları

1. Depodaki `CLAUDE.md` geçerlidir ve buradakinden önce gelir.
2. Her görev bir dal ve bir PR. Sıra: düşen testi yaz → doğru nedenle düştüğünü gör → düzelt → tüm kontroller.
3. Kod, commit ve `docs/docs` İngilizce; kullanıcıya görünen metin İngilizce + Türkçe.
4. **Ürüne özgü kelime yok.** Keşif kodunda `sale`, `order`, `tab`, `odoo` gibi bir sabit geçemez; bir test bunu denetler (F2.0). Ürün bilgisi yalnız `tests/` altında durur.
5. Eşikler ölçümden önce yazılır ve commit'lenir. Test geçsin diye eşik veya kural gevşetilmez.
6. Ayrılmış şemalara bakarak kural ayarlanmaz.
7. Odoo/ERPNext kodu veya SQL'i kopyalanmaz.
8. **🛑 DUR** olan yerde kod yazmadan kullanıcıya sorulur; sormadan önce seçenekler denenir ve kanıtıyla gelinir.
9. **Dashboard kodu DuckDB'ye tablo yüklemez.** Toplam, sayım ve profilleme kaynakta hesaplanır (ANALIZ 5.8).

Her görevin sonunda:

```bash
uv run --frozen pytest                                   # taban: 4.305 geçti, 11 atlandı
uv run --frozen ruff check truejoin tests bench demo && uv run --frozen ruff format --check truejoin tests bench demo
uv run --frozen mypy truejoin
uv run --frozen pytest tests/fusion/architecture/test_dependency_rules.py -q
uv run --frozen mkdocs build --strict                    # docs değiştiyse
```

Boyut: **K** yarım gün, **O** 1–2 gün, **B** 3–5 gün. Tahmindir.

## Özet

| Faz | Sonuç | Kaba süre | Sonunda karar |
|---|---|---|---|
| 0 | Truejoin gerçekçi şemaları doğru okur | ~1 hafta | – |
| 1 | Elle yazılmış profilden dashboard (hat çalışıyor) | ~2,5 hafta | Sayılar hakemle tutuyor mu |
| 2 | Otomatik keşif taslak profil üretir | ~3 hafta | Müdahale hedefi tutuyor mu |
| 3 | Profil saklanır ve yeniden kullanılır | ~1,5 hafta | **İlk sürüm** |
| 4 | SQL Server, Oracle, hacim | ~2 hafta | Ayrılmış şemalarda ölçüm |
| 6 | İhtiyaçtan dashboard: menü, dönem karşılaştırması, serbest metin | ölçülmedi | Metin eşikleri tutuyor mu |
| 5 | Model yardımı, alan kalıpları | açık | – |

Süreler tek kişi, tam zaman varsayımıyla tahmindir. Faz 1 bitmeden Faz 2'ye geçilmez: hat çalışmadan keşfin çıktısı sınanamaz.

---

## Faz 0: Genel hatalar

Hepsi gerçekçi şemalarda bulundu; keşiften bağımsız değerli.

### [x] F0.1 PostgreSQL anahtarlarını `pg_constraint` ile oku (O) — bitti 2026-12-19
- **Dosya:** `truejoin/adapters/outbound/db/postgres.py` → `get_table_schema`
- **Sorun:** SELECT yetkili kullanıcı PK/FK göremiyor; bileşik FK çapraz çarpım veriyor.
- **Yap:** `pk_query` ve `fk_query` yerine `spike/pg_keys.sql`. Dönen kolon adları ve `fetch` sırası aynı kalsın.
- **Test** (`tests/warp/integration/test_postgres_adapter.py`): yalnız `GRANT SELECT` verilmiş rol; iki kolonlu anahtar tam 2 satır; başka şemaya giden FK'nin davranışı sabitlensin.
- **Sonuç:** düzeltmeden önce 2 test düştü, sonra geçti. Başka şemaya giden FK eskisi gibi **bildirilmiyor** (bilinçli: geçit tek şema okur). Docker'sız ortam için `WARP_POSTGRES_HOST` eklendi.

### [x] F0.2 `_` ile başlayan kolon (O) — bitti 2026-12-19
- **Önce ölç:** hata yalnız sunucu açılışında mı, komut satırında da mı? Sonucu `ANALIZ.md` B3'e yaz.
- **Dosya:** `truejoin/application/gateway/schema_discovery.py` (`create_model`)
- **Yap:** güvenli iç ad + gerçek adla `alias`; dışarıda her yerde gerçek ad. Tek tablonun modeli kurulamıyorsa sunucu düşmesin, tablo atlansın ve nedeni yazılsın.
- **Sonuç:** hata yalnız sunucu açılışındaydı (model yalnız REST route'ları için kuruluyor; komut satırı etkilenmiyordu). Düzeltmeden sonra gerçek ERPNext'te sunucu açıldı (702 tablo, 54 sn) ve `_user_tags` okundu. Ayrıntı: `GUNLUK.md`.

### [x] F0.3 Tablo izin listesi (O) — bitti 2026-12-19
- `options.included_tables` (ad veya kalıp), önce izin sonra `excluded_tables`. Veritabanı başına.
- **Sonuç:** REST, OLAP kaynağı ve katalog analizi aynı süzgeci kullanıyor (`domain/gateway/table_filter.py`). Odoo'da 6 tabloyla açılış 28 sn → 4 sn. Ayrıntı: `GUNLUK.md`.

### [x] F0.4a Veritabanının bildirdiği adlar: geçit katmanı (B) — bitti 2026-12-19
- Katı kuralı geçemeyen ad, yalnız veritabanının kendi kataloğu aynen o adı bildirdiyse tırnaklanır (ADR 15). PostgreSQL ve MySQL/MariaDB.
- **Sonuç:** gerçek ERPNext'te REST ve kullanıcının yazdığı SQL boşluklu tabloları okuyor; satır + başlık sorgusu 373.000 veriyor (hakemle aynı). Düşmanca adlı tabloyla (`…"; DROP TABLE …`) iki motorda da denendi. Ayrıntı: `GUNLUK.md`.

### [ ] F0.4b OLAP araçlarında boşluklu adlar (B) — ertelendi
- `describe_table`, `search_data`, `aggregate_data`, `list_metrics`, şema route'u adları DuckDB SQL'ine tırnaksız yazıyor (`application/olap/tools.py`, ~10 yer). Bugün temiz bir 4xx ile reddediyorlar.
- Keşif, profil ve yayın (Faz 1–3) bu araçlara ihtiyaç duymuyor; geçit ve SQL yolu yetiyor. Terim katmanı ve `answer_question` bu tablolar için ancak bundan sonra çalışır.

### [ ] F0.4c SQL Server ve Oracle'da bildirilen adlar (O) — Faz 4 ile
- Mekanizma ortak (`SafeQueryBuilder.report`), ama bu iki adaptör ad kaydetmiyor. Sürücüleri gerektirdiği için CI'da ya da Faz 4 ortamında yapılmalı.

---

## Faz 1: Hat — elle yazılmış profilden dashboard

Amaç keşif değil, **hattın doğruluğu**. Profilleri biz yazarız; bunlar Faz 2'de keşfin karşılaştırılacağı beklenen cevaplar olur.

### [x] F1.0 ADR 0016 (K) — kabul edildi ve yazıldı 2026-12-19
- `docs/docs/adr/0016-discovered-profiles-and-dashboards.md`. (0015 numarasını F0.4a'nın ADR'si aldı.)
- K1–K8, kanıt merdiveni, "satır kuralları, maskeler ve denetim kaydı dashboard okumalarını kapsamaz".

### [x] F1.1 Kalıp modeli ve `transactions` kalıbı (O) — bitti 2026-12-19
- `domain/dashboards/pattern.py`, `adapters/outbound/dashboards/pattern_files.py`, `…/patterns/transactions.yaml`.
- Roller sabit yuvalar: `row_id`, `document_id`, `date`, `measure_1..3`, `dimension_1..4`. (Planda `olcu[1..n]` gibi değişken sayılı roller vardı; şablon dili gerektirdiği için bırakıldı.)
- Dashboard: ölçü KPI'ları, belge sayısı, belge başına ortalama, zaman trendi, iki kırılım, iki "öne çıkan" tablosu; tarih ve boyut filtreleri.
- Yüklenirken reddedilenler testli (20 durum): tanımsız rol/metrik, yanlış tür, döngülü oran, sığmayan satır, bilinmeyen biçim.
- **Ertelendi:** Superset `native_filter_configuration` denemesi F1.6'ya taşındı (filtreler kalıpta yalnız rol listesi).

### [x] F1.2 Profil modeli (O) — bitti 2026-12-19
- `domain/dashboards/profile.py`, `adapters/outbound/dashboards/profile_files.py`.
- Onay bir **tanımın** onayıdır: tablolar, join'ler, koşullar, ifadeler. Bunlar değişince profil kendiliğinden taslağa döner; başlık, gerekçe ve kanıt değişince dönmez.
- Dosyaya yazılıp geri okununca aynı profil; elle düzenlenen onaylı dosya taslak olur.
- **Sonraya kalan:** şema parmak izi F3.1'de (şema bilgisi gerektiriyor); ifadelerin SQL denetimi F1.3'te.

### [x] F1.3 Dataset SQL üretici (B) — bitti 2026-12-19
- `ports/dataset_sql.py`, `adapters/outbound/sqlglot_dataset.py`, `tests/dashboards/fixtures/{odoo,erpnext}/profile.yaml`.
- İfadeler **izinli listeyle** denetleniyor (yasak listesi denendi, yetmedi; kanıt `GUNLUK.md`). 34 saldırı girdisi ve rastgele metin testi.
- Üretilen SQL gerçek Odoo ve ERPNext'te hakem sayıları veriyor (27.660,50 / 19 ve 373.000 / 6).
- Şema verilirse bilinmeyen tablo/kolon reddediliyor; anahtara bağlanmayan join `unproven_joins` olarak dönüyor (satır çoğalması kontrolü F1.5'te).
- **Yapılmadı:** `view_sql` (view modu ikincil; F5). Odoo profilinde birim çevrimi ve saat dilimi yok (F1.4 tuzak verisiyle birlikte).

### [x] F1.4a Tuzaklı test dünyaları (O) — bitti 2026-12-19
- `tests/dashboards/fixtures/{odoo,erpnext}/`: elle yazılmış şema + veri (ürünün kendi dilinde), profil, **elle hesaplanmış** beklenen sayılar ve tuzaklar (`expected.yaml`).
- `tests/dashboards/support.py`: dünyayı yükler; `DuckDbSpeaking` dünyanın diliyle yazılmış SQL'i bellek içi DuckDB'de çalıştırır (Docker gerekmez); `Speaking` aynı sorguları gerçek motorda çalıştırır.
- Aynı denetim (`check_world`) DuckDB'de (birim) ve gerçek PostgreSQL + MariaDB'de (entegrasyon) geçiyor.
- Tuzaklar: Odoo dünyasında 8 (durum filtresi, kur çevirmeme, kuru ters uygulama, etiket join'i, bölüm satırları, iki para birimi, tek dilli ad, gün kayması), ERPNext dünyasında 4.
- **Plandan eksik kalan:** farklı birimle satış tuzağı ve 24 aya yayılmış dönem karşılaştırması verisi yok (veri 2025–2026'ya yayılı ama karşılaştırma sınanmıyor).

### [ ] F1.4b Gerçek ERP ortamı: `docker/erp/` (O) — ertelendi
- Odoo 19 ve ERPNext 15 için `make erp-up`. Bu ortamda Docker Hub kapalı olduğu için yazılıp denenemedi; denenmemiş compose dosyası koymadım. Gerçek kurulumlarla doğrulama şimdilik elle yapıldı (`GUNLUK.md`).

### [x] F1.5a Kontroller (O) — bitti 2026-12-19
- `application/dashboards/checker.py` + `domain/dashboards/checks.py`. Sonuç: `pass` / `info` / `warn` / `stop`; `stop` varken profil onaylanmaz (adıyla kabul edilmedikçe).
- **Her kontrol kaynakta çalışan tek satırlık toplam sorgusu.** Toplam 3 sorgu, 3 satır; DuckDB'ye hiçbir şey yüklenmez (kural 9).
- Kontroller: `has_rows`, `grain_unique`, `header_matches_lines`, `excluded_share`, `unit_mixed`, `label_nulls`, `date_range`.
- Profile iki alan eklendi: `header` (belgenin kendi toplamı) ve rolde `unit` (ölçünün birimi). İkisi de izin listesinden geçer ve onay özetine girer.
- Yakalanan tuzaklar (iki dünyada): kur çevirmeme, kuru ters uygulama, satır çoğaltan join, iki para birimi, tek dilli ad, boş sonuç. Durum filtresinin dışarıda bıraktığı pay gösteriliyor (%75).
- Süre sınırı: sorgu başına 60 sn (ayarlanır).

### [ ] F1.5b Kalan kontroller (K)
- `date_shift` (saat dilimi kayması): saat dilimi bilgisi profilde yok; profil alanı gerekiyor.
- ~~`published_matches`~~: F1.7'de yayın akışının içinde yapıldı.
- Onay akışına bağlama (stop → `certify` reddeder): F1.8 komutlarıyla.

### [x] F1.6 Superset paketi ve istemci (B) — bitti 2026-12-19
- `domain/dashboards/identity.py`: uuid5; kimlik = Superset bağlantısının uuid'si + kalıp adı + olgu tablosu (+ isteğe bağlı varyant). Kalıp sürümü kimlikte yok.
- `adapters/outbound/superset/bundle.py` (saf): sanal dataset, metrikler, grafikler, yerleşim, **yerel filtreler**.
- `adapters/outbound/superset/client.py` (httpx) + `ports/dashboard_host.py`: giriş → CSRF + `Referer` → içe aktar → geri oku → sorgu çalıştır.
- **Var olan bağlantı kullanılıyor (kanıtlandı):** `sparse=true` ile içe aktarmada veritabanı dosyası gerekmiyor. Pakette adres ve şifre yok; Truejoin veritabanı şifresi saklamıyor.
- Başarı ölçütü sağlandı: nesneler geri okunuyor, her grafik sorgusu çalışıyor, Superset'in hesapladığı sayılar elle hesaplananla aynı (iki dünya, gerçek Superset 6.1).
- **Yapılmadı:** komut yok (F1.8); sapma / artık temizliği / geri alma yok (F1.7); `view` modu yok (F5).

### [x] F1.7 Yayın güvenliği (B) — bitti 2026-12-19
- `application/dashboards/publishing.py`: `Publisher.plan` (hiçbir şey yazmaz), `publish`, `unpublish`.
- **Yazmadan önce:** profil onaylı mı (taslak ancak açıkça istenirse), kontroller kaynakta geçiyor mu, bağlantı var ve doğru türde mi, Superset'teki hali son yayınla aynı mı.
- **Sapma:** her yayın nesne başına bir özet (mühür) bırakır; mühür Superset'te dataset'in `extra` alanında durur, Truejoin'de durum tutulmaz. Fark varsa durur ve neyin değiştiğini adıyla söyler. `force` ezer, `copy` yanına yenisini açar.
- **Yazdıktan sonra:** her grafiğin sorgusu çalıştırılır; toplamlar kaynağın kendi toplamıyla karşılaştırılır (`published_matches`). İlk yayın bunlardan geçemezse geri alınır.
- **Artık temizliği:** yeni yayında olmayan, daha önce Truejoin'in yazdığı grafikler silinir. İnsanın eklediği grafik silinmez.
- **GRANT listesi:** `domain/dashboards/grants.py`; yetki hatasında hata mesajının içinde gelir.
- Gerçek Superset 6.1'de uçtan uca sınandı (ilk yayın, tekrar, elle değişiklik, ezme, grafik düşmesi, geri alma, yetkisiz hesap).

### [x] F1.8 Komutlar ve ayarlar (O) — bitti 2026-12-19
```
truejoin profile check     -d <db> -f profil.yaml
truejoin profile certify   -d <db> -f profil.yaml [--by] [--accept KONTROL] [-o]
truejoin dashboard publish   -d <db> -f profil.yaml [--dry-run] [--force] [--copy AD] [--draft] [--lang] [--title]
truejoin dashboard status    -d <db> -f profil.yaml
truejoin dashboard unpublish -d <db> -f profil.yaml [--yes]
```
- `superset: {url, username, password, provider, verify_tls, timeout_seconds, connections}`. Yalnız dosyadan okunur (konsoldan değişmez); şifre konsolda ve `config show`'da gizli; üretimde `http://` ve `verify_tls: false` reddedilir.
- Komutlar veritabanı kataloğunu okuyup profili ona karşı derler: olmayan tablo/kolon adıyla reddedilir.
- Onayda kabul edilen durdurma profilde saklanır (`certification.accepted`); yayında yeniden sorulmaz.
- Onay, yayın ve geri alma denetim kaydına yazılır (yalnız adlar).
- Kullanıcı belgesi: `docs/docs/dashboards.md`.
- **Yapılmadı:** `--mode view` (F5). Profil henüz dosyadan geliyor; profil deposu Faz 3.

### [~] F1.9 Gerçek Superset testi (O) — Docker dışındaki kısmı bitti 2026-12-19
- [x] Senaryolar gerçek Superset 6.1'de (`tests/dashboards/integration/test_superset_real.py`): yayın → sayılar tutar; tekrar → kopya yok; elle değişiklik → durur; grafik çıkar → artık kalmaz; yetkisiz hesap → iz kalmaz. Bozuk profil → hiçbir şey yazılmaz (birim testi).
- [x] **En dar Superset rolü ölçüldü:** 9 yetki + yayın yapılan bağlantılara erişim. Her biri tek tek çıkarılıp denendi; hepsi gerekli. Admin gerekmiyor. Belgede (`docs/docs/dashboards.md`).
- [x] Bulgu: Superset bir nesnenin üstüne yalnız sahibi (ya da admin) yazabiliyor → tek hesapla yayın. Hata mesajı bunu söylüyor.
- [~] `scripts/dashboard-demo/`: PostgreSQL + Superset 6.1 + Truejoin compose. Bu ortamda imaj çekilemiyor; compose doğrulandı, adımlar yerel sunucularda çalıştırıldı. Sahibin makinesinde bir kez çalıştırılmalı. MySQL sürücüsü yok.
- [ ] Yalnız OIDC ile giriş yapan Superset'te API girişi: denenmedi; belgede "denenmedi" diye yazılı.

**🛑 Kontrol noktası 1.** İki sistem testi şemasında dashboard sayıları hakemle tutmalı. Kullanıcı ekranı görür.

---

## Faz 2: Otomatik keşif

### [x] F2.0 Ölçüm düzeni ve eşikler — **koddan önce** (O) — bitti 2026-12-19
- `bench/discovery/score.py`: öneriyi elle yazılmış profille **okudukları satırlar üzerinden** karşılaştırır (metne bakmaz). Çıktı: işlem tablosunun sırası, join'lerin kaçı bulundu, rollerin kaçı doğru, neyin yanlış olduğu, yanlış olup **işaretlenmemiş** olan, soru ve onay sayısı.
- `bench/discovery/thresholds.yaml`: eşikler bugün yazıldı; test değerleri sabitliyor (değişirse incelemede görünür).
- Yasak kelime testi: dashboard kodunun hiçbir dosyasında ürün adı ya da ürüne özgü kolon adı geçemez (30 kelime, 8 yer).
- **Ayrılmış üç dünya commit'lendi** (`bench/discovery/heldout/`): `northwind` (PostgreSQL), `dolibarr` (MySQL), `logo` (SQL Server). Sayıları önce elle hesaplandı, ilk çalıştırmada tuttu. Keşif kodu ve testleri bu klasörü okuyamaz; bunu bir test denetliyor.
- **Eşikler:**

| Ölçü | Eşik |
|---|---|
| Beklenen işlem tablosu ilk 5 adayda | her şemada |
| Join yolu doğru | ≥ %90 (tüm şemalar birlikte) |
| Rol doğru (tarih, ölçü, boyut) | ≥ %80 (tüm şemalar birlikte) |
| Yanlış ama işaretlenmemiş sonuç | 0 |
| Hakem sayısına ulaşmak için soru | ≤ 3 |
| Onaysız yayın | **yasak** |

### [x] F2.1 Tablo profilleyici (O) — bitti 2026-12-19
- `ports/table_profiler.py`, `adapters/outbound/db/profiler.py`, `domain/dashboards/table_profile.py`.
- Tablo başına **tek toplam sorgusu** (çok geniş tabloda 60 kolonda bir bölünür): her kolon için boş sayısı, farklı değer sayısı, sayı ve tarihte en küçük/en büyük. Satır taşınmaz.
- Büyük tabloda ilk 100.000 satır (`sampled` bunu söyler); sorgu başına 30 sn.
- Kişisel görünen kolon sayılır ama değeri okunmaz (`values` reddeder, min/max istenmez).
- `values(tablo, kolon)`: az değerli kolonun (durum, tür) değer dağılımı; `missing_from`: bir kolonun değerleri başka tablonun anahtarında var mı (FK'sız şemalar için).
- **Yapılmadı:** rastgele örnekleme (ilk N satır alınıyor; eski kayıtlara yanlı olabilir).

### [x] F2.2 İşlem tablosu adayları (O) — bitti 2026-12-19
- `application/dashboards/discovery.py`: `survey()`. Birim **belge ve satırları**: belge = tutarı ve iş tarihi olan tablo; satır = tutarı olan ve her satırı bir belgeye işaret eden tablo. Satırı olan belge, satırları üzerinden sunulur.
- "Ev işi kolonları": tabloların yarısından fazlasında geçen kolon adları (kim, ne zaman yazdı) ölçü ve iş tarihi sayılmaz. Ada değil sıklığa bakıyor.
- Satır → belge: bildirilmiş FK varsa o; yoksa **metin anahtarlarda** değer kapsaması (kaynakta sorulur). Birden çok belgeye işaret eden satır, kapsadığı belgeye aittir.
- Puan: `log2(1 + satır) × min(tutar kolonu sayısı, 6)`. İlk 8 gösterilir.
- **Ölçüm (gerçek kurulumlar):** Odoo'da beklenen tablo 2. sırada, ERPNext'te 3. sırada (eşik: ilk 5). İki listede de 8 adayın hepsi gerçek işlem tablosu.
- **Açık (F2.3'e):** FK bildirilmemiş ve anahtarı **sayı** olan şemada satır–belge bağı kurulmuyor (sayı her uzun tabloda "bulunur"); o durumda belgenin kendisi aday oluyor.

### [~] F2.3 İlişkiler (B) — bildirilmiş FK ve metin anahtar bitti 2026-12-19
- Satır → belge: bildirilmiş FK ya da metin anahtarda değer kapsaması (F2.2'de).
- Boyut join'leri: bildirilmiş FK üzerinden, en çok iki adım (ürün → kategori gibi).
- **Devretme:** kendi adı olmayan ve bire bir başka tabloya işaret eden tablo (ürün çeşidi → ürün, kullanıcı → kişi) adını oradan alır.
- [x] FK'sız ve sayı anahtarlı şema — 2026-12-20 (`feat/f2.3b-number-keys`)
  - **Satır → belge:** bulunma yetmez (gerçek Odoo'da FK'lar gizlenince 469 aday, çoğu tesadüf). Bağ ancak satırlar belgenin toplamına geliyorsa kabul: toplamı sıfır olmayan en az 3 belgede, onda dokuzunda (eşik ölçümden önce yazıldı). Sıfırın sıfıra eşitliği sayılmaz. Ölçüm: 3 bağdan 3'ü, yanlış 0; sıralama aynı.
  - **Kırılımlar:** toplamla kanıtlanamaz. Kolon, hedef tablonun anahtarının adıyla bitiyorsa ve kalan kelimeleri tablonun adındaysa (kısaltma dahil), ve tüm değerleri orada anahtarsa bağ **varsayılır**. Ölçüm (gerçek Odoo, 510 bildirilmiş bağ gizli): 229 doğru, 8 yanlış → isabet %96,6, bulma %45. Varsayım olarak işaretlenir, taslak notu düşer, sırada 0,8 ile çarpılır.
  - Sonuç: anahtarlar gizliyken Odoo dünyası 5/5 join, 6/6 rol; gerçek Odoo anahtarlıyla aynı (3/5, 4/6, yanlış yok).
  - [ ] Toplam tutmayan belgenin satırları bulunmaz (`--table` ile verilir). Kural yalnız Odoo üzerinde ayarlandı ve ölçüldü; rakam iyimserdir.
- [x] Üç adımlı yol (satır → ürün çeşidi → ürün → kategori) — 2026-12-20. Gerçek Odoo'da kategori artık bulunuyor ve sunuluyor.

### [x] F2.4 Roller (O) — bitti 2026-12-19 (`application/dashboards/drafting.py`)
- **Satır kimliği:** birincil anahtar; birden çok kolonsa birleştirilir; yoksa taslak çıkarılmaz.
- **Tarih:** belgenin ve satırın iş tarihleri. Geleceğe uzanan tarih plandır, olay değil; kalanlardan en erken biteni seçilir. Birden çok aday kaldıysa "emin değilim" denir ve diğerleri seçenek olarak verilir.
- **Ölçü:** satır tutarları belge başına toplanıp belgenin toplamlarıyla karşılaştırılır (kaynakta tek sorgu). Tutan çift, hangi kolonun "asıl tutar" olduğunu ada bakmadan söyler; net + vergi = brüt ise net seçilir. Belgenin toplamı profile `header` olarak yazılır.
- **Boyut:** işaret edilen şeyin adı (şemanın ad kolonu sıklıktan öğreniliyor; JSON adda dil seçimi) ya da satırdaki az değerli metin. Adaylar veride **nasıl böldüklerine** göre sıralanır: dengeli bölme × dolu satır payı × grubunu paylaşan satır payı. Aynı bölmeyi veren iki kolon (kod ve adı) tek boyuttur.
- Kişisel görünen kolon boyut olmaz.
- Taslak her zaman `rows` (hangi satırlar sayılır) ve `measure` (para birimi) için "emin değilim" der; bunlar F2.5 ve F2.6'nın işi.

### [x] F2.5 Mutabakat (B) — bitti 2026-12-19 (`application/dashboards/reconciliation.py`)
Satırların belgeye toplanması tek bir olgu; kaynakta birkaç toplam sorgusuyla şunları söylüyor:
- **Hangi tutar:** belgenin toplamını veren satır kolonu (F2.4'ten buraya taşındı).
- **Hangi tür satır:** tüm satırlar toplamı vermiyor ama bir türün satırları veriyorsa o tür filtredir (ERPNext dünyasında `parenttype = 'Sales Order'`; kanıt: mutabakat).
- **Tutar taşımayan satırlar:** az satırda dolu bir kolonun dolu olduğu satırların tutarı sıfırsa `kolon IS NULL` filtresi (Odoo dünyasında bölüm ve not satırları; kanıt: veri).
- **Para birimi:** üç büyük harfli kodlar taşıyan kolon (doğrudan ya da işaret edilen tabloda) ölçünün birimi olur. Veride tek para birimi varsa tutar olduğu gibi doğrudur.
- **İki para biriminde tutulan tutar:** iki toplam bir kur kolonuyla çarpım/bölüm ilişkisindeyse bulunur; hangisinin şirketin para birimi olduğu **sorulur**.
- **Kur kolonu:** bazı para birimlerinde hep 1, diğerlerinde başka olan sayı kolonu; çarp/böl **sorulur**.
- **Durum:** belgelerin şemada ortak taşıdığı az değerli kolon (ada bakmadan, sıklıktan); hangi değerlerin sayılacağı **sorulur**, değerler ve satır sayılarıyla.
- **Miktar:** bir fiyatla çarpımı tutarı veren kolon.
- Sorular hazır seçeneklerle gelir (`domain/dashboards/questions.py`); cevap profili önceden yazılmış biçimde değiştirir, kanıt `human` olur.

**Planla fark (ölçüldü):** plan "kurun yönünü mutabakat bulur" diyordu. **Bulamıyor:** satır da başlık da aynı kurla çevrilince ikisi birlikte yanlış olup yine tutuyor (testi var). Yön ancak şirket para biriminde ayrı bir toplam varsa ya da insandan gelir. Bu yüzden kur her zaman bir soru.

- [ ] **Açık:** soru metinlerinde seçeneğin etkisi (ciro kaç olur) her soru için yok; F2.7 ile.
- [x] Miktar, gerçek ERPNext'te yanlış kolonu seçiyordu (teslim edilen) — düzeltildi 2026-12-20. Neden: belge adet toplamı tutunca (`total_qty`) miktar da "belge toplamına gelen" sayılıp çarpan adaylarından çıkarılıyordu. Artık yalnız ana tutar ve onun eşi çıkarılıyor; eşitlikte belgenin topladığı, sonra ilk kolon seçiliyor. Gerçek ERPNext: rol 2/6 → 3/6.

### [ ] F2.6 View ve sorgu geçmişinden filtre (O)
- Mevcut `catalog suggest` altyapısı (`history_mining.py`): view'lardaki ve geçmişteki `WHERE` koşulları filtre **önerisi** olur.
- Odoo'da 6 view var, ERPNext'te 0: olmadığında sessizce atlanır.

### [x] F2.7 Sorular ve tek onay ekranı (O) — bitti 2026-12-19
```
truejoin dashboard auto -d <db> [--table T] [-o dosya] [--lang] [--by] [--no-input]
```
- Adaylar nedenleriyle listelenir; kullanıcı seçer (1 müdahale).
- Sorular seçenekli ve **etkisiyle** gelir ("sale: 39 satır, 27.660,50"); etki kaynakta hesaplanır (`application/dashboards/asking.py`).
- Tek ekran: join'ler, filtreler, roller; her birinin dayandığı kanıt (`schema` / `data` / `reconciliation` / `human`); notlar; bulunan diğer boyutlar; kontrol sonuçları.
- Durduran kontrol ya da açık soru varsa onaylanmaz, taslak yazılır. Onaylanırsa cevap sayısı profile yazılır (`questions_asked`).
- Hiçbir şey yayınlanmaz; çıktı bir profil dosyasıdır. Denetim kaydına yazılır.
- [ ] `--yes` (parmak izi tutan onaylı profil için): profil deposu gerektirir, Faz 3.
- [x] Kırılımlar `auto`'da soruluyor (bulunanların hepsi, ilk dördü işaretli).

### [ ] F2.8 Kataloğa bağlama (O)
- Onaylanan profilin ölçüleri kataloğa taslak ölçü olarak yazılır (`catalog_review.add_sql_attributes`, `certified=False`).
- İfade dili farkı: profil kaynak dilinde, katalog DuckDB dilinde; çeviri sqlglot ile, çevrilemeyen atlanır ve söylenir.

**🛑 Kontrol noktası 2.** F2.0 eşikleri iki görülmüş şemada raporlanır. Tutmuyorsa hangi basamağın yetmediği yazılır ve durulur.

---

## Faz 3: Profil deposu

### [x] F3.1 Parmak izi (O) — bitti 2026-12-19
- `domain/dashboards/fingerprint.py`: profilin okuduğu tablolar, kolonlar ve tür aileleri. Veritabanı adı, şema adı ve satır yok.
- İki iz: `needed` (okuduğu kolonlar) ve `whole` (o tabloların tüm kolonları). Düzeyler: **tam** (ikisi de aynı), **uyumlu** (gerekenler aynı, tablolarda başka fark var), **yok**.
- Derleyici artık profilin okuduğu kolonları da veriyor (`CompiledDataset.touched`).

### [x] F3.2 Depo (O) — bitti 2026-12-19
- `ports/profile_store.py` + `adapters/outbound/dashboards/profile_store.py`; yol `settings.dashboards.storage_path` (`./profiles`), yalnız dosyadan okunur.
- Yalnız **onaylı** profil saklanır. Atomik yazma (yanına yaz, yerine taşı). Ad yalnız modülün ürettiği biçimde olabilir; klasör dışı adlanamaz. Elle düzenlenip tanımı değişen dosya sunulmaz.
- Her kayıt: profil (kim, ne zaman, kaç soruyla onayladı içinde), parmak izi, saklanma zamanı.

### [x] F3.3 Yeniden kullanım (O) — bitti 2026-12-19
- `dashboard auto`: depoda parmak izi tutan profil varsa keşif çalışmaz; profil **taslak** olarak uygulanır, kontroller bu veritabanının verisinde koşar, tek onay istenir.
- **Ölçüm:** aynı şemanın ikinci kurulumunda soru 0, onay 1 (test); `--yes` ile onay önceden verilmişse cevap 0, yalnız **tam** eşleşmede. Gerçek Odoo'da ikinci çalıştırma: 0 soru, 1,2 sn.
- Kontroller tutmuyorsa (değiştirilmiş kurulum) profil bırakılır, keşif çalışır (test).
- **Onay kuruluma aittir:** başka yerde onaylanmış dosya burada taslaktır; `publish` reddeder, `profile certify` burada kontrolleri koşup onaylar.

### [x] F3.4 Şema değişimi (O) — bitti 2026-12-19 (kısmen)
- Yayında parmak izi yeniden hesaplanır; profilin okuduğu bir kolon gitmiş ya da türü değişmişse yayın durur.
- [ ] Yalnız etkilenen roller için keşfi yeniden çalıştırma yok; tümü `--fresh` ile yeniden yapılır.

### [~] F3.5 Dışa ve içe aktarma (K)
- [x] `truejoin profile list | show | forget`. `show` çıktısı dosya olarak kullanılır (dışa aktarma budur).
- [x] İçe alınan her zaman taslak: kural yukarıdaki "onay kuruluma aittir" ile sağlanıyor.
- [ ] Dışa aktarırken sabit değer taşıyan filtreleri listeleyip onay isteme yok.

### [x] Deneme yayını (plana ek, gerçek çalıştırmada görülen kusur üzerine) — 2026-12-19
- Güncelleme sırasında Superset hesabının yeni bir tabloyu okuyamadığı ortaya çıkınca çalışan dashboard bozuluyordu (gerçek Odoo'da yaşandı). Artık her yayın önce ayrı adreste **deneme** olarak yazılıyor, sorguları ve toplamları sınanıyor, deneme siliniyor; asıl dashboard ancak ondan sonra yazılıyor. Başarısız yayın kullanılan dashboard'a dokunmuyor.

### [x] F3.6 Belgeler (O) — 2026-12-20 (`feat/f3.6-docs-titles`)
- `docs/docs/dashboards.md`, README (yetenek satırı, belge tablosu, Türkçe özet), iki `llms.txt`, CHANGELOG. "Apache Superset" tam adıyla, logosuz; "deneysel" diye ve ayrılmış şema sonucuyla birlikte.
- [ ] `compare.md` değişmedi: o sayfa MCP geçitlerini karşılaştırıyor; dashboard üreten araçlarla karşılaştırma kaynak gösterilerek ayrıca yazılmalı.
- Keşfedilen profilde kırılım başlığı artık tablo adı değil, oraya götüren kolondan: `partner_id` → "Partner", `categ_id` → "Category", `salesman_id` → "Salesman". Ad uydurulmuyor; kolon anahtar adıyla bitmiyorsa tablo adı kalıyor. Ölçü ve tarih başlıkları kolon adı olarak duruyor.

**🛑 Kontrol noktası 3, ilk sürüm.** Temiz makinede belgelerdeki adımlarla: keşif → onay → dashboard; ikinci kurulumda sıfır soru.

---

## Faz 4: Genelleme kanıtı

### [x] F4.0 Kırılım ölçüsü (kullanıcı onayı 2026-12-20, ayrılmış şemalar çalıştırılmadan önce)
- Kırılımlar ayrı ölçülür: beklenen kırılım, sunulan ilk 12 arasındaysa sayılır (profildekiler başta; aynı satırları bir araya getiren "eş" kırılım eşinin yerini paylaşır). Eşik: %80.
- Rol eşiği (%80) artık tarih ve ölçüler için; join eşiği (%90) bunların ve satırların gerektirdiği join'ler için. Başka değer değişmedi.
- Ölçü bütün şemalara aynı uygulanır (yalnız ayrılmışlara değil): tek cetvel.
- Bu sırada keşifte düzelenler: eş kırılım artık atılmıyor, eşinin yanında sunuluyor; "eş" artık aynı boyda gruplar değil, **aynı satırları bir araya getiren** demek (az veride tesadüfi eşleşme gerçek kırılımları siliyordu); kırılımlar sayılan satırlar üzerinde tartılıyor (koşulun sabitlediği kolon kırılım olmuyor); 24 yerine 40 aday tartılıyor.
- Yeni ölçüyle geliştirme şemaları: iki dünya 3/3 ve 3/3; gerçek Odoo 2/3 (kategori bulunuyor ama etiket olarak kısa adı seçiliyor, beklenen tam ad); gerçek ERPNext 1/3 (ürün grubu tek değerli, bölge hiç dolu değil: veriden bulunamaz).

- [ ] F4.1 SQL Server örnek şeması: Truejoin ODBC yolu + Superset sürücüsü; keşif **hiç ayarlanmadan** çalıştırılır, sonuç raporlanır. (B)
- [ ] F4.2 Oracle örnek şeması: aynı. Büyük harfli adlar. (B)
- [ ] F4.3 Hacim: 1 ve 5 milyon satır üreteci; profilleme ve dashboard süreleri; hacim sinyalinin aday sıralamasına etkisi. (O)
- [x] F4.4 Ayrılmış şemalar bir kez çalıştırıldı (2026-12-20, keşif `59c21d2`'de donduruldu). **Eşikler tutmadı.** Sonuç `bench/discovery/heldout_result.json`, anlatımı `bench/discovery/README.md` ve `GUNLUK.md`.
  - northwind: olgu tablosu aday değil; dolibarr: tarih ve ölçüler 3/3, satırlar yanlış; logo: ölçü ve satırlar yanlış. Join %33, rol %44, kırılım %0; üçünde de "yanlış ve işaretsiz".
  - Ortak neden: üçü de FK bildirmiyor ve sayı anahtarlı. Görülen şemalar bunu gizlemişti.
  - Üç şema artık harcandı; yeni bir "görülmemiş şema" iddiası yeni şema ister.

**🛑 Kontrol noktası 4.** Ayrılmış şemalarda eşikler tutmuyorsa: kural mı eksik, yaklaşım mı yanlış? Kullanıcıyla karar.
**Karar (kullanıcı, 2026-12-20): seçenek 1 — kanıtlanamayan sorulur, tahmin edilmez.** ADR 17.

### [~] F5.0 Kısa listeden sordurma (`feat/f5.0-shortlists`)
- [x] `application/dashboards/linking.py`: taslaktan önce sorulan iki soru. (1) Satırlar hangi belgenin? (kanıt yoksa; adaylar anahtarı tüm değerleri tutan belgeler). (2) Olgu ve belge tablosunun sayı kolonları neye işaret ediyor? (tablo başına tek soru, çoklu seçim; adın söylediği önceden işaretli).
- [x] Durum kolonu: anahtar bildirilmeyen yerde önce "hangi kolon", sonra "hangi değerleri" (`Choice.then`).
- [x] Onaylanan bağ profilde `evidence: human`; sorulan tablo hakkında başka varsayım yapılmaz.
- [x] Birleşik anahtarın bir kolonu bağ olabilir; anahtar kolonunda 0 "yok" sayılır.
- [x] Eşik: anahtar bildirmeyen şemada en çok 6 soru (`questions_max_undeclared`), yeni sorular sayılmadan önce yazıldı.
- **Geliştirme ölçümü (harcanmış üç dünya, bilen biri cevaplıyor):** olgu 3/3 ilk sırada, belge bağı 3/3, soru 6/6/6. Tarih+ölçü 5/9, kırılım 3/9; dolibarr'da satırlar, logo'da ölçü ve satırlar hâlâ yanlış ve işaretsiz.
- [x] Sütun olmayan ölçü (fiyat × adet × (1 − indirim)) — 2026-12-20 (`feat/f5.2-computed-measure`). Hiçbir kolon belge toplamına gelmiyor ve hiçbiri iki kolonun çarpımı değilse "satırın tutarı nedir" sorulur; seçenekler veriden: ondalık kolon × tam sayı kolon, ve 0–1 arasında kalan bir kolon varsa onun indirimi. İki ondalık kolonun çarpımı yalnız oran kolonu varsa sunulur (net ile brüt de iki ondalık kolondur). Tutarı olmayan tarihli tablo da belge adayı olabilir. northwind: tarih+ölçü 1/3 → 3/3, yanlış yok.
- [x] Birden çok satır koşulu — 2026-12-20 (`feat/f5.1-conditions-attributes`): "hangi kolonlar satırın sayılıp sayılmadığını söylüyor" tek liste (belgenin ve satırın kolonları, çoklu seçim, hiçbiri de olur), işaretlenen her kolon için değer sorusu. Harcanmış üç dünyada satırlar artık doğru. Bedeli soru sayısı: 5 / 7 / 8 (sınır 6; ikisinde aşılıyor, sınırı değiştirmedim).
- [x] Belge türüne göre işaret — 2026-12-20 (`feat/f5.3-fewer-questions`). Bir kolonun birden çok değeri sayılıyorsa en sonda, bütün kolonlar için tek soru: "bunlardan toplamdan düşen var mı (iade, alacak dekontu)". Seçilenlerde tutar eksi gösterilir; kolon belgeninse belge toplamı da işaret değiştirir, satırınsa belge-satır kontrolü kalkar. logo: ölçü doğru.
- [x] Bağ soruları tek liste (olgu ve belge birlikte) — 2026-12-20.
- [x] Bağlanan tablonun etiketi dışındaki metin kolonları da kırılım olarak sunuluyor (şehir, grup kodu, ürün adı), tablo başına en çok 4, etiketten sonra — 2026-12-20. Harcanmış üç dünyada kırılım 3/9 → 7/9 (%78; eşik %80).
- [x] Olgu ve belgenin bir adım ötesi de aynı listede soruluyor (müşteri → ülke), kolon başına en olası tablo — 2026-12-20 (`feat/f5.4-deeper-links`). Ek soru yok; liste uzuyor (dolibarr dünyasında 22 satır). İkinci adımdaki tablonun diğer metin kolonları da kırılım olarak sunuluyor. Harcanmış üç dünyada kırılım 7/9 → 9/9.
- [~] Listeden seçimi yerel modele yaptırmak ve kazancı ölçmek — ölçüm kodu hazır (`bench/discovery/model_run.py`, `application/dashboards/choosing.py`), **model henüz çalıştırılmadı** (bu ortamda model yok). Ölçüt çalıştırmadan önce yazıldı: model seçtiği bağların ≥ %90'ında haklı, ad kuralından ≥ 10 puan fazla doğru bağ buluyor, her cevabı okunabiliyor. Ürüne (komuta) bağlanmadı; ölçüm iyi çıkarsa bağlanacak.
- [x] Görülmemiş şemalarda tek çalıştırma (Qwen3.8-27B, 2026-12-20): eşikler tutmadı. Model isabeti %60 (yanlış sayılan dördü kâğıtta olmayan gerçek bağlar), bulma %100; keşif bravo'da doğru, alpha'da ölçü, charlie'de (Oracle) hiçbir şey.
- [ ] Cevap kâğıtları bütün bağları listelesin (isabet ölçüsü buna dayanıyor).
- [x] Ölçeği 0 olan sabit noktalı sayılar tam sayı (onaylandı; diğer dünyalar aynı).
- [x] Yüzde iskonto, birim başına fiyat, dara: belge toplamı tutunca öneriliyor.
- [ ] KDV dahil belge toplamı: satır tutarı × (1 + KDV) ile kanıtlama (alpha'nın biçimi).
- [ ] Ölçüt: satırlar `row_id` metniyle değil, satırın kendisiyle eşleşsin (charlie'de doğru taslak sıfır alıyor). Sahibin kararı.

---

## Faz 6: İhtiyaçtan dashboard (ADR 19)

Bugün dashboard veriden başlıyor ve herkese aynı kalıbı çiziyor. Bu fazda kullanıcı neyi bilmek istediğini söylüyor; Truejoin neyin hesaplanabildiğini, neyin tanım istediğini, neyin bu veriden çıkmadığını söylüyor. Faz 5'ten önce yapılır.

- [x] F6.0 Tasarım ve ölçüm seti — 2026-12-21. `docs/docs/adr/0019-dashboards-from-a-need.md`, `bench/needs/` (20 geliştirme, 10 ayrılmış istek; eşikler koddan önce).
- [x] ADR 19 onaylandı — 2026-12-21.
- [x] F6.1 Plan modeli ve menü, modelsiz: `total`, `trend`, `ranking`, `share`, `detail`. Kırılım sorusunun yerini alır; hiçbir şey değiştirilmezse bugünkü dashboard çıkar. Komut, konsol, kılavuz. (B) — 2026-12-21. Altıdan çok değerli kırılımda pay sunulmuyor (yüzdeli çubuk Superset'te denenmedi).
- [x] F6.2 `change` (2026-12-21): geçen ay, geçen yılın aynı ayına ya da önceki aya karşı; yalnız tam aylar. Superset'in kendi karşılaştırma kartı deneysel ayar istediği için iki ay metrik olarak yazılıyor, sade tabloyla çiziliyor. Eski madde: önce gerçek Superset 6.1'de denenir, kendi dönem karşılaştırması tam dönemlerle sınırlanabiliyor mu; sonra kod. (O)
- [x] F6.3 Serbest metin: model menüden satır numarası seçer. Yazıldı (2026-12-21), **varsayılan kapalı** (`settings.dashboards.match_text`): F6.2'den sonra yeniden ölçüldü: görülen 20 istekte %100, ayrılmış 10 istekte %90 (gereken %85), yanlış cevap 0. Yalnız Sonnet ile, ajanlar üzerinden. Ayrılmış istekler harcandı; istem bir daha değişirse yeni istek gerekir (a06). (O)
- [ ] Kapsam dışı, ayrı karar: profilin dışarıda bıraktığı satırlar üzerinden oran (iptal, iade); birden çok işlem tablosu.

---

## Faz 5: Sonrası (sırasız)

- [ ] Model yardımı: yalnız `unsure` rollerde, adaydan numara seçer; kazanç ölçülür, yoksa kapalı kalır
- [ ] Alan kalıpları (`satis`, `alacak`): `islem` üzerine özelleşme
- [ ] View modu ve Superset satır yetkisi (şirket kolonu)
- [ ] Superset 7.x
- [ ] Konsol ekranı: onay ekranının web hali; kılavuz ve Türkçesi aynı PR'da (🛑 tasarım onayı)
- [ ] İlk gerçek kullanıcıyla deneme ve vazgeçme ölçütleri (🛑 kullanıcı)

---

## Çekirdek notları (dashboard işinin dışında, kanıtı `GUNLUK.md`'de)

- [ ] Planlayıcı tercih sırası: filtre varken önce dilim, sonra tam tablo (bugün tersine; 500.000 satıra kadar tam yükleme)
- [ ] Filtresiz toplamları kaynağa itme
- [ ] Alt sorguya sarılı SQL'de dilim çıkarma
- [ ] F0.4b: OLAP araçlarında boşluklu adlar
- [ ] F0.4c: SQL Server ve Oracle'da bildirilen adlar

## Açık sorular (varsayılanla ilerlenir)

| Soru | Varsayılan | Kesinleşme |
|---|---|---|
| Varsayılan mod | Sanal dataset | F1.0 |
| Soru bütçesi | Tablo başına 3 | F2.0 |
| Aynı anda kaç işlem tablosu | 1 (kullanıcı seçer) | F2.2 |
| Profil dışarıyla paylaşılacak mı | Dosya olarak evet; merkezi depo yok | F3.5 |
| Komut adları | `dashboard`, `profile` | F1.8 |

## Başlatma

Dosyaları depoda `docs/plans/dashboards/` altına koyun (yayımlanan siteye girmez). Claude Code'a:

```
docs/plans/dashboards/ANALIZ.md ve TODO.md dosyalarını oku. CLAUDE.md kuralları önceliklidir.
Yalnız F0.1'i yap: önce salt-okunur rolle düşen entegrasyon testini yaz ve düştüğünü göster,
sonra docs/plans/dashboards/spike/pg_keys.sql ile düzelt. Tüm kontrolleri çalıştır, TODO'daki kutuyu işaretle,
CHANGELOG'u güncelle ve dur. Push etme.
```
