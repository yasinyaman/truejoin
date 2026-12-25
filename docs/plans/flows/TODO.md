# TODO (v1): veriden akış ekranı

Claude Code için iş listesi. Gerekçe, ölçümler ve gereklilikler (G1–G23) `ANALIZ.md`'de; önce onu okuyun. `spike/` çalışan referanstır, üretim kodu değildir.

**Hedef:** onaylı bir akış tanımından aşamaları, geçişleri ve canlı değerleri gösteren konsol ekranı; aşamadan Superset dashboard'una iniş. Herhangi bir ilişkisel şema, en az elle müdahale.

## Çalışma kuralları

1. Depodaki `CLAUDE.md` geçerlidir ve buradakinden önce gelir. `docs/plans/dashboards/TODO.md`'nin kuralları (1–9) aynen geçerlidir; aşağıdakiler ek.
2. Her görev bir dal ve bir PR. Sıra: düşen testi yaz → doğru nedenle düştüğünü gör → düzelt → tüm kontroller.
3. **Ürüne özgü kelime yok.** Yasak kelime testi `flows` kodunu da kapsar (A1.0).
4. Eşikler ölçümden önce yazılır ve commit'lenir (A2.0, A4.0, A5.0). Test geçsin diye eşik gevşetilmez.
5. **Akış kodu DuckDB'ye tablo yüklemez.** Ölçü kaynakta toplanır; DuckDB yalnız kaynaklar arası birleştirmede, dilimle (A6).
6. **Onaysız tanım gösterilmez**, veriden gelen bilinmeyen bir değer onaylı akışı kendiliğinden değiştirmez.
7. **Hesap sunucuda, çizim tarayıcıda.** Yerleşim, bir jetonun kaç nesne ettiği ve deltalar Python'da hesaplanır ve sınanır.
8. **Yalnız izin verici açık kaynak lisans** (Apache-2.0, MIT, BSD, ISC; yazı tipinde OFL). Copyleft (GPL, AGPL, EPL, MPL) ya da kaynağı açık ama kısıtlı (BSL, SSPL) bir bileşen pakete, `vendor/` altına ya da bağımlılıklara girmez. Konsola kütüphane ancak `vendor/` altına, sürümü ve lisansıyla girer; önce sorulur.
9. Kullanıcıya görünen her metin `tr(...)` ile ve Türkçesiyle aynı PR'da (`scripts/console_tr/`, `build_console_tr.py`, `console_i18n.py check`).
10. **🛑 DUR** olan yerde kod yazmadan sahibine sorulur; sormadan önce seçenekler denenir ve kanıtıyla gelinir.
11. **Önce dene ve göster, sonra yap** (`CLAUDE.md`, "A proposal is proven before it is built"). Her öneri en küçük denemeyle sınanır; kanıtı önerinin yazıldığı belgeye girer: sayılar ve nasıl ölçüldükleri, önerilenin diyagramı (Mermaid), görülenin ekran görüntüsü, betik ve ham çıktı. Betikler `spike/`, görüntüler ve çıktılar `evidence/` altında. Ekran görüntüsü bir koşudan alınır, çizilmez. Denenemeyen şey "denenmedi" diye yazılır ve üstüne bir şey kurulmaz.
12. **Faz, bütünün doğrulamasıyla biter** (`CLAUDE.md`, "A phase ends with a check of the whole"; sahibin kuralı, 2026-12-22). Fazın son görevi `main`'e girdikten sonra, sıradaki faza başlamadan dört iş yapılır ve sonucu `evidence/phase-<ad>.md`'ye yazılır: (a) **entegrasyon**: tam test takımı, sunucusu olan her motorda `-m integration`, `bench/tests`, `make smoke`, `make demo-check`; koşmayan "koşmadı" diye yazılır; (b) **sistemin tamamı**: sunucu örnek kurulumda açılır ve bir kişi gibi kullanılır (konsol, REST, `/olap`, MCP, komutlar); aranan tutarsızlık ve beklenmeyen davranıştır: iki yolun farklı verdiği sayı, kodun yapmadığını söyleyen belge, komşularına benzemeyen ayar, yetki ya da denetim olayı; (c) **kod incelemesi**: fazın bütün farkını, onu yazmamış bir gözden geçiren okur; (d) **güvenlik denetimi**: açılan her giriş (rota, komut, araç), kısıtlı çağıranın ne aldığı, SQL metnine giren değer, günlüğe, denetim olayına, hataya sızan veri, yola dönüşen ad, sır, `pip-audit`, eklenenin lisansı. Her bulgu ya kendi PR'ında (önce düşen testle) düzeltilir ya da raporda nedeniyle ve sahibin kabulüyle bırakılır; yetkisiz okumaya ya da değiştirmeye yol açan bulgu her şeyden önce düzeltilir.

Her görevin sonunda dashboards `TODO.md`'deki beş komut.

Boyut: **K** yarım gün, **O** 1–2 gün, **B** 3–5 gün. Tahmindir.

## Özet

| Faz | Sonuç | Kaba süre | Sonunda |
|---|---|---|---|
| A0 | Önkoşullar ve karar | ~0,5 hafta | ADR 18 kabul |
| A1 | Elle yazılmış tanımdan doğru sayılar (hat) | ~2,5 hafta | Sayılar elle hesaplananla tutuyor mu |
| A1T | Sektöre ve firmaya göre ince ayar (G28) | ~1,5 hafta | Her ayar değerinin sayıları elle çıkarılanla tutuyor mu |
| A2 | Ekran: aşamalar, geçişler, yeniden oynatma | ~2 hafta | **İlk gösterilebilir sürüm** |
| A3 | Aşamadan Superset dashboard'una iniş, Truejoin üzerinden | ~3,5 hafta | Kimlik ve önbellek sınandı mı |
| A4 | Canlı değerler ve jetonlar | ~2 hafta | Gecikme ve yük eşikleri |
| A5 | Akışın otomatik keşfi | ~3 hafta | Ayrılmış dünyalarda ölçüm |
| A6 | Birden çok veritabanı | ~2 hafta | İki motorlu demo |
| A7 | Sonrası | açık | – |

Süreler tek kişi, tam zaman varsayımıyla tahmindir. A1 ve A1T bitmeden başka faza geçilmez: hat çalışmadan ekranın da keşfin de çıktısı sınanamaz. A3 ve A4 birbirinden bağımsızdır; A5, A1'den sonra her an başlayabilir.

---

## Faz A0: Önkoşullar

### [x] A0.1 Konsoldan dashboard işi `main`'e (K) — 2026-12-22 (PR #17)
- PR #13 `main`'e değil `feat/f5.7-unseen-result`'a birleşmişti; sekiz commit (`86d39dc`) PR #17 ile `main`'e alındı. Doğrulandı: `86d39dc` `main`'in atası.

### [x] A0.2 ADR 18 (K) — kabul edildi 2026-12-22
- Sahibi `ANALIZ.md` §8'deki varsayılanların hepsini onayladı. ADR 18 `docs/docs/adr/`'ye taşındı (liste ve site menüsü dahil), durumu "Accepted". Metni kabulden önce bugüne getirildi: izlenen nesne ve sayma kuralları, bölüştürme, her sayının bir zamanı olması ve dünyalarda denenenler eklendi.
- Kabulle kapanmayan: kimliğin Superset'ten nasıl taşınacağı (A3.1, iki yol denenecek) ve tasarımın gösterilip onaylanması (A2.0).

### [x] A0.3 Plan ve deneme depoya (K) — 2026-12-22 (`feat/a0.3-flows-plan`)
- `docs/plans/flows/{ANALIZ,TODO,GUNLUK}.md`, ADR 18 taslağı ve `spike/`. Yayımlanan siteye girmez (`docs_dir: docs/docs`).
- ADR taslağı kabul edilene kadar burada durur; `docs/docs/adr/`'ye A0.2 ile geçer.

### [ ] A0.4 Saat dilimi alanı (O)
- dashboards F1.5b'nin açık işi: profilde saat dilimi yok. Kaynak başına saat dilimi (`databases[].options.timezone`) ve `date_shift` kontrolü. Akışın `clock_shift` kontrolü buna dayanır (G5).
- **Denendi (2026-12-25):** her anı okurken çevirmek doğru sayıları veriyor, yalnız pencereyi çevirmek vermiyor (`ANALIZ.md`, "Akışın günü hangi saatte başlar"). PostgreSQL için yapıldı (`clock`, tanımda). Açık kalan: öteki motorlar ve dashboards tarafındaki `date_shift`.

