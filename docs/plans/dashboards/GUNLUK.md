# Günlük

Dal dal ne yapıldı, ne ölçüldü, ne açık kaldı. En yeni üstte. Dallar üst üste biner (her dal bir öncekinin üstünde); `feat/f5.5-model-chooser`'a kadar olanlar PR #10 ile, `feat/f5.6-model-results` PR #11 ile main'e girdi. PR durumu 2026-12-21 itibarıyla.

| Dal | Görev | Durum |
|---|---|---|
| `feat/dashboards-plan-and-pg-keys` | Plan + F0.1 | main'de (PR #10) |
| `feat/f0.2-underscore-columns` | F0.2 | main'de (PR #10) |
| `feat/f0.3-included-tables` | F0.3 | main'de (PR #10) |
| `feat/f0.4-reported-identifiers` | F0.4a + ADR 15 | main'de (PR #10) |
| `feat/f1.0-adr-dashboards` | F1.0: ADR 16 | main'de (PR #10) |
| `feat/f1.1-pattern-model` | F1.1 | main'de (PR #10) |
| `feat/f1.2-profile-model` | F1.2 | main'de (PR #10) |
| `feat/f1.3-dataset-sql` | F1.3 | main'de (PR #10) |
| `feat/f1.4-trap-fixtures` | F1.4a + DuckDB notu | main'de (PR #10) |
| `feat/f1.5-checks` | F1.5a | main'de (PR #10) |
| `feat/f1.6-superset-bundle` | F1.6 | main'de (PR #10) |
| `feat/f1.7-publish-safety` | F1.7 | main'de (PR #10) |
| `feat/f1.8-commands` | F1.8 | main'de (PR #10) |
| `feat/f1.9-superset-role` | F1.9 (Docker hariç) | main'de (PR #10) |
| `feat/f2.0-discovery-bench` | F2.0 | main'de (PR #10) |
| `feat/f2.1-table-profiler` | F2.1 + F2.2 | main'de (PR #10) |
| `feat/f2.3-relations-roles` | F2.3 (kısmen) + F2.4 | main'de (PR #10) |
| `feat/f2.5-reconciliation` | F2.5 | main'de (PR #10) |
| `feat/f2.7-auto` | F2.7 | main'de (PR #10) |
| `feat/f3-profile-store` | F3.1–F3.5 + deneme yayını | main'de (PR #10) |
| `feat/f2.3b-number-keys` | FK'sız sayı anahtarları, miktar seçimi | main'de (PR #10) |
| `feat/f4.0-breakdown-scoring` | Kırılım ölçüsü, üç adım, eş kırılımlar | main'de (PR #10) |
| `feat/f4.1-heldout-run` | Ayrılmış şemaların tek çalıştırması ve sonucu | main'de (PR #10) |
| `feat/f3.6-docs-titles` | README, llms.txt, kırılım başlıkları | main'de (PR #10) |
| `feat/f5.0-shortlists` | Kanıtlanamayan sorulur (ADR 17) | main'de (PR #10) |
| `feat/f5.1-conditions-attributes` | Birden çok satır koşulu, bağlanan tablonun diğer kolonları | main'de (PR #10) |
| `feat/f5.2-computed-measure` | Kolon olmayan ölçü | main'de (PR #10) |
| `feat/f5.3-fewer-questions` | Tek bağ listesi, işaret sorusu, ara rapor | main'de (PR #10) |
| `feat/f5.4-deeper-links` | Bir adım ötedeki bağlar aynı listede | main'de (PR #10) |
| `feat/f5.5-model-chooser` | Model ölçüm kodu; PR'ın başı | main'de (PR #10) |
| `feat/f5.6-model-results` | Sonnet ve Qwen sonuçları, cevap bütçesi, üç görülmemiş dünya | main'de (PR #11) |
| `feat/f5.7-unseen-result` | Görülmemiş dünyalarda tek çalıştırma, sabit noktalı anahtarlar, demo | main'de (PR #12) |
| `claude/nice-brown-ona86s` | Konsoldan dashboard, film, katalog okuma, inceleme düzeltmeleri, lint | **main'de değil**: PR #13, #12 main'e girdikten sonra `feat/f5.7-unseen-result` dalına birleşti |
| `feat/dashboards-from-a-need` | F6.0–F6.3: ADR 19, istek ölçüm seti, plan ve menü, UX düzeltmeleri, cümleyle ihtiyaç, dönem karşılaştırması | PR yok |

## 2026-12-25 — F6 `main` ile birleştirildi

Commit edilmemiş F6 işi çalışma kopyasından kayboldu; oturum kaydındaki düzenlemeler yeniden oynatılarak geri getirildi. Ürün kodu demo imajıyla, kalan dosyalar yedekle bayt bayt aynı çıktı. `main`'de ADR 18 akışların olduğu için bu karar ADR 19 oldu. Birleştirmede uyarlananlar: Akışlar ekranı sayı ve tarihi `i18n.js` üzerinden yazar; önizlemede eşit değerler ada göre sıralanır (sıra motora göre değişiyordu).

## 2026-12-21 — F6.2: dönem karşılaştırması ve metnin yeniden ölçümü

**Eklenen:** `change` türü (`plan.py`, `pattern.py`), `domain/dashboards/months.py` (dört lehçede tam ay), menü satırları, önizleme, Superset dosyaları. Tarih süzgeci karşılaştırma grafiklerini etkilemez (süzgecin kapsamından çıkarılıyorlar); öteki süzgeçler etkiler.

**Superset 6.1.0'da görülen:** `time_offsets` tam aylarla doğru rakam veriyor, ama `pop_kpi` kartı `CHART_PLUGINS_EXPERIMENTAL` olmadan "not registered" hatası veriyor. Sorgular geçtiği için bunu yayımlama denetimi görmedi, tarayıcı gördü. İki ay `SUM(CASE WHEN ...)` metriği oldu; böylece yayımlarken kaynakla da karşılaştırılıyorlar.

**Denenen:** örnek Superset'e altı grafikle yayımlandı, elle yazılan SQL ile aynı rakamlar, kendinden fark yok, sonra kaldırıldı. Dört lehçenin ay koşulu DuckDB'ye çevrilip takvimle karşılaştırıldı; önizleme PostgreSQL ve MySQL'in kendisinde de koştu, SQL Server ve Oracle'da koşulmadı.

**Ölçüm:** `bench/needs/README.md`. Görülen %100, ayrılmış %90. a06 yeni kural yüzünden kaçtı; istem değiştirilmedi.

## 2026-12-21 — F6.3: ihtiyacı cümleyle yazma (varsayılan kapalı)

**Eklenen:** `application/dashboards/matching.py` (istem, okuma, süre sınırı), menüde kırılım başına "yalnız süzgeç" satırı, `POST /dashboards/match`, `dashboard auto --need`, konsolda menünün üstünde metin kutusu, `settings.dashboards.match_text`, `bench/needs/run.py`. Yazılan metin ve cevapsız kalanlar profille saklanıyor.

**Ölçüm:** Sonnet, `--replay`, her tur ayrı ajan. İhtiyaçların %82 / %86 / %86'sı bulundu (gereken %85), yanlış cevap 0, fazladan işaret 0, cevapsızların tamamı söylendi. Eşik tutmadı: bir turda %82 ve s15 turlar arasında farklı. Tavan %86, çünkü üç ihtiyaç dönem karşılaştırması (F6.2).

**Karar:** varsayılan kapalı. Ayrılmış istekler koşulmadı; istem F6.2 ile yeniden değişecek.

**Denenen:** ayrı bir deneme konsolunda, yerine konmuş bir modelle uçtan uca. Gerçek bir modelle ürünün içinden denenmedi.

## 2026-12-21 — UX incelemesi: ilk altı düzeltme

- **Grafik:** yatay çubukta en yüksek değer üstte ve her çubuğun adı yazıyor; kırılım grafiğinin başlığı sınırını söylüyor ("en çok 15"); pastada yüzde var. Daha önce yayımlananlar yeniden yayımlanınca düzelir.
- **Başlık:** başlık verilmeden yeniden yayımlanan dashboard adını koruyor.
- **Panel:** Esc ya da × cevapları, işaretleri ve yazılan adı silmiyor; odak × yerine sorunun başlığında.
- **Tanıma konsolda da var:** aynı tablolara sahip veritabanında onaylı profil en üstte, soru sorulmadan yayımlanıyor. Yayımlarken plan o veritabanında yeniden deneniyor, düşen satır söyleniyor.
- **Sorular Türkçe:** sunucunun cümleleri İngilizce kalıyor (cevaplar seçenekleri onlarla adlandırıyor); konsol onları kalıbından tanıyıp Türkçe gösteriyor. Komut satırı İngilizce.
- **Aynı adlı kırılımlar ayrılıyor:** "Bölge (İl)", "Bölge (Satış temsilcisi)"; geldiği tablonun adıyla, o yetmezse sütunuyla.
- **Adlar:** pano başlığı ve belge adı katalogdaki tablo adından; sayımlar "Sipariş sayısı".
- **Para birimi:** satırlarda ISO kodu varsa ve sayılan satırların hepsi aynıysa tutarlar onunla. Yoksa menüden önce bir kez soruluyor (on seçenek, varsayılan "belirtme"); cevap profile sabit birim olarak (`unit: "'TRY'"`) giriyor ve onayın parçası.
- **Onaydan önce önizleme:** onay ekranı ifadelerle değil, dashboard'un gerçek rakamlı önizlemesiyle açılıyor (`application/dashboards/preview.py`; başlıklar ve metrikler yayımlamanın kendi yazıcısından). Teknik ayrıntı ve geçen kontroller katlı. Toplam 20 sn sınırı; yetişmeyen grafik rakamsız. Dönem ifadeleri lehçe başına yazılı: SQL Server ve Oracle'da çalıştırılmadı.
- **Grafikler sonradan değişiyor:** sihirbazın cevapları profille birlikte saklanıyor (soru + seçilenlerin yazısı); "Grafikleri değiştir" ya da `auto --change AD` onları yeniden verip menüyü bugünkü grafiklerle açıyor. Uymayan ilk sorudan sonrası yeniden soruluyor; cevapsız saklanmış profilde hepsi.
- **Menü katlı geliyor:** kırılımların satırları kapalı, adının yanında kaç işaretli; sınır (12 grafik, 4 kırılım) işaretlerken sayılıyor, aşınca İleri kapalı.
- **Onaydan sonra yayımlama aynı panelde açılıyor;** Superset ayarlı değilse yalnız "saklandı" diyor. Film betiği buna uyarlandı, yeniden kaydedilmedi.
- **Liste yayın durumunu söylüyor:** Superset'e iki istekle soruluyor; "kaldır" yalnız yayında olanda çıkıyor. `--copy` ile yapılan kopyalar listede yok.
- **Sınır:** başlıktaki sınır, değer sayısı ondan az olsa da yazıyor; yayımlarken sayılmıyor.

## 2026-12-21 — F6.1: plan ve menü (modelsiz)

- **Kod:** `domain/dashboards/plan.py` (plan, kalıba uygulanması), `application/dashboards/menu.py` (menü). Kırılım sorusu kalktı; soru sayısı aynı.
- **Hiçbir şey değiştirilmezse** profil aynen kalıyor ve plan yazılmıyor: yayımlanmış dashboard'ların kimliği değişmiyor.
- **Değer sayısı sayılan satırlardan:** yalnız onaylı siparişler sayılınca "durum" tek değere iniyor ve sunulmuyor. Bunun için menüden önce kaynağa en çok dört toplam sorgusu gidiyor.
- **Gerçek Superset 6.1:** `make dashboard-demo-check` 12 kontrolle geçti. İkinci plan (9 grafik; aylık çizgi, pay pastaları, yan yana tablo) birincinin yanına yayımlandı, toplamı kaynağınkiyle aynı. Grafiklere gözle bakılmadı.
- **Sınır:** iadeler eksi sayılıyorsa bir dilimin payı eksi çıkabilir; pasta bunu göstermez.

## 2026-12-21 — F6.0: ihtiyaçtan dashboard, tasarım (kod yok)

- Sahibin sorusu: dashboard hazırlanırken kullanıcının ihtiyacı neden sorulmuyor? Doğru: hep aynı kalıp çiziliyor.
- **ADR 19 (öneri):** profil ile onay arasına bir plan girer. Altı soru türü var; menü veriden çıkar; metin yazılırsa model yalnız menüden satır seçer. İsteğin her parçası "cevaplanıyor", "tanım gerekiyor" ya da "cevaplanamıyor (nedeni)" diye döner.
- **Ölçüm seti:** 30 istek ve eşikler koddan önce yazıldı. Sınırı: hepsini tasarımı yazan yazdı, gerçek kullanıcı isteği değil.
- **Tasarımda görülen sınır:** iptal ya da iade oranı bugünkü profille hesaplanamıyor, çünkü profil o satırları dışarıda bırakıyor. Ayrı bir karar ister.
- **Denenmedi:** Superset 6.1'in dönem karşılaştırması (F6.2'nin ilk işi).

## 2026-12-20 — Dal incelemesi: 11 bulgu düzeltildi

- **Kuruşsuz tutar:** ölçeği 0 olan sabit noktalı kolon tam sayı kalıyor; tabloda ondalıklı tutar yoksa ve değerleri başka tabloların anahtar aralığını aşıyorsa tutar sayılıyor. Ondalıklı bir oran kolonu da olan tabloda hâlâ bulunmuyor.
- **Sekiz dünya:** puanlar aynı. Yalnız charlie'nin tutar sorusunda seçenekler değişti (birime benzeyen kolon artık miktar olarak da sunuluyor).
- **Yetki:** satır kuralı ya da maskesi olan anahtar `/dashboards` rotalarını açamıyor.
- **Adım cevabı** seçilenlerin yazısını, onaylama da gösterilen profilin özetini taşıyor; uymayan 409.

## 2026-12-20 — Demo: veritabanından Superset'e uçtan uca

Sahibin kararı: spesifik doğrulamalar şimdilik bırakıldı; hedef demo yapılabilir bir sistem.

- **Demo verisi** (`scripts/dashboard-demo/satis.sql`): uydurma bir toptancı, 8 tablo, 4.677 sipariş, 13.987 kalem, iki yıl; `setseed` ile her yüklemede aynı satırlar. İlk sürümde `LATERAL` içindeki `random()` bir kez hesaplanıp bütün kalemleri aynı yaptı; düzeltildi.
- **Gerçek zincir** (yerel PostgreSQL 16 + Superset 6.1.0): `auto` dört soru sordu (durum, tarih, kırılımlar, onay), `publish` 10 grafik yayınladı; toplam 35.512.190,25 = kaynak. Aynı SQL, aynı yapılandırma ve komutlarla iki kez çalıştırıldı: profilin parmak izi ikisinde de `e3022e97f639`.
- **Kırılım sorusu:** taslağın ilk dördü (ürün, personel, müşteri, birim) veriyi iyi bölüyor ama demo için zayıf; hangilerinin gösterileceğine veri karar veremez. Komut artık bulunan bütün kırılımları değer sayısıyla listeliyor, ilk dördü işaretli; değiştirilince yalnız onların gerektirdiği join'ler kalıyor. Soru komutta, keşifte değil: tezgâhın soru sayısı değişmedi (sekiz dünya aynı).
- **Okunur isim:** bir tablonun satırlarını ayıran hem kod hem ad varsa, değerlerinin çoğunda boşluk olan seçiliyor (müşteri `C00012` yerine unvanıyla). Sekiz dünya aynı.
- **Docker paketi:** `docker-compose.yml` (PostgreSQL, Superset 6.1 + psycopg2, Truejoin), `make dashboard-demo-up` / `make dashboard-demo`. Bu ortam imaj çekemiyor: compose `config` ile doğrulandı, SQL ve yapılandırma yerel sunucularda konteynerdeki sırayla çalıştırıldı. Superset imajı özetle sabitlenmedi.

## 2026-12-20 — Çalıştırmadan sonra: anahtarlar ve hesaplanan tutar (geliştirme ölçüsü)

Dünyalar harcandı; buradaki sayılar sonuç değil, neden bulmak için.

- **Sabit noktalı anahtarlar tam sayı:** `NUMBER(8)`, `DECIMAL(8,0)`, `NUMERIC(12)`. Yalnız charlie'de var; diğer yedi dünya aynı. charlie'de satır tablosu ve iki bağ bulunuyor. Yan etki (kuruşsuz tutar) zaten tam sayı tipli tutarlarda olan davranışla aynı.
- **Hesaplanan tutar, belge toplamıyla kanıtlanan:** yüzde iskonto, birim başına fiyat (1/10/100/1000), dara farkı. Yalnız belge toplamı tutunca öneriliyor (bütün satırlarda ya da bir kolonun tek değerindeki satırlarda; en çok belgenin olduğu değer). Biçime bakarak önermiyor: 100'e kadar miktar yüzde gibi, kod birim gibi görünüyor (ilk denemede odoo testi bunu yakaladı). charlie'de `MENGE × EPREIS ÷ PREINH, less RABATT %` `POSART = A` satırlarında kanıtlandı. alpha'nın toplamı KDV dahil: kanıtlanamıyor.
- **Ölçütte hata, dokunulmadı:** `score.py` satırları `row_id` metniyle eşleştiriyor. charlie'nin kâğıdı `BELID * 1000 + POSNR`, keşif `BELID-POSNR` yazıyor: aynı satırlar, hepsi eksik sayılıyor. Aynı yazılışla charlie: rol 2/3, kırılım 3/3, yanlış yok. Ölçüt sahibin onayı olmadan değişmez.

## 2026-12-20 — Görülmemiş dünyalarda tek çalıştırma (Qwen3.8-27B): eşikler tutmadı

Kullanıcı `e05e290`'da, sıcaklık 0, üç kez çalıştırdı; üçü aynı. Arada keşfe dokunulmadı.

| Dünya | Tarih+ölçü | Kırılım (kişi/ad kuralı/model) | İşaretsiz yanlış | Soru (kişi/kural/model) |
|---|---|---|---|---|
| alpha | 1/3 | 2/3 / 0/3 / 2/3 | ölçü | 8 / 6 / 6 |
| bravo | 3/3 | 3/3 / 0/3 / 3/3 | yok | 5 / 4 / 4 |
| charlie | 0/3 | 0/3 | olgu | 0 |

**Model:** isabet 6/10 (%60, eşik %90), bulma 6/6 (ad kuralı 1/6). Yanlış sayılan dördü (iki depo kolonu → depo, `intDispensedBy` → personel, `intOwnerNo` → sahip) şemada gerçek bağlar; cevap kâğıtları yalnız dashboard'un kullandığı bağları listeliyor. Bu, ölçütü kurarken benim yaptığım bir hata: isabet tam bir bağ listesine göre ölçülmeli. Sonuç değiştirilmedi; bundan sonraki cevap kâğıtları bütün bağları listeleyecek.

**Keşif:**
- bravo: hepsi doğru.
- alpha: tutar `(brüt − dara) × fiyat × (1 − iskonto %)`; keşfin önerdiği hesaplanan tutarlardan hiçbiri bu olamıyor ve işaretlemedi.
- charlie (Oracle): hiçbir şey bulunmadı. Kök neden: `NUMBER(8)` anahtarlar tezgâhta `DECIMAL(8,0)` olarak geliyor ve tutar sanılıyor; satırların belgesi hiç aranmıyor. Ölçeği 0 olan sabit noktalı sayıları tam sayı saymak satır tablosunu ve iki bağı buluyor (çalıştırmadan sonra, sonuç değil); tarih, ölçü, satırlar yine yanlış. Yan etkisi: tutarını `NUMERIC(12,0)` diye kuruşsuz tutan sistemde tutar kolonu tutar olmaktan çıkar. Karar bekliyor.

## 2026-12-20 — Görülmemiş üç dünya hazır; yerel düzeltmeler dalda

Kullanıcı: "bekleyen işleri bitir".

- Kullanıcının çalışma kopyasındaki iki düzeltme dala alındı: düşünen model için 16.000 jetonluk cevap sınırı; sonuç dosyasında sunucunun yalnız adı, klasörlerin yalnız adı. Qwen sonucu da `results/` altında (adres, anahtar, yol içermiyor; kontrol edildi). Çalışma kopyasındaki ilgisiz bench sonuçları alınmadı.
- `bench/discovery/unseen/{alpha,bravo,charlie}`: bu konuşmayı görmeyen yeni bir ajan yazdı, geliştiricinin açmadığı bir klasöre; içerik okunmadan repoya taşındı. Ajana keşfin nasıl çalıştığını okuması yasaklandı; FK yok, sayı anahtar, önceki dünyalardan farklı adlandırma, bilinen örnek şemalar yasak. Cevap kâğıtlarını `check_world` doğruluyor (geçti); keşif kodu bu klasörün adını anamaz (koruma testi).
- Sınır: bunlar bir modelin uydurduğu şemalar, gerçek kurulum değil; gerçek bir müşteri veritabanından zayıf bir sınav.
- Sıradaki tek adım kullanıcının: ölçümü Qwen'le bir kez çalıştırmak (`unseen/README.md`).

## 2026-12-20 — Yerinde model: Qwen3.8-27B, ve düzeltilmiş isabet

Kullanıcı ölçümü kendi sunucusunda Qwen3.8-27B ile çalıştırdı (sıcaklık 0, üç kez). Altı sorunun hepsinde Sonnet'le birebir aynı seçimler, üç çalıştırma aynı; açıklamalar farklı yazılmış (oynatma değil). İsabet 14/19 (%74), bulma 14/14: geçmedi. Düşünen model 400 jetonluk cevap sınırında boş dönüyordu; çalışma kopyasında 16.000'e çıkarıldı (henüz `main`'de değil).

Yanlış sayılan beş bağ modellerden bağımsız kaynaklarla sınandı: Northwind ve Dolibarr'da herkese açık şema belgeleri, Logo'da test şemasının modellerden önce yazılmış notu ve cevap kâğıdının kendi adlandırması. `ORDFICHEREF` yalnız ad benzerliğiyle desteklendiği için sayılmadı. Düzeltilmiş isabet %89 (yalnız bağımsız kaynak) – %95 (şemanın adlandırmasıyla); resmi sonuç %74 olarak kalıyor. Kullanıcı ikincil sonuç olarak eklenmesini onayladı.

## 2026-12-20 — İlk model ölçümü: Claude Sonnet

Kullanıcı: "Claude Sonnet ile test edemez miyiz". Bu ortamda API anahtarı yok (api.anthropic.com 401). Yol: `--replay`. İstemler dosyaya yazıldı, bu konuşmayı ve cevap kâğıtlarını görmeyen yeni bir Sonnet ajanına yalnız o dosya verildi, cevaplar geri oynatıldı. Bir turda bitti (6 istem).

| Cevaplayıcı | Seçtiğinin doğrusu | Bulduğu doğru bağ | Kişiye kalan soru (odoo/northwind/dolibarr/logo) |
|---|---|---|---|
| Ad kuralı | 7/7 (%100) | 7/14 (%50) | 3 / 3 / 6 / 6 |
| Sonnet | 14/19 (%74) | 14/14 (%100) | 3 / 3 / 6 / 6 |

Taslak sonuçları (diğer soruları bilen kişi cevaplıyor): Sonnet'le kırılım 12/12, ad kuralıyla 7/12; tarih+ölçü ikisinde aynı (11/12).

**Önceden yazılan ölçüte göre geçmedi:** isabet %74 (≥ %90 gerekiyordu). Yanlış sayılan 5 seçimin hepsi anahtar bildirmeyen üç dünyada ve hiçbiri cevap kâğıdının kullandığı bir bağ değil: `orders.employee_id → employees`, `llx_commande.fk_user_author → llx_user`, logo'da üç tane. Okuyunca doğru görünüyorlar; ama doğruyu cevap kâğıdı söylüyor ve ölçütü sonuçtan sonra değiştirmedim.

Sınırlar: Sonnet bulutta (ürünün hedefi yerinde çalışan model); Northwind ve Dolibarr herkese açık şemalar, büyük model eğitimde görmüş olabilir; dünyaların hepsi geliştirme sırasında görülmüştü.

## 2026-12-20 — Model ölçüm kodu ve PR (`feat/f5.5-model-chooser`)

Kullanıcı: "PR aç, model için yapılacak model test kodunu yaz".

- `application/dashboards/choosing.py`: bağ listesini modele verir. Modele giden: tablo ve kolon adları, kolon türü, satır sayısı, kolonun hedef tablonun satırlarının ne kadarına ulaştığı. **Satırdan okunan hiçbir değer gitmez** (testte dünyanın sipariş adları ve durum değerleri istemde aranıyor, yok). Ad kuralının işaretleri gösterilmez (model ona yaslanmasın). Cevap satır numarası; listede olmayan atılır; okunamayan cevapta liste olduğu gibi kalır ve "okunamadı" sayılır.
- `bench/discovery/model_run.py`: her dünyada üç cevaplayıcı (bilen kişi, ad kuralı, model); diğer bütün soruları bilen kişi cevaplar, fark yalnız bağlardan gelir. Doğru bağ = dünyanın bildirilmiş FK'ları (keşiften gizli) ∪ cevap kâğıdı.
- Ölçüt, model hiç çalıştırılmadan yazıldı ve testle sabitlendi: isabet ≥ %90; ad kuralından ≥ 10 puan fazla doğru bağ; okunamayan cevap 0; tezgâhın kendi eşikleri.
- Yan düzeltme: `LLMClient.generate` sıcaklık 0'ı "yapılandırıldığı gibi" sayıyordu (`temperature or self.temperature`); ölçüm tekrarlanabilir olsun diye düzeltildi.
- Model burada çalıştırılmadı: bu ortamda model yok, DGX Spark'a erişim yok. Düzenek sahte bir modelle uçtan uca sınandı (adı anahtara uyanları seçen sahte model ad kuralından fazlasını bulamıyor, ölçüt bunu "tutmadı" diye söylüyor).

## 2026-12-20 — Bir adım ötedeki bağlar (`feat/f5.4-deeper-links`)

Harcanmış üç dünya, bilen biri cevaplıyor (geliştirme ölçümü):

| Dünya | Tarih+ölçü | Kırılım | Yanlış | Soru |
|---|---|---|---|---|
| northwind | 3/3 | 2/3 → 3/3 | yok | 5 |
| dolibarr | 3/3 | 2/3 → 3/3 | yok | 7 |
| logo | 2/3 | 3/3 | yok | 8 |

Kırılım 9/9. Kalan tek tutmayan eşik soru sayısı (dolibarr 7, logo 8; sınır 6).

Bedeli: bağ listesi uzadı. Dolibarr dünyasında 22 satır, çoğu tesadüf (ör. `fk_statut of llx_facture is a llx_c_country`). Listeyi kısaltmanın veriden bir yolunu bulamadım; bu, modele ya da kişiye bırakılan seçim.

Yapmadıklarım ve nedeni:
- **Türkçe başlık:** kolon adından Türkçe ad çıkarmak uydurmak olur; model ya da kişi gerekir. Profil dosyasında elle yazılabiliyor.
- **Tarih kaydırma kontrolü:** saat dilimi profilde yok ve saat okumak için ifade izin listesini genişletmek gerekiyor; ikisi de tasarım kararı.

Gerileme yok: Odoo dünyası 2 soru (anahtarlar gizli 4), gerçek Odoo 1, gerçek ERPNext 5; yanlış yok.

## 2026-12-20 — Tek bağ listesi ve işaret sorusu (`feat/f5.3-fewer-questions`)

Harcanmış üç dünya, bilen biri cevaplıyor (geliştirme ölçümü):

| Dünya | Tarih+ölçü | Kırılım | Yanlış | Soru |
|---|---|---|---|---|
| northwind | 3/3 | 2/3 | yok | 6 → 5 |
| dolibarr | 3/3 | 2/3 | yok | 7 → 7 |
| logo | 1/3 → 2/3 | 3/3 | ölçü → yok | 8 → 8 |

Üçünde de artık yanlış yok. Rol 8/9 = %89 (eşik %80 tutuyor), kırılım 7/9 = %78 (eşik %80 tutmuyor), soru sınırı (6) dolibarr ve logo'da aşılıyor.

Soru sayısı neden düşmedi: bağ soruları birleşince bir soru azaldı, işaret sorusu bir soru ekledi. İşaret sorusu birden çok değer sayılan her şemada soruluyor (veri iadeyi göstermiyor); gerçek ERPNext'te de 4 → 5.

Geliştirme şemaları: Odoo dünyası 2 soru (anahtarlar gizli 5 → 4), ERPNext dünyası 3, gerçek Odoo 1, gerçek ERPNext 5; yanlış yok.

## 2026-12-20 — Kolon olmayan ölçü (`feat/f5.2-computed-measure`)

Harcanmış üç dünya, bilen biri cevaplıyor (geliştirme ölçümü):

| Dünya | Tarih+ölçü | Kırılım | Yanlış | Yanlış ve işaretsiz | Soru |
|---|---|---|---|---|---|
| northwind | 1/3 → 3/3 | 2/3 | ölçü → yok | yok | 5 → 6 |
| dolibarr | 3/3 | 2/3 | yok | yok | 7 |
| logo | 1/3 | 3/3 | ölçü | ölçü | 8 |

Toplam: rol %56 → %78 (eşik %80), kırılım %78 (eşik %80), soru sınırı iki dünyada aşılıyor, logo'da ölçü işaretsiz yanlış. Eşikler tutmuyor.

Logo'da kalan: tutar belge türüne göre işaret değiştiriyor (iade eksi). Veri bunu göstermiyor; sormak bir soru daha demek ve logo zaten 8 soruda. Açık bırakıldı.

Testte elle sayılan toplam: 30 + 8,10 + 20 + 14,50 + 50 = 122,60; derlenen sorgu aynı sonucu veriyor.

Gerileme yok: Odoo dünyası 2 soru (anahtarlar gizli 5), gerçek Odoo 1, gerçek ERPNext 4; yanlış yok.

## 2026-12-20 — Satır koşulları ve kırılım kolonları (`feat/f5.1-conditions-attributes`)

Harcanmış üç dünya, bilen biri cevaplıyor (geliştirme ölçümü):

| Dünya | Tarih+ölçü | Kırılım | Satırlar | Yanlış ve işaretsiz | Soru |
|---|---|---|---|---|---|
| northwind | 1/3 | 2/3 | doğru | yok (ölçü işaretli) | 6 → 5 |
| dolibarr | 3/3 | 1/3 → 2/3 | yanlış → doğru | satır → yok | 6 → 7 |
| logo | 1/3 | 0/3 → 3/3 | yanlış → doğru | ölçü, satır → ölçü | 6 → 8 |

Toplam: kırılım %33 → %78 (eşik %80), rol %56 (eşik %80), soru sınırı (6) iki dünyada aşılıyor. Sınırı değiştirmedim; tutmuyor diye yazıyorum.

Kalan yanlışların ikisi de ölçü: northwind'de ölçü kolon değil (fiyat × adet × (1 − indirim)), logo'da belge türüne göre işaret değişiyor. İkisi de "kolon seç" ile çözülmez; hesaplanan ölçü önermek gerekir.

Geliştirme şemalarında gerileme yok: Odoo dünyası 2 soru (anahtarlar gizliyken 5), ERPNext dünyası 3, gerçek Odoo 1, gerçek ERPNext 4; hepsinde yanlış yok.

Yan düzeltme: eşit sayıda satırı olan değerlerin sırası çalıştırmadan çalıştırmaya değişebiliyordu (bir test bunu yakaladı); artık değere göre de sıralanıyor.

## 2026-12-20 — Kanıtlanamayan sorulur (`feat/f5.0-shortlists`, ADR 17)

**Karar (kullanıcı):** seçenek 1. Soru eşiği, anahtar bildirmeyen şema için 6 olarak yeni sorular sayılmadan önce yazıldı.

**Harcanmış üç dünyada geliştirme ölçümü** (görülmüş şemalar; cevapları doğru profili bilen biri veriyor):

| Dünya | Olgu | Belge bağı | Tarih+ölçü | Kırılım | Yanlış ve işaretsiz | Soru |
|---|---|---|---|---|---|---|
| northwind | aday değil → 1. | 0/1 → 1/1 | 0/3 → 1/3 | 0/3 → 2/3 | olgu → yok | 0 → 6 |
| dolibarr | 1. | 1/1 | 3/3 | 0/3 → 1/3 | satır → satır | 3 → 6 |
| logo | 1. | 0/1 → 1/1 | 1/3 | 0/3 | satır → ölçü, satır | 1 → 6 |

Tutan: olgu tablosu ve belgesi üçünde de bulunuyor, 6 soru içinde. Tutmayan, ve nedeni:
- northwind ölçüsü kolon değil (fiyat × adet × (1 − indirim)); keşif yalnız kolon öneriyor. İşaretli ("emin değilim").
- dolibarr'da durum sorusu artık doğru kolonda (`fk_statut`), ama ikinci koşul (satır türü ≠ 9) bulunmuyor: 1 satır fazla.
- logo'da ölçü belge türüne göre işaret değiştiriyor; üç koşuldan (iptal, belge türü, satır türü) yalnız biri soruluyor.
- Kırılımlar: bağ artık kuruluyor ama beklenen kolon, keşfin o tabloyu etiketlediği kolon değil (`label` yerine `ref`, `CITY` yerine `CODE`); müşteri → ülke bağı sorulmuyor (yalnız olgu ve belge soruluyor).

**Geliştirme şemalarında gerileme yok:** Odoo dünyası 2 soru, ERPNext dünyası 3 soru (durum kolonu sorusu eklendi), hepsi doğru; gerçek Odoo 1 soru, gerçek ERPNext 4 soru, yanlış yok.

**Bu turda görülen iki ayrıntı:** birleşik anahtarın kolonu (sipariş satırındaki sipariş no) bağ adayı sayılmıyordu; anahtar kolonunda 0 "yok" anlamında kullanılınca "tüm değerler orada" koşulu tutmuyordu.

## 2026-12-20 — Ayrılmış şemalar: tek çalıştırma (`feat/f4.1-heldout-run`) 🛑 Kontrol noktası 4

Keşif `59c21d2`'de donduruldu, çalıştırıcı önce bir geliştirme dünyasında denendi, sonra üç ayrılmış dünyada **bir kez** çalıştırıldı. Sonuç olduğu gibi:

| Dünya | Olgu | Join | Tarih+ölçü | Kırılım | Yanlış | Yanlış ve işaretsiz | Soru |
|---|---|---|---|---|---|---|---|
| northwind | aday değil | 0/1 | 0/3 | 0/3 | olgu, satır, ölçü, tarih | olgu | 0 |
| dolibarr | 1. | 1/1 | 3/3 | 0/3 | satır | satır | 3 |
| logo | 1. | 0/1 | 1/3 | 0/3 | satır, ölçü | satır | 1 |

Eşikler: join %33 (≥%90), rol %44 (≥%80), kırılım %0 (≥%80), "yanlış ve işaretsiz" üçünde de var (0 olmalı). **Hiçbiri tutmadı.**

**Neden (çalıştırmadan sonra bakıldı):** üç dünya da FK bildirmiyor ve sayı anahtarlı. Geliştirme şemalarından biri FK bildiriyor, öbürü metin anahtarlı; keşfin bildirilmiş anahtara ne kadar yaslandığını ikisi de göstermedi.

1. **Satır–belge bağı** yalnız toplam tutuyorsa kuruluyor. dolibarr'da tuttu. northwind'de ne satır tutarı var ne belge toplamı (fiyat × adet × indirim); logo'da satırlar olduğu hâliyle faturaya gelmiyor (iade işareti, indirim satırı).
2. **Kırılım bağı** kolon adı hedefin anahtar adıyla bitiyorsa varsayılıyor. `fk_soc`, `CLIENTREF` öyle değil; Odoo'da %97 isabet veren kural burada hiçbir şey bulmadı. Bir gün önce "rakam iyimser" diye yazdığım şey bu.
3. **Durum kolonu:** bildirilmemiş sayı anahtarı (`fk_soc`, `CLIENTREF`) "durum" sanıldı, soru onun üzerine soruldu, gerçek durum kolonu (`fk_statut`, `CANCELLED`) hiç sorulmadı. Satırlar yanlış ve işaretsiz. Aynı kusuru Odoo'da anahtarları gizleyince görmüş ve yalnız ad kuralıyla kapatmıştım; ad kuralı tutmayınca geri geldi.

**Tutanlar:** olgu tablosu 3'te 2 ilk sırada; dolibarr'da toplamla belge bağı, tarih, tutar, miktar ve iki para birimi sorusu.

**Çalıştırmadan sonra alınan bir ölçü (seçenekleri tartmak için):** cevap kâğıtlarının beklediği 10 join'de doğru tablo, kolonun tüm değerlerini anahtarında bulunduran tablolar arasında 8'inde var; kapsama sırasına göre 6'sında ilk. Listeler 1–8 tablo uzunluğunda. Yani veri kısa liste çıkarabiliyor, seçemiyor.

**Bu üç dünya harcandı.** Bundan sonraki her değişiklik onları görmüş sayılır.

## 2026-12-20 — Kırılım ölçüsü ve üç adım (`feat/f4.0-breakdown-scoring`)

**Karar (kullanıcı, 2026-12-20):** kırılımlar ayrı ölçülsün. Eşik dosyası ayrılmış şemalar çalıştırılmadan önce bir kez değiştirildi; gerekçesi dosyanın başında. N = 12 ve %80 ölçümden önce yazıldı.

**Yeni ölçüyle geliştirme şemaları:**

| Şema | Join | Rol | Kırılım (seçilen) | Yanlış |
|---|---|---|---|---|
| Odoo dünyası | 1/1 | 3/3 | 3/3 (3) | yok |
| ERPNext dünyası | 1/1 | 3/3 | 3/3 (3) | yok |
| Gerçek Odoo | 1/1 | 3/3 | 2/3 (1) | yok |
| Gerçek ERPNext | 1/1 | 3/3 | 1/3 (0) | yok |

Gerçek ikisi birlikte %50: eşiğin altında, ve nedenleri veride. ERPNext'te ürün grubu tek değerli, bölge hiç dolu değil; hiçbir kural bunları "kırılım" diye sunamaz. Odoo'da kategori artık bulunuyor ama etiketi kısa ad (`name`), beklenen tam ad (`complete_name`); puanlayıcı değerleri harfiyen karşılaştırıyor, gevşetmedim.

**Ölçü değişince ortaya çıkan üç kusur (düzeltildi):**
- Aynı boyda gruplar veren iki kırılımdan ikincisi "aynısı" diye atılıyordu. 8–50 satırlık veride bu tesadüftü ve gerçek kırılımları siliyordu. Artık yalnız aynı satırları bir araya getirenler eş sayılıyor (çift başına bir sorgu, en çok 40) ve eş atılmıyor, eşinin yanında sunuluyor.
- Kırılımlar koşul uygulanmadan tartılıyordu; koşulun tek değere sabitlediği kolon (satır türü) kırılım olarak seçilebiliyordu.
- Üç adımlı yol yoktu; 24 aday tartılıyordu, üçüncü adımla aday sayısı 68'e çıktığı için 40 yapıldı. Gerçek Odoo'da uçtan uca süre 2 sn → 4 sn.

## 2026-12-20 — FK'sız sayı anahtarları ve miktar (`feat/f2.3b-number-keys`)

Ayrılmış şemalara bakılmadı. Ölçümler gerçek Odoo 19'da, bildirilmiş anahtarlar keşiften gizlenerek yapıldı (doğru cevap = gizlenen anahtarlar).

**Satır → belge bağı.** Sayı kolonu × belge anahtarı: 469 aday "tümüyle bulunuyor". Kapsama oranı da ayırmıyor (`payment_id → purchase_order` 11/11). Ayıran tek şey toplam:

| Kural | Doğru | Yanlış |
|---|---|---|
| Bulunma + en iyi kapsama | — | çok (ör. ödeme vadesi satırı → satınalma siparişi) |
| + satırlar belge toplamına geliyor | 3/3 | tesadüfi 2 bağ da "tutuyor" görünüyor (sıfır = sıfır) |
| + yalnız toplamı sıfır olmayan belgeler | 3/3 | 0 |

**Kırılım bağları (510 bildirilmiş bağ gizli).**

| Kural | Doğru | Yanlış | İsabet | Bulma |
|---|---|---|---|---|
| Değerleri tek tabloda bulunan | 5 | 3 | %63 | %1 |
| Adı tabloyla eşleşen | 174 | 41 | %81 | %49 |
| + hedef anahtarının adıyla biten | 174 | 6 | %97 | %49 |
| Üründeki son hâl (eşitlikte adı en az fazlalık taşıyan tablo; yalnız kolon kısaltabilir) | 229 | 8 | %96,6 | %45 |

%97 "emin" demeye yetmez; bu yüzden bağ varsayım olarak işaretli ve taslak hangi kırılımların böyle geldiğini söylüyor.

**Yan bulgu (düzeltildi):** anahtarlar gizliyken durum sorusu `partner_id` kolonunu "durum" sanıp soruyordu ve satır kümesi yanlış çıkıyordu (yanlış ve emin). Varsayım adımı artık satır/ölçü kararından önce çalışıyor; bir yere işaret eden kolon durum adayı olmuyor.

**Uçtan uca:**

| Şema | Join | Rol | Yanlış |
|---|---|---|---|
| Odoo dünyası, anahtarlı / gizli | 5/5 / 5/5 | 6/6 / 6/6 | yok |
| Gerçek Odoo, anahtarlı / gizli | 3/5 / 3/5 | 4/6 / 4/6 | yok |
| Gerçek ERPNext (miktar düzeltmesiyle) | 1/1 | 2/6 → 3/6 | yok |

**Sınır:** kural Odoo üzerinde ayarlandı ve aynı şemada ölçüldü; başka adlandırma alışkanlığında (anahtar adıyla bitmeyen kolonlar) bulma düşer. Ayrılmış `logo` dünyası bunu Faz 4'te bir kez ölçecek.

## 2026-12-19 — Faz 3: profil deposu ve yeniden kullanım (`feat/f3-profile-store`)

**Gerçek zincir (Odoo 19 + Superset 6.1, Truejoin yapılandırma dosyasıyla):**

| Adım | Sonuç |
|---|---|
| 1. `dashboard auto` (ilk kez) | 3 cevap (aday, durum, onay); onaylandı; depoya yazıldı |
| 2. `dashboard auto --yes` (ikinci kez) | "dosyada var, tablolar aynı"; **0 soru, 0 cevap**, 1,2 sn |
| 3. `profile list` | kayıt görünüyor |
| 4. `dashboard publish` | **reddedildi:** Superset hesabı `res_currency` tablosunu okuyamıyor (keşif para birimi için yeni bir join eklemişti); GRANT cümleleri listelendi |
| 5. Listelenen yetkiler verildi → `publish` | 10 grafik; 27.660,5 / 19 sipariş / 39 satır (hakem sayısı) |
| 6. Başka yerde onaylanmış dosya | reddedildi: "burada onaylayın" |

**4. adımın gösterdiği kusur ve düzeltmesi:** ilk denemede bu bir güncellemeydi ve çalışan dashboard bozuldu (dataset artık okunamayan tabloya bağlıydı). Daha önce "güncellemede eskisini silmek daha kötü" diye bırakmıştım; gerçek çalıştırma bunun yetmediğini gösterdi. Artık her yayın önce ayrı adreste deneme olarak yazılıyor, sınanıyor, siliniyor. Aynı adım düzeltmeden sonra: "Nothing was changed in the BI tool", `status`: "published, as it was left". Bedeli: yayın başına iki içe aktarma.

**Ekran görüntüsü:** `f3_odoo_auto.png` — keşiften çıkan profille yayınlanan dashboard. Başlıklar ham (kolon ve tablo adlarından: "Price subtotal", "Res users"); keşif ad uydurmuyor, kullanıcı dosyada düzeltir.

**Ölçümün sınırı:** "ikinci kurulum" aynı şemanın kopyalarıyla (test) ve aynı gerçek veritabanının ikinci çalıştırmasıyla ölçüldü. Aynı ürünün iki ayrı gerçek kurulumu elimde yok.

**Kararlar:**
- Depo yalnız onaylı profili tutar; yeniden kullanımda ilk kayıt (kaç soruyla bulunduğu bilgisiyle) korunur, üstüne yazılmaz.
- `--yes` yalnız tam eşleşmede; uyumlu eşleşmede (kuruluma özel kolon var) sorulur.
- Onay kuruluma aittir (ADR 13 ile aynı kural): dosyayla gelen onay, depoda karşılığı yoksa geçersiz.

## 2026-12-19 — F2.7: `truejoin dashboard auto` (`feat/f2.7-auto`)

**Gerçek çalıştırma (Truejoin'in kendi yapılandırma dosyasıyla, cevaplar elle):**

| | Gerçek Odoo 19 | Gerçek ERPNext 15 |
|---|---|---|
| Süre | 2,9 sn (534 tablo) | benzer |
| Seçilen aday | 2. sıradaki (sipariş satırı) | 3. sıradaki (sipariş satırı) |
| Sorular | durum | durum, şirket para birimi, tarih |
| Sonuç | **27.660,50 / 39 satır** (hakem sayısı) | **373.000 / 11 satır** (hakem sayısı) |
| Kontroller | hepsi geçti, onaylandı | (aşağıdaki hata yüzünden) durdu |
| Kullanıcıdan cevap | 3 (aday, durum, onay) | 4 |

**Gerçek çalıştırmanın bulduğu hata (düzeltildi):** ERPNext'te şirket para birimindeki tutar seçildikten sonra ölçü hâlâ belgenin para birimi kolonunu "birim" olarak taşıyordu; birim kontrolü haksız yere durdurdu. Artık şirket para birimine getirilen tutar birim taşımıyor.

**Bunun bedeli (bilerek, testte yazılı):** çevrilmiş tutarın birimi bilinmiyor; Odoo test dünyasındaki son tuzak (defterini dolarla tutan ikinci şirket) keşifle yakalanmıyor. Keşif siparişin para birimini biliyor, her şirketin hangi para birimine çevirdiğini bilmiyor.

**Test:** keşif → sorular → onay → yayın zinciri test dünyasında uçtan uca: yayınlanan sayılar elle hesaplananlar (6.000 / 6 satır).

## 2026-12-19 — F2.5: mutabakat ve sorular (`feat/f2.5-reconciliation`)

Plan bu adım için "en riskli parça; önce küçük deneme; fikir tutmuyorsa dur" diyordu. **Fikir tuttu**, bir farkla (aşağıda).

**Puanlar: sorular, doğru profili bilen biri tarafından cevaplandıktan sonra** (`bench/discovery/run.py` bunu taklit ediyor)

| Şema | İşlem tablosu sırası | Soru | Yanlış kalan | İşaretlenmemiş yanlış | Join | Rol |
|---|---|---|---|---|---|---|
| Odoo test dünyası | 1 | 2 | yok | yok | 5/5 | 6/6 |
| ERPNext test dünyası | 1 | 2 | yok | yok | 1/1 | 6/6 |
| **Gerçek Odoo 19** | 2 | **1** | **yok** | yok | 3/5 | 4/6 |
| **Gerçek ERPNext 15** | 3 | **3** | **yok** | yok | 1/1 | 2/6 |

Eşiklere göre: işlem tablosu ilk 5'te ✔, işaretlenmemiş yanlış 0 ✔, soru ≤ 3 ✔ (1 ve 3), onaysız yayın yok ✔. **Tutmayan iki eşik aynı:** gerçek kurulumlarda join %67 (eşik %90) ve rol %50 (eşik %80). Kalan kaçırmaların altısından beşi boyut, biri ERPNext'te miktar.

**Sayı açısından sonuç:** dört şemada da, soruları cevapladıktan sonra hangi satırların sayıldığı, tutar ve tarih doğru. Yani dashboard'un ana sayısı hakem sayısına 1–3 soruyla ulaşıyor.

**Keşfin kendi bulduğu (soru sormadan):**
- ERPNext dünyası: `parenttype = 'Sales Order'` (tüm satırlar toplamı vermiyor, bu türün satırları veriyor).
- Odoo dünyası: `display_type IS NULL` (o kolonun dolu olduğu satırların tutarı sıfır).
- İki dünyada da para birimi kolonu ve kur kolonu; ERPNext'te iki tutarın aynı tutarın iki para birimindeki hali olduğu ve aralarındaki kur.
- Durum kolonu: Odoo'da `state`, ERPNext dünyasında `docstatus`, gerçek ERPNext'te `status` (ikisi de çalışıyor).

**Sorulan sorular (gerçek kurulumlar):**
- Odoo: "state'in hangi değerleri sayılır?" (sale 19, draft 4, sent 1). Veride tek para birimi olduğu için kur sorulmadı.
- ERPNext: durum; "iki para birimindeki tutardan hangisi şirketin?"; "hangi tarih?" (dört aday).

**Planla fark:** kurun yönü mutabakattan çıkmıyor. Satır ve başlık aynı kurla çevrildiği için yanlış yön de "tutuyor"; bunu gösteren test var. Kur yönü bu yüzden kanıt değil soru. Kanıt merdiveninde bunu ancak şirket para biriminde ayrı tutulan bir toplam (ERPNext'te var) ya da insan çözer.

**Dürüst sınırlar:**
- "Bilen biri cevapladı" bir taklit: seçeneklerden doğru profile en yakın olanı seçiyor. Gerçek kullanıcının seçeneği anlayıp anlamadığını ölçmüyor.
- Boyut ve miktar için soru yok; yanlışsa kullanıcı onay ekranında değiştirir (F2.7), bu da müdahaledir ve bugün sayılmıyor.
- Ölçümler iki görülmüş şemada; ayrılmış üç şema hâlâ kapalı.

## 2026-12-19 — F2.3 + F2.4: ilişkiler ve roller (`feat/f2.3-relations-roles`)

Keşif artık uçtan uca bir **taslak profil** çıkarıyor ve puanlayıcıyla ölçülüyor (`bench/discovery/run.py`). Filtre ve para birimi henüz yok (F2.5, F2.6); taslak bunlar için "emin değilim" diyor.

**Puanlar (bugünkü hal; eşikler değiştirilmedi)**

| Şema | İşlem tablosu sırası | Join | Rol | Yanlış | İşaretlenmemiş yanlış | Soru |
|---|---|---|---|---|---|---|
| Odoo test dünyası | 1 | 5/5 | 5/6 | ölçü, satırlar | yok | 2 |
| ERPNext test dünyası | 1 | 1/1 | 6/6 | satırlar | yok | 2 |
| **Gerçek Odoo 19** | 2 | 3/5 | 3/6 | satırlar | yok | 2 |
| **Gerçek ERPNext 15** | 3 | 1/1 | 2/6 | ölçü, satırlar | yok | 3 |

Test dünyalarında eşikler tutuyor. **Gerçek kurulumlarda tutmuyor:** join %67 (eşik %90), rol %42 (eşik %80). "İşaretlenmemiş yanlış" her yerde sıfır.

**Neyin tuttuğu:** satır kimliği, belge bağı, tarih (dört şemada da doğru), asıl tutar kolonu (mutabakatla, ada bakmadan bulundu: Odoo'da `price_subtotal` ↔ `amount_untaxed`).

**Neyin tutmadığı ve nedeni (ölçüldü):**
- *Ölçü, gerçek ERPNext:* doğru kolon ailesi bulundu ama belge para biriminde (`net_amount`); beklenen şirket para birimindeki (`base_net_amount`). Para birimi F2.5'in işi; "emin değilim" dendi.
- *Miktar (ikinci ölçü), gerçek Odoo:* dört miktar kolonu var (sipariş edilen, teslim edilen, faturalanan, faturalanacak); biçim hangisi olduğunu söylemiyor.
- *Boyutlar:* kaçırılan rollerin çoğu bunlar. Baktım, **beklenen boyutların bir kısmı demo veride hiçbir şeyi bölmüyor:** gerçek ERPNext'te ürün grubunun tek değeri var, bölge kolonu tümüyle boş; gerçek Odoo'da satış ekibi satış temsilcisiyle aynı bölmeyi veriyor (her ekipte tek kişi), o yüzden biri düşüyor. Keşif bunların yerine veride gerçekten bölen boyutları koydu (müşteri, depo, satış temsilcisi, mali pozisyon). Odoo'da kategori üç adım ötede olduğu için hiç aranmadı.
- Yani boyut "yanlışları" hata değil seçim farkı: elle yazdığım profil şemaya bakılarak yazıldı, keşif veriye bakıyor. Ama eşik bugünkü haliyle bunu saymıyor ve **eşiği ben değiştirmiyorum**.

**Yapılan ayarlar (hepsi görülmüş şemalarda, hiçbiri ürüne özgü değil):** ev işi FK'ları boyut sayılmaz; ad önce şemanın geleneğinden, sonra devretmeden, en son benzersiz metin kolonundan gelir; boyutlar veride nasıl böldüklerine göre sıralanır; aynı bölme tek boyuttur. Ayrılmış dünyalara bakılmadı (koruma testi geçiyor).

**Kontrol noktası 2 için karar konusu:** boyutların nasıl ölçüleceği. Seçenekleri kanıtıyla ayrıca getireceğim; F2.5 ve F2.6 bitmeden rol oranı zaten son halini almıyor.

**Geçici erişim:** ölçüm için açılan hesaplar yeniden kilitlendi.

## 2026-12-19 — F2.1 + F2.2: profilleyici ve işlem tablosu adayları (`feat/f2.1-table-profiler`)

**Profilleyici, gerçek kurulumlarda (her şey kaynakta, tablo başına bir toplam sorgusu):**

| | Tablo | Satırı olan | Kolon | Süre |
|---|---|---|---|---|
| Odoo 19 (PostgreSQL) | 534 | 230 | 5.274 | 5,3 sn (hepsi; istatistikler hiç toplanmadığı için 463 tablonun tahmini yoktu) |
| ERPNext 15 (MariaDB) | 702 | 136 | 3.706 | 1,5 sn |

Demo verisi küçük; büyük tabloda tavan 100.000 satır ve 30 sn. Bu ölçek için iki aşamalı kısa liste gerekmedi.

**Aday sıralaması (gerçek kurulumlar, ilk çalıştırma, ayar yapılmadan):**

| Sıra | Odoo | ERPNext |
|---|---|---|
| 1 | yevmiye satırı (fatura satırları) | büyük defter kaydı |
| 2 | **sipariş satırı** → sipariş (bildirilmiş FK) | stok defteri |
| 3 | satın alma satırı | **sipariş satırı** → sipariş (`parent` değerlerinin hepsi orada) |
| 4 | fırsat | satış faturası satırı |
| 5 | stok hareketi | satın alma satırı |

Eşik "beklenen tablo ilk 5'te": ikisinde de sağlandı (2. ve 3.). Tek düzeltme sıra için değil doğruluk içindi: ERPNext'te fatura satırı hem faturasına hem geldiği siparişe işaret ediyor ve ikisinin de değerleri tam kapsanıyor; ilk hali "en çok satırı olan belge"yi seçip siparişe bağladı. Kural "kapsadığı belge" oldu (faturaların hepsinin satırı var, siparişlerin bir kısmı faturalanmış).

**Gözlemler:**
- Odoo'da sipariş satırının kendi tarihi yok; tarih başlıkta. Belge–satır birimi bu yüzden zorunlu: yalnız "tutarı ve tarihi olan tablo" arandığında sipariş satırı hiç aday olmuyor.
- "Ev işi kolonları" ada bakmadan çıktı: Odoo'da `create_date, create_uid, write_date, write_uid, id, name`; ERPNext'te `creation, modified, owner, docstatus, idx, ...`. `docstatus`'un burada çıkması doğru (her tabloda var) ama o aynı zamanda sayılacak kayıt filtresi; filtre adımında ayrıca ele alınacak.
- İki şemada da tutarı **ve** iş tarihi olan yalnız 13 tablo var; aday uzayı sanıldığından küçük.
- Hangisinin "asıl" olduğunu biçim söylemiyor (yevmiye mi, sipariş mi): kullanıcı adaylardan seçer (1 müdahale). Bu beklenen sonuç.

**Odoo test dünyasına FK eklendi** (Odoo gerçekte FK bildiriyor; dünya bunu taşımıyordu). Gerçek PostgreSQL'de yeniden doğrulandı.

**Geçici erişim:** ölçüm için `tj_all` hesapları iki veritabanında geçici şifreyle açıldı, iş bitince yeniden kilitlendi.

## 2026-12-19 — F2.0: keşif için ölçüm düzeni (`feat/f2.0-discovery-bench`)

Keşif kodundan önce yazıldı: puanlayıcı, eşikler, ayrılmış dünyalar, iki koruma testi.

**Puanlayıcı neyi yakalıyor (iki görülmüş dünyada denendi):**

| Öneri | Puan |
|---|---|
| Elle yazılmış profilin kendisi | Tam: 5/5 join, 6/6 rol, yanlış yok |
| Aynı okuma, başka yazım ve başka rol numaraları | Tam (değere bakıyor, metne değil) |
| Kur ters uygulanmış | `measure` yanlış; işaretlenmemişse eşik düşüyor, "emin değilim" dendiyse düşmüyor |
| Durum filtresi eksik | `rows` yanlış: 3 satır fazla |
| Başka tarih | `date` yanlış |
| Başka işlem tablosu | Her şey yanlış; tablo sırası yine raporlanıyor |

**Ayrılmış dünyalar ve neden bunlar:** görülmüş ikisinde olmayan zorlukları taşıyorlar.
- `northwind`: satırın kendi kimliği yok; satır tutarı kolon değil hesap (fiyat × miktar × iskonto); durum yok; başlıkta toplam yok (mutabakat yapılamaz).
- `dolibarr`: tablo ön eki, `fk_*` anahtarlar, sayı olarak durum, tutar iki para biriminde, aynı biçimde ikinci bir belge (fatura).
- `logo`: Türkiye'de yaygın muhasebe paketi düzeni; adların hiçbiri neye işaret ettiğini söylemiyor, belge türü işareti çeviriyor (iade), alışlar satışlarla aynı tabloda, para `FLOAT`.

**Sınırları (dürüstçe):**
- Bu dünyaları keşfi yazacak olan ben yazdım. Ayrım bilgisizlikten değil, kuraldan geliyor: keşif kodu ve testleri klasörü okuyamaz (test denetliyor), ayar yaparken bakılmayacak.
- Küçükler (8–11 tablo): "ilk 5 aday" ölçüsü bunlarda kolay. Görülmüş şemalar bu yüzden gerçek kurulumlarda da (yaklaşık 600 ve 700 tablo) puanlanacak.
- `logo` adları hatırlanan düzene göre, satıcının dosyasından değil. SQL Server burada yok; o dünya yalnız DuckDB'ye çevrilerek çalıştı. `dolibarr` gerçek MariaDB'de de çalıştı.

**Düzen değişikliği:** dünya makinesi `tests/dashboards/support.py`'den `bench/discovery/worlds.py`'ye taşındı; testler oradan alıyor. DuckDB, MySQL'in `DOUBLE(24,8)` türünü kabul etmediği için çeviride boyut atılıyor.

## 2026-12-19 — F1.9: en dar Superset rolü (`feat/f1.9-superset-role`)

**Yöntem:** `tj_publisher` adlı rol ve kullanıcı açıldı; tahmini en dar yetki kümesiyle gerçek Superset testleri (7 test) o hesapla koşuldu, eksik çıkan eklendi, sonra her yetki tek tek çıkarılıp yeniden koşuldu.

| Çıkarılan yetki | Sonuç |
|---|---|
| `can read` SecurityRestApi | 3 test düştü (CSRF alınamıyor) |
| `can import` ImportExportRestApi | 3 düştü |
| `can read` Database / Dataset / Chart / Dashboard (her biri) | 3 düştü |
| `can write` Dataset / Chart / Dashboard (her biri) | 1 düştü (grafik silme, geri alma) |
| Bağlantıya `database access` | 2 düştü (grafik sorguları) |
| Hepsi yerinde (9 yetki + bağlantı erişimi) | **7 geçti** |

**İki bulgu, ikisi de koda yansıdı:**
1. Bağlantının hesabını okumak (`/database/{id}/connection`) `can write Database` istiyor: bağlantı ekleyip değiştirme yetkisi. Dar rol için fazla. Hesap adı okunamazsa GRANT cümleleri yer tutucuyla yazılıyor; yayın engellenmiyor.
2. Admin'in yayınladığı dashboard'u dar hesap güncelleyemedi: Superset "dataset var ve üstüne yazma yetkin yok" diyor ama dışarıya 500 + HTML sayfa veriyor. İstemci bunu "giriş sayfası" sanıyordu; artık 500'ü ayırıp sahiplik olasılığını söylüyor.

## 2026-12-19 — F1.8: komutlar ve ayarlar (`feat/f1.8-commands`)

**Gerçek çalıştırma (Odoo 19 demo + Superset 6.1, Truejoin'in kendi yapılandırma dosyasıyla):**

| Komut | Sonuç |
|---|---|
| `profile check` | 10 satır sonuç, durduran yok |
| `dashboard publish` (taslak) | Reddetti: "The profile is a draft" |
| `profile certify --by yasin` | Dosyaya onay yazıldı |
| `dashboard publish --dry-run` | Ne olacağını ve 6 GRANT cümlesini yazdı, hiçbir şey yazmadı |
| `dashboard publish` | 9 grafik; toplamlar kaynakla aynı (27.660,5 / 19 / 39) |
| `dashboard status` | "published, as it was left" |
| Profilde koşulu değiştir → `status` | "Profile: draft" ve "Publishing now would rewrite: <dataset>" |
| `config validate --production` (http adresle) | Reddetti |
| Denetim kaydı | Onay ve yayın satırları var; şifre yok |

**Gerçek çalıştırmanın gösterdiği ve düzeltilen hatalar:**
- Özetin kısa hali `sha256:da6f3` çıkıyordu (ön ek yüzünden 5 karakter). Artık 12 karakter, ön eksiz (`Profile.digest`). Superset'teki onay damgası da aynı hatayı taşıyordu.
- `status` başlığı varsayılan dil yerine İngilizce kuruyordu.
- Konsol, dosyadan okunan ayarları da listeliyor: `superset.password` düz görünecekti. `.password` gizli ayar eklerine alındı; testi var.
- Konsolun Türkçe sözlüğüne üç yeni etiket eklendi (testi zorunlu tutuyor).

**Kararlar:**
- `superset` bloğu yalnız dosyadan (plandaki "tehlikeli ayar" yerine daha sıkısı): dashboard'ların nereye, kim adına gönderileceği tarayıcıdan değişmemeli.
- Varsayılan Superset bağlantısı veritabanının adaşı; farklıysa `superset.connections` ya da `--connection`.

## 2026-12-19 — F1.7: yayın güvenliği (`feat/f1.7-publish-safety`)

**Önce denendi: mühür nerede dursun? (gerçek Superset 6.1)**

| Yer | Sonuç |
|---|---|
| Dashboard `json_metadata` içinde kendi anahtarımız | **Reddedildi** (400, `Unknown field`) |
| Dashboard `external_url` | Yazılıyor ama API geri vermiyor; okunamıyor |
| Dataset `extra` (serbest JSON) | **Yazılıyor, geri okunuyor** |
| Truejoin tarafında saklamak | Denenmedi: durum tutmak gerekir, başka makineden yayında kaybolur |

Seçilen: dataset `extra`. Truejoin durum tutmuyor; mühür nesneyle birlikte geziyor. Mühür silinirse "mühürsüz" sayılıp yazılmıyor (güvenli tarafta kalıyor).

**İkinci soru: mühür yazmadan önce hesaplanabilir mi?** Superset geri verirken üç şeyi kendi değiştiriyor: grafik `params` içine `datasource` ekliyor, yerleşimde `chartId`'yi yeniden numaralıyor, filtrede `datasetUuid`'yi `datasetId` yapıyor. Bunlar özetin dışında bırakılınca gönderilen ile geri okunan aynı özeti veriyor; gerçek Superset'te iki kez yayınla doğrulandı. Böylece mühür paketin içinde gidiyor (tek yazma) ve "geri okunan = gönderilen" denetimi de aynı özetle yapılıyor.

**Ölçümler (gerçek Superset 6.1 + PostgreSQL, entegrasyon testi)**

| Adım | Sonuç |
|---|---|
| İlk yayın | 9 grafik; toplam = elle hesaplanan = kaynağın kendi toplamı |
| Tekrar yayın | Sapma yok, aynı nesneler |
| Superset'te bir grafiğin adını değiştir | Durdu: `chart 'By hand' was changed`; hiçbir şey yazılmadı |
| `force` | Üstüne yazdı |
| Profilden bir boyut çıkar | `Top Product` grafiği silindi, 8 kaldı |
| Geri al | Dashboard, grafikler, dataset silindi |
| Okuma yetkisi olmayan hesap | `permission denied`; hata GRANT cümlelerini taşıyor; Superset'te iz kalmadı |

Birim testleri sahte bir Superset ile koşuyor (`tests/dashboards/fake_superset.py`); gerçeğinin gözlenen davranışlarını taklit ediyor (yeniden numaralama, eski grafiklerin bağlı kalması, CSRF'siz isteğe giriş sayfası). Grafik sorgularını test dünyasında gerçekten çalıştırıyor.

**Kararlar (kanıtla):**
- Taslak profil yayınlanmaz; `allow_draft` ile yayınlanırsa "onaylı" görünmez ve uyarı döner.
- Yetki hatasında ilk yayın geri alınır; güncellemede dashboard yerinde kalır ve mesaj bunu söyler (eskisini silmek daha kötü).
- Kaynak verilmezse karşılaştırma yapılmaz; rapor `compared = False` der.

**Açık:** MySQL'de GRANT cümlesinde host kısmı `'%'` yazılıyor (bilinemiyor). SQL Server ve Oracle bağlantılarıyla yayın denenmedi.

## 2026-12-19 — F1.6: Superset paketi ve istemci (`feat/f1.6-superset-bundle`)

**Önce iki açık soru denendi (gerçek Superset 6.1):**

| Soru | Denenen | Sonuç |
|---|---|---|
| Var olan bağlantı kullanılabilir mi? | Veritabanı dosyası olmadan içe aktarma | 500 |
| | Maskeli adresle, şifresiz veritabanı dosyası | 500 |
| | Veritabanı dosyası yok + `sparse=true` | **200; sorgu var olan bağlantıdan çalıştı** |
| Yerel filtre biçimi | `targets: [{column, datasetUuid}]`, tarih için `filter_time` | Sayfada 4 filtre, seçenekleriyle geldi (ekran görüntüsü) |

Seçilen: `sparse=true`. Sonuç: pakette veritabanı adresi ve şifresi yok; plandaki "şifreyi şifreli depoda tut" yedeğine gerek kalmadı.

Yan bulgu: aynı dataset uuid'si başka bağlantıya taşınınca içe aktarma 500 veriyor. Kimliğe bağlantının uuid'si girdiği için ürün kodunda bu durum oluşmuyor.

**Ölçümler**

| Nerede | Sonuç |
|---|---|
| Gerçek Odoo 19 → Superset (`odoo19sanal_tj` bağlantısı) | 9 grafik, 4 filtre. Ciro 27.660,50, 19 sipariş, 39 satır (= `sale.report`). İki kez yayın: aynı nesneler |
| Gerçek ERPNext 15 → Superset (MariaDB) | 9 grafik. 373.000 / 6 sipariş / 11 satır (= Sales Analytics) |
| İki test dünyası → Superset (entegrasyon testi) | Toplamlar ve üç kırılım elle hesaplananla aynı; boş etiketli satır dahil |
| Birim testleri | Paket 14, istemci 10 (sahte sunucuyla) |

**Görülenler (düzeltilmedi, not):**
- Superset'in kullandığı veritabanı hesabının profildeki tablolarda `SELECT` yetkisi olmalı. Yoksa grafik `permission denied` veriyor; içe aktarma yine "OK" diyor. Yayından sonra sorgu çalıştırma bu yüzden şart (F1.7'de yayın akışına bağlanacak, GRANT listesi üretilecek).
- Ciro kartı "27.7k" gösteriyor: kalıpta `total_1` biçimi `number`. Para biçimi profilden gelmeli (birim bilgisiyle birlikte).
- Tek kartlı satır artık sayfayı kaplamıyor (kart genişliği en çok 3).
- `is_managed_externally` yazılıyor ama Superset API'den düzenlemeye izin veriyor (önceden ölçülmüştü); sapma denetimi F1.7.
- Denemeler için yerel Odoo'da `bi_ro` rolüne 6 tabloda `SELECT` verdim, MariaDB'de `tj_pub` adlı salt okunur hesap açtım (yalnız bu deneme ortamı).

**Ortam:** Superset: `SUPERSET_CONFIG_PATH=/home/claude/ssrun/superset_config.py /home/claude/venv-ss/bin/gunicorn -w 2 -b 127.0.0.1:8088 "superset.app:create_app()"`. Bağlantılar: `warp_it_pg`, `warp_it_my`, `erpnext15_real`.

## 2026-12-19 — F1.5a: kontroller (`feat/f1.5-checks`)

**Ne yapıldı:** profilin kendi verisine karşı denetimi. Tasarım kuralı: soru kaynağa sorulur, cevap tek satırdır.

**Ölçümler**

| Nerede | Sonuç |
|---|---|
| İki dünya, DuckDB (birim) | Doğru profil: durduran yok. 6 tuzak profili: hepsi yakalandı |
| Gerçek PostgreSQL 16 + MariaDB 10.11 (entegrasyon) | 4 geçti |
| Gerçek Odoo 19 demo, salt okunur | 3 sorgu, 0,08 sn; 39 satır, satırlar = başlıklar; durum filtresi 50 satırın 11'ini, 34.870,50'nin 7.210'unu dışarıda bırakıyor |
| 2.000.000 satır + 500.000 sipariş (deneme tablosu, PostgreSQL) | **3 sorgu, geri gelen 3 satır, 4,5 sn.** Hiçbir satır taşınmadı |

**Gerçek motorun yakaladığı hata:** başlık sorgusunda `lines` takma adını kullanmıştım; DuckDB kabul etti, MariaDB reddetti (ayrılmış sözcük). Gerçek motor testi olmasa görülmezdi. Takma adlar değişti.

**Kararlar (sormadan, kanıtla):**
- Başlık toplamı profilde açık bir alan (`header`). Keşif bunu F2'de kendi önerecek; şimdilik elle yazılıyor.
- `excluded_share` durdurmaz, gösterir (`info`): hangi koşulun doğru olduğuna insan karar verir; araç payı söyler.
- Tolerans: satır–başlık farkı %0,5 veya 0,01 (yuvarlama). Ölçümden önce yazıldı, gevşetilmedi.
- `label_nulls` %5 üstünde uyarı.

**Açık:** F1.5b (yukarıda TODO'da). SQL Server ve Oracle'da kontrol sorguları denenmedi (Docker yok); sözdizimi dört dile göre yazıldı ama kanıt yalnız PostgreSQL ve MariaDB için var.

## 2026-12-19 — Not: DuckDB'nin amaçlanan kullanımı ve bugünkü kod

**İstenen (kullanıcı):** kaynakta süz, ilgili veriyi çek, DuckDB'de birleştir. Tam tablo yükleyip üstünde sorgu koşmak değil; farklı sorgular için ayrı DuckDB'ler ve kaynak yönetimi; büyük OLAP değil.

**Bugünkü kod ne yapıyor (ölçüldü, gerçek Odoo):** planlayıcının tercih sırası `yeniden kullan → tablo tam → dilim → reddet` (`application/olap/planner.py`). Tablo 500.000 satırın altındaysa (`full_load_max_rows`) dilim hiç denenmiyor.

| Sorgu | Varsayılan ayar | Tam yükleme kapalıyken (`FUSION_FULL_LOAD_MAX_ROWS=1`) |
|---|---|---|
| Filtreli join (`state = 'sale'`) | İki tablo **bütünüyle**: 24 satır × 51 kolon, 50 × 45 | **Dilim:** `sale_order` 19 satır × 2 kolon (filtre kaynakta), `sale_order_line` 3 kolon. Sonuç aynı: 27.660,50 |
| Filtresiz `COUNT(*)` | Tam yükleme | Reddedildi |
| Alt sorguya sarılmış aynı join | Tam yükleme | Reddedildi (analiz alt sorgunun içini görmüyor) |

Yani dilim mekanizması var ve istenen gibi çalışıyor, ama **varsayılan onu ikinci sıraya koyuyor**. Ayrıca kullanılmayan tablo (`product_product`) hiç yüklenmedi; bu kısım zaten doğru.

**İstenenle arasındaki üç fark (çekirdek için, dashboard işinin dışında):**
1. Tercih sırası: filtre varsa önce dilim denenmeli; tam yükleme yalnız filtresiz küçük tablo için kalmalı.
2. Filtresiz toplamlar (`COUNT`, `SUM`) kaynağa itilebilir; bugün ya tablo yükleniyor ya reddediliyor.
3. Alt sorguya sarılı SQL'de dilim çıkarılamıyor.

Ayrıca bugün tek bir paylaşılan DuckDB deposu var; "sorgu başına ayrı DuckDB" bugünkü yapıda yok (ayrıntısına bakmadım).

**Dashboard işine etkisi:** `ANALIZ.md` 5.8. Kısaca: dashboard kodu DuckDB'ye tablo yüklemez; kontroller ve keşif toplamı kaynakta hesaplar.

## 2026-12-19 — F1.4a: tuzaklı test dünyaları (`feat/f1.4-trap-fixtures`)

**Karar, kanıtıyla: testler hangi motorda koşacak?** Profil SQL'i kaynak veritabanının diliyle üretiliyor; onu sınamak için bir motor lazım ve Docker her yerde yok. Denedim: üretilen PostgreSQL SQL'i DuckDB'de doğrudan da çalışıyor; MySQL SQL'i (ters tırnak) çalışmıyor ama sqlglot ile çevrilince çalışıyor. Çevrilmiş hali iki dilde de doğru sonucu verdi (100 EUR ÷ 0,025 = 4.000). Bu yüzden:

- **Birim testleri:** dünya kendi diliyle yazılı, bellek içi DuckDB'ye çevrilerek yükleniyor. Her yerde koşar.
- **Entegrasyon testleri:** aynı sorgular çevrilmeden gerçek PostgreSQL ve MySQL/MariaDB'de. "Çeviri soruyu değiştirmedi" kanıtı bu.

İkisi de aynı elle hesaplanmış sayıları veriyor (burada: PostgreSQL 16 ve MariaDB 10.11'de geçti).

**Dünyalar ve doğru sayılar (elle hesap):**

| | Satır | Belge | Ciro | Miktar |
|---|---|---|---|---|
| Odoo benzeri | 6 | 5 | 6.000,00 | 13 |
| ERPNext benzeri | 4 | 3 | 5.750,00 | 9 |

**Tuzakların verdiği yanlış sayılar (her biri testte doğrulanıyor):**

| Tuzak | Odoo dünyası | ERPNext dünyası |
|---|---|---|
| Durum filtresi yok | 24.076 | 23.526 |
| Kur çevrilmemiş | 2.100 | 1.850 |
| Kur ters uygulanmış | 2.002,50 (çarpılmış) | 1.752,50 (bölünmüş) |
| Çoğalan join / yabancı satır | 7.500 | 5.873 |

İki dünyada kur **ters yönde** (Odoo böler, ERPNext çarpar): mutabakatın yönü bulup bulamayacağını (F2.5) tam bu sınayacak.

**Öğrenilen:** MySQL'de `"x"` bir metindir, ad değil. Sorgu sararken adlar motorun kendi tırnağıyla yazılmalı (`ident`); kontroller de (F1.5) SQL'i böyle kurmalı.

**Eklenen:** `WARP_MYSQL_HOST` (PostgreSQL için olanın eşi): Docker'sız yerde MySQL/MariaDB testlerini kendi sunucuna bağlar.

## 2026-12-19 — F1.3: dataset SQL üretici (`feat/f1.3-dataset-sql`)

**Karar, kanıtıyla: yasak listesi değil izinli liste.** Projedeki ölçü ifadesi denetimi (`sqlglot_semantic._expression_sql`) alt sorgu, tablo, toplam ve pencereyi yasaklıyor. Aynı kuralı 33 saldırı girdisinde denedim: **23'ü geçti.** Geçenlerden bazıları:

| Girdi | Ne yapar |
|---|---|
| `query_to_xml('select * from res_users', …)` | Herhangi bir tabloyu okur |
| `pg_read_file('/etc/passwd')`, `LOAD_FILE(…)` | Sunucudan dosya okur |
| `dblink(…)`, `UTL_HTTP.REQUEST(…)`, `OPENROWSET(…)` | Dışarıya bağlanır |
| `pg_sleep(10)`, `BENCHMARK(…)` | Sunucuyu meşgul eder |
| `set_config('role', …)`, `@@version`, `SUSER_NAME()` | Oturumu değiştirir ya da bilgi sızdırır |

Hepsi sqlglot'ta sıradan bir fonksiyon çağrısı; alt sorgu ya da tablo düğümü yok. Bu yüzden bir düğüm türü ancak listede olduğu için kabul ediliyor (aritmetik, karşılaştırma, `CASE`, `COALESCE`, `CAST`, metin ve tarih fonksiyonları, JSON'dan değer alma). Listede olmayan her şey adıyla reddediliyor.

**Mevcut kod açık mı?** Baktım: değil. Ölçü ifadeleri DuckDB'de çalışıyor ve depo `enable_external_access = FALSE` ile kilitli; `read_text('/etc/hostname')` kilit açıkken okuyor, kilitliyken "Permission Error" veriyor (denendi). Profil ifadeleri ise **kaynak veritabanında** çalışacak, orada böyle bir kilit yok; izinli liste bu yüzden gerekli.

**Gerçek veritabanlarında üretilen SQL:**

| | Ciro | Belge | Satır | Tekil satır | Hakem |
|---|---|---|---|---|---|
| Odoo 19 (PostgreSQL) | 27.660,50 | 19 | 39 | 39 | 27.660,50 / 19 |
| ERPNext 15 (MariaDB) | 373.000,00 | 6 | 11 | 11 | 373.000 / 6 |

Satır = tekil satır: join'ler satır çoğaltmıyor.

**Yolda bulunanlar:**
- **YAML tuzağı:** tırnaksız `on:` anahtarı YAML'da `true` olarak okunuyor; elle yazılan profilde join kayboluyordu. Alanın adı `match` oldu.
- **Oracle katlama:** takma adlar tırnaksız yazılıyor. Tırnaklı `"l"` ile ifadedeki tırnaksız `l.id` Oracle'da farklı adlar olurdu. Tablo adları ve çıktı kolonları tırnaklı, ifadenin içindeki adlar yazarın bıraktığı gibi.
- İfadedeki yorumlar SQL'e geçmiyor.
- `TRUNC`: PostgreSQL'de sqlglot'un türü var (izinli), Oracle'da yok (ada göre, yalnız Oracle için izinli).

**Sınır:** SQL Server ve Oracle için yalnız üretilen metin test edildi; gerçek sunucuda çalıştırılmadı (Faz 4). İzinli liste dar tutuldu; gerçek şemalarda meşru bir fonksiyon reddedilirse listeye testle eklenecek.

## 2026-12-19 — F1.2: profil modeli (`feat/f1.2-profile-model`)

**Tasarım kararı: onay neyin onayı?** Profilin iki yüzü var: *tanım* (dashboard'un okuduğu: tablolar, join'ler, koşullar, ifadeler) ve *anlatım* (başlık, gerekçe, kanıt). Onay tanımın özetine (sha256) bağlı. Durum saklanan bir alan değil, hesaplanıyor: özet tutuyorsa `certified`, tutmuyorsa `draft`. Böylece "onaylı dosyayı elle değiştirip onaylı bırakmak" mümkün değil.

**Testle sabitlenen ayrıntılar:**
- Koşulu, ifadeyi, join türünü, tabloyu, diyalekti değiştirmek ya da rol silmek → taslak.
- Başlığı, gerekçeyi, kanıtı değiştirmek → onaylı kalır.
- İfadede boşluk farkı değişiklik sayılmaz; ama tırnak içindeki boşluk sayılır (`'sale'` ≠ `'sale '`). İlk yazdığım hali tırnak içini de eşitliyordu; değeri değiştiren bir düzenlemeyi kaçırırdı.
- Join yalnız kendinden önceki tabloya bağlanabilir; ileriye bağlanan reddedilir.
- Kanıtı yazılmamış parça `unstated` görünür; "zayıf kanıt" ile "kanıt yok" ayrı.

**Sınır:** model ifadeleri ayrıştırmıyor (domain katmanı sqlglot kullanamaz). `s.state = 'sale'; DROP …` gibi bir ifade burada geçer; onu F1.3'teki üretici reddedecek. F1.3 bitmeden profil hiçbir yerde çalıştırılmıyor.

## 2026-12-19 — F1.1: kalıp modeli (`feat/f1.1-pattern-model`)

**Adlar değişti:** paket `dashboards` (planda `packs` idi); kodda roller İngilizce. Plan dosyalarındaki yollar güncellendi.

**Tasarım kararı:** değişken sayılı rol (`olcu[1..n]`) yerine sabit yuvalar (`measure_1..3`, `dimension_1..4`). Gerekçe: "her ölçü için bir KPI" demek kalıp dosyasına bir şablon dili sokuyordu; sabit yuvalarda her grafik düz yazılıyor ve bağlanmayan rolün grafiği kendiliğinden düşüyor (`usable`). Bedeli: en çok 3 ölçü, 4 boyut.

**Davranış (testli):**
- En az bağlama (`row_id`, `date`, `measure_1`) yine dashboard çiziyor: 2 KPI + trend.
- Bağlanmayan her rol için düşen grafik ve nedeni listeleniyor (onay ekranı bunu gösterecek).
- Grafik başlıkları rol adını yer tutucu olarak alıyor (`{measure_1} by {dimension_1}`); profilin verdiği ad yazılıyor.
- Kalıp dosyası wheel'e giriyor (wheel derlenip bakıldı).

**Küçük ders:** YAML'da virgüllü metin tırnaksız yazılınca eşleme bozuluyor; hata mesajı dosyayı ve yeri söylediği için hemen bulundu.

## 2026-12-19 — F1.0: ADR 16 (`feat/f1.0-adr-dashboards`)

Sekiz tasarım kararı kabul edildi ve ADR olarak yazıldı. Yalnız belge; kod değişmedi. Numara 0016 oldu, çünkü 0015'i F0.4a'nın güvenlik kararı aldı. Sıradaki: F1.1 (kalıp modeli ve `islem` kalıbı).

## 2026-12-19 — F0.4a: veritabanının bildirdiği adlar (`feat/f0.4-reported-identifiers`)

**Karar (kabul edildi, ADR 15):** katı kural aynen kalır; onu geçemeyen ad yalnız veritabanının kataloğunun bu adaptöre bildirdiği adlardan biriyse, harfi harfine, tırnaklanır. İstekten gelen ad kümeye asla eklenmez.

**Değişen:** `Dialect.quote_reported`, `SafeQueryBuilder.report` ve `quote`; PostgreSQL ve MySQL adaptörlerinde sorgu kurucu artık adaptör başına (sınıf başına değil) ve `get_tables` / `get_table_schema` adları kaydediyor; `DatabaseAdapter.quote_identifier`; `SampleReader` adaptör üzerinden tırnaklıyor.

**Kanıt:**

| Deneme | PostgreSQL 16 | MariaDB 10.11 |
|---|---|---|
| Adında kapanış tırnağı ve `DROP TABLE` olan tablo: bildirilmeden | Reddedildi, SQL gitmedi | Reddedildi, SQL gitmedi |
| Aynı tablo: bildirildikten sonra | Okundu, boşluklu kolona göre sıralandı | Okundu, sıralandı |
| Addaki komut çalıştı mı | Hayır, diğer tablo yerinde | Hayır, diğer tablo yerinde |
| Aynı metin, bildirilmemiş ad olarak | Reddedildi | – |

**Gerçek ERPNext 15, Truejoin üzerinden:**

| Yol | Sonuç |
|---|---|
| `GET /tabSales Order` | 200 |
| SQL: `tabSales Order Item` ⋈ `tabSales Order`, `docstatus = 1` | 373.000 / 6 sipariş (hakemle aynı) |
| `describe_table`, `search_data`, `aggregate_data`, `list_metrics`, şema route'u | 4xx: "Only alphanumeric, underscore, and dot allowed" |

**Neden ikiye bölündü:** araç katmanı adları DuckDB SQL'ine tırnaksız yazıyor; orayı açmak ayrı ve daha büyük bir değişiklik (F0.4b). Dashboard hattı (keşif, kontrol, yayın) geçit ve SQL yolunu kullandığı için buna bağlı değil; bunu yukarıdaki 373.000 sonucu gösteriyor.

**Öğrenilen:** MariaDB sonu boşlukla biten tablo adını kabul etmiyor. Katı kuralı geçen adlarda uzunluk sınırı yok (eski davranış); 128 sınırı yalnız bildirilen adlar için.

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