---

## Faz A1: Hat — elle yazılmış tanımdan sayılar

Amaç keşif ya da ekran değil, **sayıların doğruluğu**. Tanımları biz yazarız; A5'te keşfin karşılaştırılacağı beklenen cevaplar olurlar.

### [x] A1.0 Zincirli iki dünya ve yasak kelime testi (B) — bitti 2026-12-22
- `tests/flows/fixtures/{tedarik,musteri}/`: elle yazılmış şema + veri, akış tanımı, **elle hesaplanmış** beklenen sayılar ve tuzaklar (`expected.yaml`). Düzen `tests/dashboards/fixtures` ile aynı; `support.py`'deki `DuckDbSpeaking` kullanılır.
- **Tedarik:** satınalma siparişi → mal kabul → stok hareketi → üretim → sevkiyat. **Müşteri:** aday → fırsat → teklif → sipariş → fatura → tahsilat, kayıp ve iptal dallarıyla.
- Dört türün (`milestones`, `chain`, `history`, `snapshots`) her biri en az bir dünyada bulunur.
- Tuzaklar (her biri bir beklenen sayıyı bozar): kısmi sevkiyat (bir sipariş, iki sevkiyat); toplu fatura (iki sipariş, bir fatura); sevkten sonra iptal; yeniden açılan fırsat; aşama atlayan nesne; geriye tarihli kayıt; boş tarih; iade; gün kayması; silinen kayıt.
- Yasak kelime testi `truejoin/**/flows` yollarını kapsayacak biçimde genişler.
- Ürün kodu ya da SQL'i kopyalanmaz.
- **Sonuç:** `tests/flows/` (35 test, sunucusuz). Tedarik 12 satınalma siparişi, 7 aşama ve üç iş emri durumu (`milestones`, `chain`, `snapshots`); müşteri 12 aday, 8 aşama (`chain`, `history`). Stok, giriş, çıkış, geçiş, tutar, ortanca gün ve geç payı elle; her birinin yanında dünyanın lehçesinde hakem sorgusu. Tuzaklar: tedarikte 7, müşteride 6; istenen on türün hepsi var.
- Tedarikin hakem sorguları gerçek PostgreSQL 16'da da aynı sayıları verdi (elle çalıştırıldı, test değil). Müşteri yalnız DuckDB çiftinde; gerçek MariaDB A1.2'ye kaldı.
- **Hiçbir kontrolün yakalamadığı iki tuzak:** taslak ödemenin sayılması ve iptal edilen siparişin hiç sipariş olmamış sayılması. İkisinde de aşamalar toplanıyor ve mutabakat tutuyor; koşulu kişinin onaylaması gerekiyor.
- Biçimin söylemedikleri `GUNLUK.md`'de; A1.1 onlara karar vermeden başlamamalı.

### [x] A1.1 Akış tanımı modeli (O) — bitti 2026-12-22
- `domain/flows/flow.py`, `adapters/outbound/flows/flow_files.py`; biçim `truejoin-flow/0`, `ANALIZ.md` §5.3'ün A1.0'dan sonra düzeltilmiş hâli. Denemesi yapıldı: `spike/format/`, `evidence/format-check.txt`.
- `tests/flows/fixtures` altındaki tanımlar `spike/format/`taki üç dosyayla değişir (tedarik iki akış olur: siparişler ve iş emirleri).
- Onay tanımın özetine bağlıdır: `follows`, `objects`, `links`, `logs`, `stages` (sırasıyla), `measures`, `late` değişince taslak; `layout`, `drill`, başlıklar değişince değil. Profilin testleri kalıp alınır.
- Reddedilenler testli: olmayan izlenen nesne; olmayan nesneye ya da kendine bağ; izlenen nesneye varmayan ya da bağları birbirine değmeyen yol; yolu olmayan nesne; hiçbir yolun uğramadığı nesne; iki aşamaya aynı kimlik; türü alanlarıyla tutmayan aşama (`snapshots` izlenen nesnede değil, `history` günlüksüz, günlük başka nesnenin); bilinmeyen tür ya da biçim.
- Model ifadeleri ayrıştırmaz (domain sqlglot kullanamaz); onu A1.2'nin üreticisi reddeder.
- **Sonuç:** `domain/flows/flow.py`, `adapters/outbound/flows/flow_files.py`. Durum saklanmaz, tanımın özetinden hesaplanır; elle düzenlenen onaylı dosya taslak olur. Yukarıdaki retlerin her biri testli. Tanımlar artık `tests/flows/fixtures/<dünya>/flows/<ad>.yaml` altında ve model olarak okunuyor; beklenen sayılar değişmedi, yalnız iş emri aşamalarının adları.
- **Sonraya kalan:** tanımı henüz hiçbir şey okumuyor; tablo ve kolonların şemada olduğunu model bilemez (testte bakılıyor, üründe A1.2). §5.3'ün söylemedikleri `GUNLUK.md`'de; §5.3'e sonradan eklenen üç kuralı (`snapshots` ayrı akışta, `snapshots` aşamasına `late` yok, ölçünün ya da `late.after`'ın okuduğu nesne işe yarar) model de tutuyor.

### [x] A1.2 Ölçü SQL üretici (B) — bitti 2026-12-22
- `ports/flow_sql.py`, `adapters/outbound/sqlglot_flow.py`. Dayandığı deneme: `spike/measures/`, `evidence/measures-trial*.txt`; kurallar ve ölçü tanımları `ANALIZ.md` §5.4'ün sonunda. Üretici o dört kuralı uygular; denemenin kodu alınmaz.
- Her ölçü kaynağın lehçesinde bir toplam SELECT: sayılan nesne, stok, giriş, çıkış, geçişler, tutar, ortanca süre, geç payı; `snapshots` akışında yalnız sayılan ve stok. Anlar ve pencere sınırları **parametredir** (`:at`, `:from`, `:to`), metne yazılmaz; günlükten gelen değerler de (`becomes`).
- İfadeler (`counts`, `where`, ölçü) `sqlglot_dataset.py`'nin izinli listesinden geçer; onun saldırı girdileri bu üreticiye de verilir. Veritabanının bildirdiği adlar (boşluklu tablo) ADR 15'teki gibi tırnaklanır.
- Dört lehçe için metin (PostgreSQL, MySQL, T-SQL, Oracle); ortanca ve gün farkı her birinde ayrı. Birim testleri dünyaları DuckDB'de, entegrasyon testleri gerçek PostgreSQL ve MySQL/MariaDB'de çalıştırır (`-m integration`, CI'da koşar). SQL Server ve Oracle yalnız metin (dashboards Faz 4 ile aynı sınır).
- Ölçüt: üretilen sorgular `expected.yaml`'daki her sayıyı verir (üç akış); üretilen ile elle yazılmış hakem sorgusu aynı sonucu verir; her kural bir testle tutulur (kural çıkarılınca düşen sayı).
- Yüzde 90 bu görevde yok: dünyalarda yalnız ortanca var; onu taşıyan veri gelince eklenir.
- **Sonuç:** üç akışın 34 sayı kümesi DuckDB'de üretilen SQL'den çıkıyor ve hakem sorgularıyla aynı; tedarikin 18'i (siparişler 16, iş emirleri 2) gerçek PostgreSQL 16'da da. `expected.yaml` değişmedi. Anlar da günlük değerleri de bağlanıyor, metinde yoklar. Dört kuralın her biri testli; kural koddan çıkarılınca testi düşüyor. İzinli liste profilinkidir (`sqlglot_dataset.py`'nin denetçisi), ikincisi yazılmadı.
- **Koşmayan:** müşteri dünyasının gerçek MySQL testi yazıldı, bu ortamda MySQL olmadığı için koşmadı (CI'da koşacak). T-SQL ve Oracle yalnız metin.
- **Sonraya kalan:** sayıları henüz hiçbir şey sunmuyor. A1.3 `stages_cover` için sayılan nesneyi ayrı saymalı: üreticinin `counted`'ı aynı girişlerden okuyor, toplam kendiliğinden tutar. §5.3–5.4'te belirsiz çıkanlar `GUNLUK.md`'de.

### [x] A1.2b Sahibin dört kararı: bölüştürme, an, pencere, tarih (O) — bitti 2026-12-22
- Dayandığı deneme: `spike/decisions/` (`hand.yaml` denemeden önce commit edildi), `evidence/decisions-trial.txt`; kurallar, biçim ve varsayılanlar `ANALIZ.md` §5.4'ün sonunda.
- Model: `through.share` ve `match` bağında `share`; ölçüde `at` (nesne ve kolon listesi, sırayla); `late.after` liste olur; başka nesnedeki ölçü `at` olmadan reddedilir; aynı aşamaya iki `late` reddedilir (A1.2'den kalan).
- Üretici: tutar belgeyi yol boyunca paylaştırır ve yalnız `:at`'ten önce tarihlenmiş belgeyi sayar; `days` ve `late` `:from`, `:to` alır; `late` tarihsiz girişi dışarıda bırakır ve sayısını verir; ölçünün tarihsiz belgeleri ayrı bir sayıdır.
- Dünyalar: müşteri akışına faturadan okunan bir ölçü ve pay kolonları; `expected.yaml`'a `hand.yaml`'daki sayılar. Var olan sayıların hiçbiri değişmez.
- Ölçüt: `hand.yaml`'daki her sayı üretilen SQL'den çıkar (DuckDB; gerçek PostgreSQL ve MySQL'de dünyanın kendi akışı); dört lehçede metin.
- **Sonuç:** `hand.yaml`'ın kararlara göre olan bütün sayıları DuckDB'de üretilen SQL'den çıkıyor (`tests/flows/adapters/test_flow_decisions.py`). Bırakılan okumanın sayıları (`whole`, `today`) bilerek üretilmiyor. `expected.yaml`'da var olan hiçbir sayı değişmedi; müşteri 27, siparişler 22 sayı kümesi, her biri elle yazılmış hakem sorgusuyla. Her karar koddan çıkarılınca testi düşüyor.
- Gerçek PostgreSQL 16'da tedarik dünyası, bölünen teslimatlar ve ağırlığı sıfır satırlar koştu. **Koşmayan:** müşteri dünyasının gerçek MySQL testi (burada MySQL yok; CI'da koşacak). T-SQL ve Oracle yalnız metin.
- **Sonraya kalan:** kimseye gitmeyen payı A1.3 raporlar (`amount` söylemez). Yolların ortak başlayıp sonra ayrıldığı durumda §5.4'ün sözü yetmedi; seçilen okuma `GUNLUK.md`'de, sahibin onayına açık.

### [x] A1.3 Kontroller (O) — bitti 2026-12-22
- Dayandığı deneme: `spike/checks/` (`hand.yaml` denemeden önce commit edildi), `evidence/checks-trial.txt` ve `checks-trial-first-run.txt`; kontroller, eşikler ve tuzakların bugünkü yeri `ANALIZ.md` §5.9.
- `domain/flows/checks.py`, `application/flows/checker.py`; sorgular üreticide (`sqlglot_flow.py`), dört lehçede, değerler parametre. On üç kontrol: `has_objects`, `stages_cover`, `order_holds`, `link_fans`, `routes_reach`, `log_orphans`, `nobodys`, `excluded`, `unclaimed`, `undated`, `units`, `small_groups`, `clock_shift` (sabit dakika farkı; yaz saati A0.4 ile).
- `conserved` kontrol değildir (kendiliğinden tutar); üreticinin özellik testi olur.
- `stop` varken onaylanmaz (adıyla kabul edilmedikçe). Rapor dili dashboards'ınkiyle aynı.
- Dünyaların `expected.yaml`'ındaki `caught_by` bugünkü yere çekilir: bir kontrol, "üreticide olamaz", "yalnız info", "hiçbir şey". Sayılar değişmez.
- Ölçüt: `spike/checks/hand.yaml`'daki her sayı ve her "ne der" üretilen sorgudan çıkar; olduğu gibi tanımlarda warn ve stop yok; hiçbir şey göstermeyen iki tuzak adıyla raporlanır.
- **Sonuç:** `domain/flows/checks.py` (adlar ve notlama), `adapters/outbound/sqlglot_flow_checks.py` (sorgular; ayrı dosya, üreticinin kendi adımlarından yazılır), `application/flows/checker.py`. `hand.yaml`'daki her sayı ve her "ne der" DuckDB'de üretilen sorgudan çıkıyor (`tests/flows/adapters/test_flow_checks.py`); olduğu gibi tanımlarda warn ve stop yok. Sonuç ve rapor tipleri dashboards'ınki, değişmeden. Her kontrol kör edilince testi düşüyor. `expected.yaml`'da hiçbir sayı değişmedi, yalnız `caught_by`.
- Kaynağın yanıtlamadığı kontrol `stop`'tur ("nothing is known of it"), geçmiş sayılmaz ve adıyla kabul edilemez, yeniden sorulmalıdır; öteki kontroller sürer. Onaylayan yol (A1.5) raporun kendi `blocking`'ini değil, `domain/flows/checks.py`'dekini kullanmalı. Hatanın yalnız türü yazılır, metni değil: içinde değer olabilir.
- **Hiçbir şeyin göstermediği iki tuzak:** `cancelled_after_shipping` ve `draft_payment` (yazılmamış koşul). Yeri A5.5'in sorusu; ekran ve belge adıyla söylemeli (A2.5).
- Gerçek PostgreSQL 16'da tedarikin iki akışı ve bölünmüş teslimatlar koştu. **Koşmayan:** müşteri dünyasının gerçek MySQL testi (burada MySQL yok; CI'da koşacak). T-SQL ve Oracle yalnız metin.
- **Sonraya kalan:** raporu henüz hiçbir şey sunmuyor (A1.5). `clock_shift`'in farkını çağıran verir; saat dilimi ve yaz saati A0.4'te. Belirsiz çıkanlar `GUNLUK.md`'de.

### [x] A1.4 Depo, parmak izi, yerleşim (O) — bitti 2026-12-22
- Dayandığı deneme: `spike/store/` (`hand.yaml` denemeden önce commit edildi), `evidence/store-trial.txt`, `store-trial-first-run.txt` ve dört çizim; kurallar `ANALIZ.md` §5.6'nın sonunda.
- `domain/flows/layout.py`: baştan yerleşim ve "yalnız konumu olmayanı yerleştir"; saf, girdi aşamalar (tanımın sırasıyla) ve görülen geçişler. Ölçüt: iki dünyanın konumları `hand.yaml`'daki gibi; var olan konumlar verilince eski aşamalardan oynayan 0; üst üste binen 0.
- `ports/flow_store.py`, `adapters/outbound/flows/flow_store.py` (`FileProfileStore` kalıbı): yalnız onaylı tanım saklanır, parmak iziyle; aynı tanım yeniden kaydedilince yerine geçer; yalnız konumu değişen tanım onayını yitirmez (konum özetin dışında).
- Yeniden tanıma `domain/dashboards/fingerprint.py` ile, akışın okuduklarından (`touched`); dashboards'ın `reuse.py` kalıbı.
- `settings.flows.storage_path` (yalnız dosyadan ayarlanır; konsolun ayar kataloğu ve Türkçesi dahil). Servise bağlanması A1.5.
- **Sonuç:** `domain/flows/layout.py` (`laid_out`, `placed`, `moves_back`, `overlap`), `ports/flow_store.py`, `adapters/outbound/flows/flow_store.py`, `application/flows/reuse.py` (`fingerprint_here`, `reusable_here`). `hand.yaml`'daki her konum ve her sözcük ürün kodundan çıkıyor (`tests/flows/test_kept_and_known.py`); 50 aşamalı uydurma akışta oynayan ve üst üste binen 0, baştan yerleşim 0,1 ms. İlk koşunun yanlışı (araya giren kutunun komşularının üstüne binmesi) testle tutuluyor. Her kural kör edilince testi düşüyor.
- Yerleştirme rastgele konumlarla da sınandı (ızgara dışına sürüklenmiş olanlar dahil): var olan hiçbir konum değişmiyor, yeni aşama var olanın üstüne binmiyor. Bunun için "dolu şerit" yükseklikte de ölçülüyor: 240'tan yakın **ve** 120'den yakın.
- **Sonraya kalan (A1.5):** depoyu henüz hiçbir şey açmıyor, `settings.flows.storage_path`'i okuyan yok. Tanımı değişip yeniden onaylanan akışın eskisi de depoda kalır; aynı adlı iki akıştan hangisinin gösterileceğine A1.5 karar vermeli. İmajda ve Helm'de `./flows`'un kalıcı birimi yok (`./profiles`'ın da): kabı yenileyince gider, salt okunur kökte yazılamaz; yol `data` ya da `catalogs` altına verilmeli. Belirsiz çıkanlar `GUNLUK.md`'de.

### [x] A1.5 Servis, rotalar, komutlar (O) — bitti 2026-12-22
- Dayandığı denemeler: `spike/service/readonly_root.sh` ve `masking.py`, `evidence/service-readonly-root.txt` ve `service-masking.txt`; kararlar `ANALIZ.md` §5.10'un sonunda.
```
truejoin flow check   -d <db> -f akis.yaml
truejoin flow certify -d <db> -f akis.yaml [--by] [--accept KONTROL]
truejoin flow list
truejoin flow show    <ad>
GET  {api_prefix}/flows                      # bağlı veritabanına uyan onaylı akışlar
GET  {api_prefix}/flows/{ad}                 # tanım, konumlar, kanıt
GET  {api_prefix}/flows/{ad}/metrics?from=&to=   # tek pencere; grain A2.4'te
```
- `application/flows/service.py`; `bootstrap.py`'de bağlanır. Depo varsayılanı `./data/flows` (salt okunur kökte yazılabilir yer).
- Onay: kontroller koşar, `domain/flows/checks.py::blocking` engelliyorsa onaylanmaz; parmak izi alınır; konumu olmayan aşamalar yerleştirilir; saklanır; aynı adlı öteki kayıtlar kaldırılır.
- Okuma: depodan onaylı tanım (taslak okunan dosya reddedilir), parmak izi bağlı veritabanına uymuyorsa ret ("şema değişti, yeniden onaylayın"), ölçü başına bir toplam sorgu kaynakta. DuckDB'ye tablo yüklenmez.
- `flows` ayrılmış veritabanı adı olur.
- Yetki: akışın okuduğu her tabloyu satır kuralı ve maske olmadan okuyabilen çağıran; öteki reddedilir (G6). Üretimde kimlik doğrulama kapalıysa rotalar açılmaz.
- Her okuma ve her onay bir denetim olayı (yalnız adlar ve sayılar).
- Küçük grup: `settings.flows.min_group`'un (5) altındaki sayı rotadan sayı olarak çıkmaz (G7). Koruma değil gösterim kuralı; belgede öyle yazar.
- İmajın duman testi: salt okunur kökte bir akış onaylanır, listelenir, sayıları okunur.
- **Sonuç:** `application/flows/service.py` (`Flows`), `domain/flows/figures.py` (küçük grup kuralı tek yerde), `http/routes/flows.py`, `cli/flows.py`; `bootstrap._flows` bağlar. Üç rota yalnız okur; onay komutla. Her kural kör edilince testi düşüyor (`GUNLUK.md`). Tutarın kaç nesneyle ilgili olduğu üreticinin yeni kolonu (`objects`): aşamada duranların değil, tutarda payı olanların sayısı.
- Aynı anda en çok iki okuma (`READS_AT_ONCE`), sıradaki beş saniye bekler ve 429 alır. Bir okumanın kaynağa yükü **ölçülmedi**.
- Duman testine beş kontrol eklendi (29 oldu). İmajın kendisi burada kurulamadı; aynı betik, elle kurulan salt okunur kökte, kullanıcı 1000 ile, gerçek PostgreSQL 16'ya karşı koştu: 29'un 29'u. **İmajla CI'da koşacak.**
- **Sonraya kalan:** saat dilimi (A0.4; fark bugün 0 ve komut bunu söylüyor), `grain` ve yükün ölçümü (A2.4), ekran ve HTTP'den onay (A2/A5), README ve `llms.txt` satırları (A2.5). Sahibin kararını bekleyenler `GUNLUK.md`'de.

**🛑 Kontrol noktası 1.** İki dünyada bütün ölçüler elle hesaplananla aynı, DuckDB çiftinde ve gerçek PostgreSQL + MariaDB'de. DuckDB'ye yüklenen tablo: 0.

Durum (2026-12-22): servisten, `min_group` 1 ile, `expected.yaml`'daki her sayı kümesi.

| Koşu | Sonuç |
|---|---|
| DuckDB çifti | tedarik 24'ün 24'ü (siparişler 22, iş emirleri 2), müşteri 27'nin 27'si |
| Gerçek PostgreSQL 16, tedarik (test) | 24'ün 24'ü; analitik depoda tablo 0 |
| Gerçek PostgreSQL 16, müşteri (PostgreSQL'e çevrilerek, elle, test değil) | 27'nin 27'si |
| Gerçek MySQL 8, müşteri (test) | CI'da geçti: `test_served_real.py` 3'ün 3'ü, `test_flow_sql_real.py` 10'un 10'u, atlanan yok (Actions koşusu `51223608424`, `690429f`; önce PR #25'in koşusunda) |
| Gerçek MariaDB | **koşmadı**, CI'da da yok: test düzeni MySQL kabını kullanıyor; `WARP_MYSQL_HOST` ile bir MariaDB gösterilirse aynı test onda koşar |

Kontrol noktası MySQL koşusu CI'da görülünce **kapandı** (2026-12-23). MariaDB koşmadı.

**Faz sonu doğrulaması (kural 12):** ✅ yapıldı (2026-12-22/23). Rapor `evidence/phase-a1.md`: 1 yüksek güvenlik bulgusu, 2 önemli, 6 küçük, 3 tutarsızlık; PR #27, #28, #29 ile kapandı. S1 (maskeleme açıkken akışların herkese kapalı olması) sahibin kararı ve denemeyle kapandı (2026-12-23): maske, yalnız okuduğu kolon maskeli olan akışı kapatır.

---

## Faz A1T: İnce ayarlar — sektöre ve firmaya göre (G28)

Sahibinin gerekliliği (2026-12-22). Öneri `ANALIZ.md` §5.11'de; denenmedi. A1'in faz sonu bulguları kapandıktan sonra başlar (aynı gün kuralı bu ayarların üstüne oturduğu için).

### [x] A1T.0 Deneme: hangi ayar, hangi değer, hangi sayı (O) — yapıldı 2026-12-23; liste onaylandı
- §5.11'deki aday ayarların her değeri için iki dünyada sayılar **elle** çıkarılır ve denemeden önce commit edilir; deneme aynılarını tanımdan kurar (`spike/tuning/`). Tutmayan değer "tutmadı" diye yazılır ve yapılmaz.
- `rules` bloğunun ve ön ayar dosyasının biçimi üç gerçek örnekle sınanır: bir üretim, bir perakende, bir hizmet firması için elle yazılmış ön ayar; "tahmin edilecek bir şey kalmadı mı".
- Ölçüt: `rules` yazmayan tanım bugünkü sayıları verir; her ayar değeri en az bir sayıyı değiştirir (değiştirmeyen ayar sınanmamıştır: veri eklenir).
- **🛑** İlk sürüme girecek ayarların listesi, denemenin sonucuyla sahibine gelir.
- **Sonuç** (`ANALIZ.md` §5.11 "Deneme", `evidence/tuning-trial.txt`): yedi ayarın on iki değeri iki dünyada elle çıkarılan sayıları birebir verdi; biçim ve özet tuttu; üç ön ayar değerleri bir arada tuttu. **Sahibi onayladı (2026-12-23):** `entry`, `backdated`, `days` (elapsed, calendar), `due_day`, `grace_days`, `shared` (by_line, equal). Dışarıda: `shared = undivided` (bilinen yanlış toplam), `re_entry = counted` (bulgu 7'yi geri getirir), `days = business`.

### [x] A1T.1 Model ve üretici (B) — yapıldı 2026-12-23 (`feat/a1t.1-flow-rules`); kanıt `evidence/tuning-build.txt`, `spike/tuning/together.yaml`
- `rules` tanımın parçası, özetin içinde; kapalı değer kümeleri; ön ayarın çözülmesi (ad ve çözülmüş değerler saklanır). Üretici her değeri dört lehçede yazar.
- Ölçüt: denemenin el sayıları üretilen SQL'den çıkar; kural değişince özet değişir ve akış yeniden onay ister; ön ayar dosyası değişince onaylı akışın sayıları değişmez.

### [x] A1T.2 Ön ayarlar, denetim eşikleri, görünürlük (O) — yapıldı 2026-12-23 (`feat/a1t.2-presets`); kanıt `evidence/presets-trial.txt`, `evidence/presets-build.txt`. Paketteki üç ön ayar sahibin kararıyla örnek olarak duruyor.
- Sektör ön ayarları pakette (dashboards'ın `patterns/` kalıbı), firmanınki `settings.flows.presets_path` altında; `truejoin flow presets` listeler.
- Denetim eşikleri `settings.flows.checks.*` (konsoldan, Türkçesiyle).
- `GET /flows/{ad}` ve `flow show` yürürlükteki kuralları ve kaynağını söyler; belge (`docs/docs/flows.md`) her ayarı bir örnekle anlatır.

**Faz sonu doğrulaması (kural 12):** ✅ yapıldı (2026-12-23). Rapor `evidence/phase-a1t.md`: iki güvenlik açığı (maskelemenin sessizce kapanması), bir orta güvenlik bulgusu, 3 önemli, 8 küçük bulgu, 3 tutarsızlık; PR #35–#40 ile kapandı. Sahibinin kararını bekleyenler raporun 6. bölümünde: kaybolan depo dosyası, `kept` iken `order_holds`'un durdurması, dashboards'ta maskeleme.

---

## Faz A2: Ekran

### [x] A2.0 Ekran eşikleri ve tasarım onayı (K) 🛑
- **Eşikler onaylandı (2026-12-22). Tasarım onaylandı (2026-12-23):** genel durum panosu, `ANALIZ.md` §5.6 ve `evidence/design/dashboard.html`. Sahibin aynı günkü iki kararı: soyut görünüm **B yolu** (aşamaya `place`); ortalama çizgisi **yalnız bir şeyin çıktığı yerlerde**.
- Eşikler `bench/flows/thresholds.yaml`'a, ölçümden önce:

| Ölçü | Eşik |
|---|---|
| CSP ihlali | 0 |
| Tanım + ilk ölçüler ekranda (50 aşama) | ≤ 2 sn |
| p95 kare süresi, 1.000 jeton, sahibin makinesi | ≤ 33 ms |
| `prefers-reduced-motion` açıkken hareket eden öğe | 0 |
| Klavyeyle ulaşılamayan aşama | 0 |

- İzometrik görünüm kapsam dışı (varsayılan).

### [x] A2.0a Panonun sunucudan istedikleri: denemeler (K)
Onaylanan pano, rotaların bugün vermediği üç şey ister. Her biri yapımdan önce denenir (kural 11); eşikler ölçümden önce yazıldı.
- **Geçişlerin sırası.** `/metrics` geçişleri her çağrıda aynı sırayla vermiyor (tasarım denemesinin bulgusu). Düzeltme kendi PR'ında, önce başarısız olan testle: `fix/flow-transitions-order` (PR #43). ✔
- **Yerler (B yolu).** `spike/places/THRESHOLDS.md`, `hand.yaml`: girişler yere çevrilir, art arda aynı yere düşenlerin ilki kalır; eklenen bir adımdır. ✔ Tuttu (dört lehçe eşiği Oracle'ın gün sayısında yazıldığı gibi tutmadı; gerçek Oracle'da yapımda denenir).
- **Geçmiş.** `spike/history/THRESHOLDS.md`: sekiz haftanın sayıları kaç çağrıyla ve ne sürede. ✔ Ölçüldü, **eşikler tutmadı**: süreyi ifade sayısı belirliyor.
- **Tek ifade.** `spike/single/THRESHOLDS.md`: bütün sayılar adımları paylaşan tek ifadede. ✔ Dört eşik tuttu (PostgreSQL).

### [x] A2.0b Adımların adları (K, B)
- **Sahibi onayladı (2026-12-24).** Deneme tuttu (`spike/step-names/THRESHOLDS.md`, `evidence/step-names-trial.txt`): adımlar `tj_` ile başlar; 288 ifadenin satırları aynı; adı eski bir adım adı olan 24 tablonun 24'ü doğru okunuyor. Yapıldı (PR #46).
- PR #45 adım adını taşıyan tabloyu reddediyor (`documents`, `visits`, `moves` gibi olağan adlar dahil; görünümden okuma yok). Öneri: adımlara hiçbir tablonun taşımayacağı adlar vermek. Her ifadenin metni değişir, hiçbir sayı değişmez; eşikleri önce yazılarak denenir (iki dünya ve elle durumlar, dört lehçe: sayılar aynı; bayt bayt tutan testlerin yeni özetleri).

### [x] A2.2a Yerlerin konumu ve simge adları (B)
- ✔ (PR #50, `feat/a2.2a-place-layout`) `Layout.place_positions` (aşamalarınkiyle aynı işlevlerle, aynı biçimde saklanır) ve `Layout.icons` (aşama ya da yer adından Carbon simge adına; `domain/flows/icons.py`'deki 32 adlık kapalı liste). Görünüştür: özete girmez, yeniden onay istemez.
- Bırakılan: dosyadan çıkarılan simge, onaylı akış durdukça geri gelir (başka bir adla değiştirilebilir, kaldırılamaz); olmayan bir aşamanın ya da yerin konumu reddedilmez, sessizce atılır (aşamalar için bugün de böyle).

### [x] A2.1 Yerleşim gerçek akışlarda (K)
- **Denendi (2026-12-24, `spike/layout-places/THRESHOLDS.md`).** Düz çizgi ölçüsünde dagre daha iyi (müşteri dünyasında 2'ye 0) ve eşik gereği sahibine gitti; **sahibi öneriyi onayladı (2026-12-24): sunucunun yerleşimi ve Y1 kalır, dagre alınmaz**; Y1 için yazılan eşikler tutmadı. Panonun yönlendirilmiş çiziminde sunucunun yerleşimi kutuların üstünden geçmiyor (göz kararı, iki çizim `evidence/layout-places/`). Öneri: sunucunun yerleşimi ve Y1 kalsın, dagre alınmasın.
- A1.0'ın iki dünyasında `layout.py`'nin çıktısı ile dagre'ninki (MIT; `spike/` düzeniyle) yan yana: kesişme sayısı ve geri dönen kenarların okunurluğu. dagre belirgin iyiyse (kesişme ≥ 1,5 kat az) vendor kararı sahibine gelir; değilse sunucudaki yerleşim kalır. ELK aday değildir (kural 8).
- Yer görünümünün yerleşimi: yerlerin konumu aşamalarınkinden mi türer, ayrı mı saklanır; yan şeritteki yerler (kayıp, iptal) ve geri dönen şerit, müşteri dünyasında çizilerek.

### [x] A2.1a Yerler ve geçmiş: yapım (B)
A2.0a'nın denemeleri neyi doğruladıysa o yapılır; her biri kendi PR'ında.
- Tanımda `place` (özet, denetimler, `flow show`, kılavuz); derleyicide yer adımı (dört lehçe, `hand.yaml`); rotada yer görünümü. ✔ PR #44.
- ✔ (PR #47, `feat/a2.1a-one-statement`) **Bir okumaya bir ifade** (`spike/single/`: PostgreSQL'de ilk görüntü 7,2 sn yerine 1,5 sn): derleyici bir okumanın sayılarını adımları paylaşan tek ifadede yazar. `CLAUDE.md`'deki "one aggregate a figure" kuralını değiştirir: **sahibi onayladı (2026-12-24)**. MySQL, Oracle ve SQL Server'da ölçülür; kazanç olmayan motorda bugünkü yol kalır.
- ✔ (PR #51, `feat/a2.1a-fallback-memory`) Düşüş, veritabanı, tanım ve görünüm için 10 dakika hatırlanıyor; deneme dört eşiği de tuttu. **Sahibi onayladı (2026-12-24), denendi ve yapıldı:** yalnız beklenmiş düşüş hatırlanır: bekleme süresinin dolması, ya da en az 1 sn beklendikten sonra gelen hata (sunucunun kendi sınırı gibi). Hemen gelen hata hatırlanmaz. Onaylanan "yalnız zaman aşımı"ndan ayrıldığı yer ikinci kısımdır; deneme onsuz kuralın sunucunun kestiği ifadeyi her okumada 2 sn beklediğini gösterdi (`spike/fallback-kinds/THRESHOLDS.md`).
- (Eski madde) **Sahibi denenmesini onayladı (2026-12-24; `spike/fallback-memory/THRESHOLDS.md`):** tek ifadeyi hiç bitirmeyen kaynakta her okuma, bugünkü yola düşmeden önce bekleme süresi kadar (30 sn'ye kadar) fazla sürer ve servis bunu hatırlamaz. Öneri: bir kaynak için düşüşü bir süre hatırlamak; denenmedi.
- ✔ (PR #48, `feat/a2.1a-history`) Geçmiş: sekiz an bir ifadede (bekleyen, sayılan, giren), `GET …/flows/{ad}/history`; pano onu ilk görüntüden sonra doldurur. Tutar ve gecikmenin geçmişi ayrı iş.

### [x] A2.2 Çizim: genel durum panosu (B)
- **Yapıldı (2026-12-24, `feat/a2.2-flow-dashboard`, PR #52):** konsolun beşinci ekranı `#flows/<ad>`. Beş eşik tuttu (`evidence/screen/measure.txt`); 510 sayı rotalarla karşılaştırıldı, farklı yok. Onaylanan tasarımdan farklar ve rotaların eksikleri PR'da ve günlükte.
- **Hedef (A2.2b; sahibi onayladı 2026-12-24, denendi, yapıldı; `feat/a2.2b-goal`, PR #53):** tanım bir aşamayı `goal` olarak söyler. Varan = o aşamanın girişi; bekleyen = tanımın sırasında hedeften önce yazılmış aşamalarda duranların tutarı, tek sayı. İkisi de yalnız aşama görünümünün yanıtında; yeni SQL ifadesi yok. Ekranda onaylanan tasarımın iki kutusu geri geldi ("Reached delivered", "Before delivered: amount"). Deneme altı eşiği de tuttu (`spike/goal/THRESHOLDS.md`).
- `console/flows.js`; görünüm `page("flows", …)` ile kaydolur, adresi `#flows/<ad>`. `ontology.js`'in `svg()` yardımcısı ve kenar sınıfları ortak dosyaya alınır.
- Onaylanan tasarım (`evidence/design/dashboard.html`) konsolun diliyle: üst sıra (dört sayı ve çizgileri), tuval (simgeli yerler, kalınlığı geçen nesne olan şeritler, her nesne bir nokta ya da lejantta söylenen kadar nesne), her yerde son sekiz haftanın bekleyeni ve, bir şeyin çıktığı yerde, ortalaması; yer × hafta tablosu (zaman denetimi); seçili yerin sayıları ve içindeki adımlar. Yeri olmayan akışta aşamalar yer gibi çizilir.
- Eşiğin altındaki sayı `< n` diye yazılır; şeridin kalınlığı ve noktalar ondan çıkarılamaz biçimde çizilir (en ince şerit, nokta yok).
- Simgeler Carbon'un simge setinden: `scripts/vendor_carbon.py`'ye eklenir, yeniden vendor edilir; bir yerin simgesi tanımda adıyla söylenir (kapalı liste), söylenmezse simgesiz çizilir.
- Kılavuz bölümü (`guide.js`) ve Türkçesi **bu PR'da**: `test_console_guide.py` her `page()` için onu kapsayan bir bölüm ister.
- Satır içi stil yok (CSP); renkler Carbon tema değişkenlerinden, açık ve koyu; pano sistemin temasını izler.
- Bitmeden Design Slop Cop (`spike/design/slopcop.mjs`, `e2fab6c`) ile denetlenir; bırakılan bayrak nedeniyle yazılır.

### [x] A2.3 Konumu saklama (O)
- Sürükle ve "konumu sakla": `PUT {api_prefix}/flows/{ad}/layout` (`admin`). Onayı düşürmez; denetim kaydına yazılır.
- **Yapıldı (2026-12-24, `feat/a2.3-saved-positions`, PR #54):** saklanan konum onaylı dosyanın yanında ayrı dosyada durur (`<ad>.layout.json`), onaylı dosyaya dokunulmaz; sahibi denemeden sonra bu yolu ve `DELETE`'i (onaylandığı gibi çiz) onayladı (`spike/redraw/THRESHOLDS.md`). `PUT`/`DELETE …/layout`, `admin` ve akışın okunabilirliği gerekir; her biri denetim kaydına ad ve sayıyla yazılır. Ekranda yöneticiye "Arrange" kipi: işaretçiyle ve ok tuşlarıyla taşıma, sakla, vazgeç, onaylandığı gibi. Düzenlemenin dört eşiği ve ekranın beş eşiği tuttu (`evidence/screen/measure-arranging-quiet.txt`).

### [x] A2.4 Zaman (O)
- Pencere seçimi (son 30 gün dışında bir aralık) ve hafta dışındaki kovalar (gün, ay). Haftaların oynatılması A2.2'nin tablosundadır; oynatma tarayıcıda yalnız kovalar arasında geçiştir.
- **Yapıldı (2026-12-24, `feat/a2.4-time`, PR #55):** pencere iki tarihle seçilir ve sonu bir gündür (varsayılan: bugünle biten 30 gün); sekiz kova gün, hafta ya da takvim ayıdır ve pencerenin sonunda biter; rotada `/history?unit=days|months` (ifade değişmedi). Deneme: `spike/time/THRESHOLDS.md` (T4'ün 53 anlık kısmı tutmadı: 7,30 sn, sekiz haftanın 3,33 katı; ekran sekiz an ister). Ekranın dört zaman eşiği ve önceki dokuz eşik tuttu (`evidence/screen/measure-time-quiet.txt`). Sınırlama: gün ve ay veritabanı saatinin günü ve ayıdır.

### [x] A2.5 Belgeler (O)
- `docs/docs/flows.md`, README yetenek satırı ("deneysel"), iki `llms.txt`, CHANGELOG. `mkdocs build --strict`. Kılavuz bölümü ekranı değiştiren her PR'da güncellenir (A2.2–A2.4).
- **Sonuç (2026-12-24, `docs/a2.5-flows`):** `docs/docs/flows.md` baştan sona koda karşı okundu; eskiyen cümleler düzeltildi (ekranın yazdığı tek şey, hangi motorda neyin sınandığı, yer görünümünün adım adları, çizgisi olmayan kutular). README'de akışlar yetenek satırı ve konsol satırı "deneysel", Türkçe özet beş ekranı söylüyor; iki `llms.txt`'e akışlar eklendi; CHANGELOG ve `CLAUDE.md`'de eskiyen yerler düzeltildi. Konsol kılavuzunun akış bölümü koda uyuyordu, değişmedi. SQL Server'da akışları soran bir test yok; Oracle'da yalnız küçük örnekler var.

### [x] A2.6 Duman testi (O)
- `spike/run.py` düzeniyle: konsol gerçek CSP'siyle açılır, akış çizilir, ihlal sayısı ve kare süresi okunur. `-m integration` altında; CI'da tarayıcı yoksa atlanır.
- **Yapıldı (2026-12-24, `feat/a2.6-screen-smoke`, PR #57):** `tests/flows/integration/test_screen_smoke.py`. Tarayıcıyı Node ve Playwright yerine Python sürer: kilit dosyasındaki `websockets` ile Chrome'un kendi protokolü; yeni paket yok. Önce denendi (`spike/smoke/THRESHOLDS.md`, `evidence/smoke-trial.txt`): sekiz eşik tuttu, biri ilk koşudan sonra eklendi (Chrome kendi güncelleme sunucusunu aradı; artık 127.0.0.1 dışına çıkamıyor). Test ürünü olduğu gibi koşturur (`truejoin serve`, kimlik doğrulama açık, gerçek PostgreSQL), akışı açar ve şunları tutar: kutu sayısı ve ilk sayı rotanınkiyle aynı, CSP ihlali 0, betik hatası 0, sunucu dışına istek 0, iki saniyede en az 30 kare. Kare süresi yazılır, eşik olarak tutulmaz (eşik sahibin makinesi ve 1.000 nokta için). Tarayıcı yoksa atlanır; `TRUEJOIN_REQUIRE_BROWSER=1` atlamayı başarısızlık yapar. CI'da koştu ve geçti (PR #57'nin ilk koşusu, `938acd8`: koşucuda Chrome var, korumalı alanıyla açılıyor); CI artık tarayıcıyı zorunlu tutuyor. Tarayıcı ortamdaki vekili kullanmaz (`--no-proxy-server`, `test_browser_stays_here.py`): 127.0.0.1 dışında hiçbir ada ulaşamaz.

**🛑 Kontrol noktası 2, ilk gösterilebilir sürüm.** Sahibi ekranı iki dünyada görür; A2.0 eşikleri raporlanır.

**Faz sonu doğrulaması (kural 12):** entegrasyon, sistemin tamamı, kod incelemesi, güvenlik denetimi; rapor `evidence/phase-a2.md`. Rapor depoya girmeden sıradaki faza başlanmaz.

---

## Faz A3: Superset'e iniş, Truejoin üzerinden

`ANALIZ.md` §3b'deki deneme tuttu: Superset Truejoin'e bağlanınca her kullanıcı kendi satırlarını gördü, kişisel kolon maskeli geldi ve okumalar denetim kaydına soranın adıyla düştü. Bu faz onu ürüne taşır. Kural 11: her görev kendi denemesiyle başlar.

### [x] A3.0 Deneme: Superset Truejoin üzerinden okur (O) — 2026-12-22
- Superset 6.1.0 kendi sanal ortamında, Truejoin kaynaktan, PostgreSQL 16; betikler `spike/superset/`, kanıt `evidence/`.
- Aynı soru: `ayse` 350,00, `burak` 999,00, `admin` 1.349,00; `tc_kimlik` maskeli; anahtarı olmayan kullanıcı reddedildi; 33 denetim olayının 11'i `ayse`, 9'u `burak`.
- **Bulunan açık:** Superset'in sonuç önbelleği açıkken varsayılan ayarla ikinci kullanıcı birincinin satırlarını aldı. `CACHE_IMPERSONATION` ve bağlantıda `impersonate_user` birlikte açılınca almadı (G25).
- Göstermedikleri `ANALIZ.md` §3b'nin sonunda: kimlik bir anahtar tablosuyla taklit edildi; gömülü panel, zaman dilimi, SQL Lab, raporlar ve yük denenmedi.

### [ ] A3.1 Kimlik: kişi Truejoin'e nasıl taşınır (B) 🛑
- **İki yolun denenmesi onaylandı (2026-12-22).** Seçim, denemenin kanıtıyla sahibine gelince yapılır.
- İki yol denenir, kanıtıyla sahibine gelinir: (a) aynı kimlik sağlayıcının jetonu Superset'ten Truejoin'e geçer; (b) güvenilen bir Superset hesabı, adı verilen kişi adına sorar.
- (b) yeni bir yetkidir ("başkası adına sorma") ve anahtar kuralını (`domain/governance/keys.py`) etkiler: ADR ister. Denetim olayı hem kişiyi hem aracıyı söylemeli.
- Ölçüt: anahtar tablosu olmadan §3b'nin tablosu aynı çıkar; Superset hesabı ele geçirilse bile kimsenin göremediği satır görülmez.

### [ ] A3.2 Gömülü panelde kimlik (O)
- Misafir jetonundaki kullanıcı adı `DB_CONNECTION_MUTATOR`'a geliyor mu; jeton verebilen en dar rol (dashboards F1.9 yöntemi); Superset'in kendi çerçeve politikası; konsolun CSP'si yalnız `frame-src` eklenmiş haliyle.
- Tıklanan aşama ve tarih aralığının dashboard filtresine geçişi: en az iki yol denenir.
- Kanıt: iki kullanıcının konsolda açtığı aynı panelin görüntüleri.

### [ ] A3.3 Sürücü paketi (B)
- Ayrı dağıtım (`integrations/superset/`): `truejoin`'i içe aktarmaz, SQLAlchemy 1.4 ile çalışır, Superset'in ortamına kurulur. Apache-2.0.
- Denemedeki eksikler: tablo listesi ve kolonlar, parametreler, hata eşlemesi, Superset için motor tanımı (zaman dilimi, tarih işlevleri DuckDB lehçesinde).
- Truejoin tarafı: `/olap/query` cevabında kolon tipleri (bugün yalnız adlar).
- Test: Superset'in kendi ortamında, `-m integration`; Superset'in ürettiği SQL biçimlerinden bir küme Truejoin'in doğrulayıcısından geçer (zaman dilimli, filtreli, sıralı, sayfalı).

### [ ] A3.4 Önbellek koruması (O)
- Truejoin, Superset'e yayınlamadan ve paneli açmadan önce korumayı **sınar**: aynı soruyu iki kimlikle sorar; cevaplar aynı önbellekten geliyorsa yayınlamaz ve nedenini söyler. Ayarı okumak yetmez: denemede bayrak açık, bağlantı ayarı kapalıyken de sızdı.
- Test: §3b'nin üç ayarı `tests/dashboards/fake_superset.py` üzerinde ve gerçek Superset'te.

### [ ] A3.5 Yayın: profil Truejoin bağlantısına (O)
- ADR 16'nın paketi bugün kaynağın lehçesinde ve kaynağa bağlı bir dataset yazar. `through` modunda dataset Truejoin bağlantısına bağlanır; ifadeler DuckDB lehçesine çevrilir, çevrilemeyen söylenir.
- Doğrudan yol olduğu gibi kalır; hangisinin kullanıldığı yayın planında ve panelde yazar.

### [ ] A3.6 Panel ve CSP (O)
- Aşama kartında "Superset'te aç"; panelin başında okumanın yolu. `frame-src` yalnız `superset.url`'in kökeni; test başlığı sabitler. Üretimde `http://` Superset ile panel kapalı.

### [ ] A3.7 Tek kurulum (O)
- Compose'da ve Helm'de isteğe bağlı Superset: sürücü kurulu, bağlantı Truejoin'e, iki önbellek ayarı açık, kimlik A3.1'in seçtiği yolla. `scripts/dashboard-demo` bunun başlangıcı.
- Superset ayrı bir süreçtir (ADR 10 değişmez); Truejoin onu kurar ve sınar, içine almaz.

### [ ] A3.8 Gerçek Superset testi (O)
- `tests/dashboards/integration` düzeninde: iki kimlik, aynı panel; önbellek açık; süresi dolan kimlik; Truejoin'in tanımadığı kullanıcı.

**🛑 Kontrol noktası 3.** Kuralları farklı iki kişi aynı paneli açar: toplamlar Truejoin'in doğrudan verdikleriyle aynı, önbellek açıkken de; denetim kaydında iki okuma da kendi adlarıyla.

**Faz sonu doğrulaması (kural 12):** entegrasyon, sistemin tamamı, kod incelemesi, güvenlik denetimi; rapor `evidence/phase-a3.md`. Rapor depoya girmeden sıradaki faza başlanmaz.

---

## Faz A4: Canlı değerler

### [ ] A4.0 Eşikler ve yük ölçüm düzeni (K)
`bench/flows/thresholds.yaml`'a, ölçümden önce:

| Ölçü | Eşik |
|---|---|
| Kaynaktaki değişikliğin ekrana gelmesi | ≤ yenileme aralığı + 2 sn |
| Bir yenilemenin kaynaktaki toplam sorgu süresi | ≤ aralığın %10'u |
| Yeniden bağlanmada kaybolan ya da iki kez uygulanan delta | 0 |
| 50 abone açıkken bir yenilemenin yayın süresi | ≤ 1 sn |
| Kilit tutan akış bağlantısı | 0 |

### [ ] A4.1 `FlowFeed` portu (O)
- `ports/flow_feed.py` (yayınla, abone ol, son `seq`); `adapters/outbound/flows/inproc_feed.py`. Yavaş abone yayını bekletmez: kuyruğu dolan abone düşürülür ve yeniden bağlanınca `snapshot` alır.

### [ ] A4.2 Zamanlanmış toplama (B)
- `application/flows/feed.py`: `Scheduler` ile her `flows.refresh_interval`'da ölçü sorguları; öncekiyle fark → `delta`. Alt sınır ve eşzamanlılık sınırı ayarda (G3); izlenen tarih kolonunda dizin yoksa `check` uyarır.
- Her N yenilemede tam yeniden hesap (G16).
- `snapshots` türü için sayıların kaydı: `flows.storage_path` altında, `flows.keep_days` ile. Yalnız sayılar (varsayılan).
- Tanımın bilmediği durum değeri ya da bağ → `unknown`.
- Kaynak okunamazsa `stale`; sunucu düşmez.

### [ ] A4.3 Akış ucu (O)
- `GET {api_prefix}/flows/{ad}/feed`, `text/event-stream`; iletiler `domain/flows/messages.py` (`ANALIZ.md` §5.5). 15 sn kalp atışı.
- `Last-Event-ID` ya da `?after=seq` ile yeniden bağlanma; `seq` yenileme anından türer, süreçten bağımsız (G22).
- Kimlik süresi dolunca bağlantı kapanır (G13). Abonelik açılışı ve kapanışı denetim kaydına.
- Akış ucu DuckDB kilidini tutmaz (G14); testi `tests/e2e/test_one_process.py` yanında.

### [ ] A4.4 Konsol (B)
- `fetch` + akış okuyucu (`EventSource` değil); jeton bitmeden `freshToken()` ile yeniden bağlanma.
- Jetonlar: sayısı ve hızı sunucudan; en çok 1.000; lejantta bir jetonun kaç nesne ettiği.
- `unknown` kesik çizgiyle ve "onaysız" etiketiyle; `stale` ekranda son iyi anın zamanıyla.
- `prefers-reduced-motion`: jeton yok, sayılar güncellenir.

### [ ] A4.5 Vekil ve Helm (K)
- `docker/nginx/nginx.conf`: akış ucu için `proxy_buffering off` ve uzun okuma süresi olan `location`. Helm değerleri ve `helm/snapshots`.

### [ ] A4.6 Ölçüm (O)
- A4.0 eşikleri; yük gerçek PostgreSQL'de 1 ve 5 milyon satırla (dashboards F4.3'ün üreteci gelince onunla). Sonuç `bench/flows/README.md` ve `GUNLUK.md`.

**🛑 Kontrol noktası 4.** Eşikler tutmuyorsa: aralık mı uzar, ölçü mü sadeleşir, CDC mi gerekir? Sahibiyle karar.

**Faz sonu doğrulaması (kural 12):** entegrasyon, sistemin tamamı, kod incelemesi, güvenlik denetimi; rapor `evidence/phase-a4.md`. Rapor depoya girmeden sıradaki faza başlanmaz.

---

## Faz A5: Otomatik keşif

### [ ] A5.0 Ölçüm düzeni ve eşikler, koddan önce (O)
- `bench/flows/score.py`: öneriyi elle yazılmış tanımla **verdikleri sayılar üzerinden** karşılaştırır.
- En az üç **ayrılmış dünya**, geliştiricinin okumadığı (dashboards `unseen/` düzeni); keşif kodu ve testleri o klasörü okuyamaz (test).
- Eşikler:

| Ölçü | Eşik |
|---|---|
| Beklenen nesne tabloları ilk 5 adayda | her şemada |
| Belgeler arası bağ doğru | ≥ %90 |
| Aşama doğru (hangi tarih ya da değer hangi aşama) | ≥ %80 |
| Yanlış ama işaretlenmemiş | 0 |
| Soru, nesne başına | ≤ 3 (anahtar bildiren), ≤ 6 (bildirmeyen) |
| `conserved` ve `stages_cover` tutan öneri | hepsi |
| Onaysız gösterim | **yasak** |

### [ ] A5.1 Nesne adayları (O)
- `application/flows/discovery.py`: `dashboards/discovery.py`'nin `survey()`'i bir akışta birden çok belge sunacak biçimde kullanılır. Aday: tarihi olan ve başka bir belgeye bağlanan ya da durum taşıyan tablo.

### [ ] A5.2 Aşama adayları (O)
- `milestones`: bir tablonun iş tarihleri; sıra veriden (bir tarihin ötekinden önce geldiği satır payı). Geleceğe uzanan tarih aşama değil, söz verilen tarihtir (`late` adayı).
- `snapshots`: durum kolonu `reconciliation._states` ile; hangi değerin hangi aşama olduğu sorulur.

### [ ] A5.3 Belgeler arası bağ (B)
- Kanıt sırası: bildirilmiş anahtar; iki belgeyi bağlayan ara tablo; onaylı kataloğun doğrulanmış ilişkisi; kalanı ADR 17 listesiyle sorulur (`linking.py`).
- Bölünme ve birleşme: bağın iki yöndeki çokluğu veriden ölçülür ve tanıma yazılır.

### [ ] A5.4 Günlük tablosu adayları (O)
- `history`: bir nesnenin anahtarını, bir an ve iki değer taşıyan tablo. Aday listesi veriden; hangisinin günlük olduğu sorulur.

### [ ] A5.5 Sorular ve tek onay (B)
```
truejoin flow auto -d <db> [-o dosya] [--lang] [--by] [--no-input]
```
- Sorular seçenekli ve etkisiyle ("bu bağla 412 siparişin 398'i bir sevkiyata ulaşıyor").
- Tek ekran: nesneler, bağlar, aşamalar, her birinin kanıtı; kontroller. Konsolda `#admin/flows`, dashboard yürüyüşünün kuralıyla (sunucu konuşma tutmaz, uymayan adım 409).

### [ ] A5.6 Yeniden tanıma (K)
- Parmak izi tutan onaylı tanım taslak olarak uygulanır, kontroller bu veride koşar, tek onay.

### [ ] A5.7 Ayrılmış dünyalarda tek çalıştırma (O)
- Keşif dondurulur, bir kez koşulur, sonuç olduğu gibi yazılır.

**🛑 Kontrol noktası 5.** Eşikler tutmuyorsa hangi basamağın yetmediği yazılır ve durulur.

**Faz sonu doğrulaması (kural 12):** entegrasyon, sistemin tamamı, kod incelemesi, güvenlik denetimi; rapor `evidence/phase-a5.md`. Rapor depoya girmeden sıradaki faza başlanmaz.

---

## Faz A6: Birden çok veritabanı

### [ ] A6.0 Planlayıcı: filtre varken önce dilim (B)
- dashboards `TODO.md` "Çekirdek notları"ndaki iş. Bugün 500.000 satıra kadar tam yükleme; çok kaynaklı akıştan önce düzelmeli.

### [ ] A6.1 Tanımda kaynak ve kaynaklar arası bağ (O)
- Nesnede `source`; iki kaynağın aynı nesneyi nasıl adlandırdığı sorulur (G4). `JoinEdge` değişmez: bu bağ katalogda değil, akış tanımında yaşar.

### [ ] A6.2 Kaynaklar arası ölçü (B)
- Her kaynak kendi toplamını verir; DuckDB'de yalnız anahtar dilimleri birleştirilir. Tablo yüklenmez (test sayar).
- Bu yol çağıranın görünümünden geçer (ADR 12): satır kuralı kararı (G6) burada yeniden ele alınır.

### [ ] A6.3 `clock_shift` (K)
- İki kaynağın saat farkı; aşama sırasını bozan pay.

### [ ] A6.4 İki motorlu dünya ve demo (O)
- PostgreSQL + MySQL; `scripts/demo` düzeninde.

---

**Faz sonu doğrulaması (kural 12):** entegrasyon, sistemin tamamı, kod incelemesi, güvenlik denetimi; rapor `evidence/phase-a6.md`.

## Faz A7: Sonrası (sırasız)

- [ ] Ekranda "bu aşamanın hızı şu olsaydı" hesabı; veritabanına yazmaz
- [ ] Listeden seçimi yerel modele yaptırma (dashboards ölçümünde isabet %60'tı; kazanç ölçülmeden bağlanmaz)
- [ ] CDC uyarlayıcısı, ölçü kaynağının arkasında
- [ ] Aracı uyarlayıcısı, `FlowFeed`'in arkasında (birden çok replika gerekirse)
- [ ] Satır kuralı başına ayrı hesap (G6)
- [ ] OCEL 2.0 dışa aktarım
- [ ] İzometrik görünüm; harita görünümü
- [ ] Aksiyonlar (🛑 ayrı ADR; salt-okunur sözü değişir)

## Açık sorular (varsayılanla ilerlenir)

`ANALIZ.md` §8'deki tablo. Kesinleşme: A0.2.

## Başlatma

```
docs/plans/flows/ANALIZ.md ve TODO.md dosyalarını oku. CLAUDE.md kuralları önceliklidir.
Yalnız A1.0'ı yap: tests/flows/fixtures altında iki dünyayı, elle hesaplanmış beklenen
sayıları ve tuzakları yaz; yasak kelime testini flows yollarına genişlet. Tüm kontrolleri
çalıştır, TODO'daki kutuyu işaretle, CHANGELOG'u güncelle ve dur. Push etme.
```
