# Faz A2 sonu: bütünün kontrolü

Plan kuralı 12 (`CLAUDE.md`, "A phase ends with a check of the whole"). Kontrol edilen: `main`, `f2afba9` (PR #55'in birleşmesi, A2.4), 2026-12-24. Fazın başladığı commit: `99f8d1b`. Fark: `truejoin/` altında 59 dosya, 4.036 satır eklendi, 221 silindi. A2.5 ve A2.6 (PR #56, #57) belge ve testtir, ürün kodu değiştirmez; kontrol sırasında açıktılar.

Sonuç: **1 önemli bulgu (ekran), 4 küçük; yüksek ya da orta güvenlik bulgusu yok, 4 düşük (ikisi küçüklerle aynı).** Hiçbir rota, elle hesaplanandan farklı bir sayı vermedi. Önemli bulgu: akış, sayfası açıkken yeniden onaylanırsa ekran yeni tanımın sayılarını eskisinin adıyla gösteriyordu. Bulguların hepsi PR #59 ve #60'ta onarıldı; notlardan bırakılanlar 6. bölümde.

## 1. Entegrasyon

| Ne | Nerede | Sonuç |
|---|---|---|
| Bütün testler ve kapsam eşiği, 3.12 ve 3.13 | Actions, `f2afba9`, koşu `51625577601` | 8.237 geçti; kapsam %95,49 |
| `bench/tests` | aynı koşu | 277 geçti |
| `-m integration`: PostgreSQL, MySQL, Oracle (thin) | aynı koşu | 98 geçti, 37 atlandı |
| Lint, biçim, tip, kilit, chart, doküman; bağımlılık denetimi | aynı koşu | başarılı |
| İmajın duman testi ve demo | aynı koşu | duman testi 34 kontrol, demo 12/12 |
| Yerelde bütün takım | – | **koşulmadı**; CI koşusu sayıldı |
| `bench.redteam` | – | **koşulmadı**: faz asistana dokunmadı, ona araç vermedi |

Koşmayan: SQL Server ve Oracle'ın ODBC yolu (yalnız gece koşusunda; akışların SQL Server testi hiç yok), MariaDB, gerçek Superset.

## 2. Bütün, parça değil

Sunucu kaynaktan, dört PostgreSQL 16 veritabanıyla başlatıldı: tedarik ve müşteri dünyaları, 50 aşamalı akış, imajın duman testi verisi. Kurulum `phase-a2/whole/config.yaml` ve `setup.py`; anahtar ve parolalar uydurma örnektir.

- **Rotalar** (`whole/look.py`, `look.txt`): 43 bakışın 43'ü tuttu.
  - Sayılan sipariş akış rotasında (aşama ve yer), REST ağ geçidinde, `/olap/query`'de, araç rotasında ve veritabanında kendi SQL'imle aynı: 11. MCP'de de 11 (`commands_and_mcp.txt`).
  - Yerde bekleyen, aşamalarının toplamı; hedefin varanı, aşamasının girişi; bir anlık geçmiş, aynı pencerenin `/metrics`'i.
  - Sekiz çağıran, beş okuma ve konum saklama: her biri beklenen kodu aldı. Saklanan konum ne özeti ne bir sayıyı değiştirdi.
  - Çalışırken: `min_group` konsoldan değişti, veritabanı eklendi, akışları okundu, kaldırıldı.
  - İzde ve günlükte SQL, adım adı, konum, anahtar yok.
- **Komutlar** (`commands_and_mcp.txt`): `flow check` bir şeyi durdurmadı; `flow show`'un çıktısı yeniden denetlenince geçti; `config validate` geçerli dedi.
- **Konsol** (`whole/console.mjs`, `console.txt`, `flows-en.png`, `flows-tr.png`): beş çağıran, on iki adres, iki dil, başsız Chrome 159. İçerik politikası ihlali 0, betik hatası 0; yetkisi olmayan her ekran nedenini söylüyor.

Görülen kusurlar:

| # | Ne | Ne oldu |
|---|---|---|
| W1 | Türkçede bir kutunun gecikme satırı kutudan taşıyor (PR #52'den beri biliniyordu) | PR #60 |
| W2 | Akış okuyamayan çağıran `#flows`'ta kapı ekranını, `#flows/<ad>`'da akış ekranının içinde reddi görüyor | Bırakıldı: ikisi de nedeni söylüyor |
| W3 | Türkçe ekranda sunucunun ret cümlesi İngilizce kalıyor | Bırakıldı: konsolun genel davranışı |

## 3. İnceleme

Kodu yazmamış bir inceleyici (Opus 5.6) `truejoin/` altındaki farkı okudu; rapor, betikler ve çıktılar `phase-a2/review/`. İlk iki denetçi (Fable 5.2) kullanım sınırında yarım kaldı, sonuç yazmamıştı; iş Opus'la baştan verildi. **Kodu yazan da, denetleyen de aynı model ailesinden.**

| # | Önem | Bulgu | Ne kapattı |
|---|---|---|---|
| 1 | önemli | Akış, sayfası açıkken yeniden onaylanırsa yeni tanımın sayıları eski özet ve onaylayan adıyla çiziliyor; aşama farklıysa çizim hata veriyor | PR #60 |
| 2 | küçük | Böyle bir onaydan sonra konum saklanınca 200 dönüyor, ekran hata veriyor; sonraki "Düzenle" listeyi ve tarihleri kilitliyor | PR #60 |
| 3 | küçük | Aynı anda iki saklama iki kutuyu üst üste koyabiliyor | PR #59 |
| 4 | küçük | Tanımın konumunda sınır yok: `1e13` onaylanıyor, ekran çizemiyor | PR #59 |
| 5 | küçük | `constructor` adlı aşama ekranı bozuyor | PR #60 |
| N1–N3 | not | `flow check` hedefin değiştiğini, `.nan` konumu ve üst üste kutuları söylemiyor | PR #59 |
| şüphe | – | Hedefsiz akışta, boş olanlar dışında her yer gizliyken tutar kutusu "0" yazıyor (**doğru çıktı**) | PR #60 |
| N4–N6 | not | 6. bölümde | Bırakıldı |

İnceleyicinin sağlam bulduğu: elle 39 karşılaştırma; `/metrics` ile aynı çıkan 136 geçmiş anı; tek ifade ile ayrı ayrı ifadelerin aynı 10.055 satırı (yedi kural kümesi, iki görünüm, DuckDB'de dört lehçe ve PostgreSQL 16); deponun 216 çağrı sırası; 80 istekte 500 yok.

## 4. Güvenlik

Ayrı bir denetçi (Opus 5.6), aynı fark ve açtığı girişler. **Yüksek ya da orta bulgu yok.** Dosyaları `phase-a2/security/` altında (onarımlar birleştikten sonra girdi; depo herkese açık).

| # | Bulgu | Ne kapattı |
|---|---|---|
| D1 | Gövdenin ortasında giden çağıranın saklama isteği izde kayıt bırakmıyor, günlüğe hata dökümü yazıyor (`admin` gerekir) | PR #59 |
| D2 | 63 karakterden uzun veritabanı adıyla saklama reddi izde kayıt bırakmıyor | PR #59 |
| D3, D4 | İnceleme 4 ve 5 ile aynı | PR #59, #60 |
| not | Satır sonuyla biten ad kabul ediliyor; `#flows/..` akışların dışında bir adres soruyor | PR #59, #60 |

Tutan: on beş çağıran türünde yeni okumalar `/metrics` ile aynı yanıtı verdi; saklama hem `admin` hem okuma hakkı istiyor. 7.808 derlemede SQL'e sızan değer yok; 424 yeni ifadede maskenin bakacağı kolon eksiksiz; hiçbir ad yola dönüşmüyor; gerçek Chrome'da düşmanca başlıklar ve 21 adres hiçbir şey çalıştırmadı. Bağımlılık değişmedi, `pip-audit` temiz (burada ve CI'da), simgeler `@carbon/icons` 11.94.0 ile bayt bayt aynı (Apache-2.0).

## 5. Onarımlar

| PR | Ne | Önce düşen test | Kendi sınamam |
|---|---|---|---|
| #59 | Konumlar yazıldıkları yerde yargılanır; reddedilen saklama hep kayda geçer | 45 | `whole/fix_positions.py`: 9 bakıştan 8'i yanlış, sonra 0 |
| #60 | Açıkken yeniden onaylanan akış yeniden açılır, hiç karıştırılmaz | 12 | `whole/fix_screen.mjs`: 7 bakıştan 6'sı yanlış, sonra 0 |

Kendi sınamam #60'ta bir hata daha buldu: odak tarih kutusundayken yeniden açılış betik hatası veriyordu. Test o kutuyu kullanacak biçimde değişti, düştü; onarım aynı dalda.

Onarımdan sonra on üç ekran eşiği sessiz makinede yeniden ölçüldü, hepsi tuttu (`evidence/screen/measure-anew-quiet.txt`): ilk sayılar 1,46 sn, p95 kare 16,8 ms (sahibin makinesi değil), saklama 0,31 sn, pencere değişimi 0,94 sn, 6.516 sayıda fark 0.

#56–#60 bir arada, atılacak bir birleştirmede denendi: tek çakışma `CHANGELOG.md` (#59 ile #60; iki madde de kalır); tarayıcı testleri 14, seçilmiş testler 96 geçti.

`main`, onarımlardan sonra (`61ad7b6`, 2026-12-25; onarımların yanında PR #62 de içinde): Actions koşusu `51701263871`, altı işin altısı başarılı: 8.300 test geçti (3.12 ve 3.13), kapsam %95,50; `bench/tests` 277; entegrasyon 112 geçti, 37 atlandı; duman testi 34 kontrol; demo 12/12. `7efd776`'nın koşusu, #62 birleşince yarıda kaldı (iki test işi iptal). #60 birleştirilirken iki CHANGELOG maddesi düştü; bu raporu kapatan PR'da geri kondu. Kod, benim ayrıca yaptığım birleştirmeyle birebir aynı; orada tarayıcı testleri 13, seçilmiş testler 95 geçti.

Kendi betiklerimin hataları (ürünün değil): `look.py` konumu yanlış biçimde gönderdi, sıfırı gizli sandı ve yeri olmayan aşamayı saymadı; `fix_screen.mjs` zaten en alttaki kutuyu aşağı itti ve iki görünümün de önceden okunduğunu unuttu. Düzeltilip yeniden koştular.

## 6. Bırakılanlar

**Sahibinin kararını bekleyenler** (ilk üçünü ve aşağıdaki "nedeniyle bırakılanlar"ı 2026-12-25'te öneriler gibi onayladı; Faz A1T'den kalanlar açık):

| Ne | Öneri |
|---|---|
| Kontrol noktası 2, sahibin makinesinde 2026-12-25'te okundu: kare süresi 16,9 ms, **tuttu**; ilk sayılar 2,19 sn (eşik 2), **tutmadı**: yalnız sunucu yeni başladıktan sonraki ilk açılış, sonrakiler 0,26–0,35 sn (`checkpoint-2.md`) | Nedeni ayırmak için iki koşu daha; sonra SQL'i sunucu açılırken yazmak denensin |
| Her istek saklanan bütün akış dosyalarını yeniden okuyor: bir akışta 17 ms, onda 184 ms, ellide 1,2 sn. 100 bakış birden 12,5 sn sürdü, `/health` 4,7 sn bekledi (paylaşılan iki çekirdek) | Dosya değişmedikçe okunanı tutmak; A3'ten önce denensin |
| Gün ve ay veritabanı saatinindir: saati UTC tutan bir veritabanında gün İstanbul'da 03.00'te başlar | Saat dilimi ayarı; ayrı iş |
| Faz A1T'den açık kalanlar: kaybolan depo dosyası; `kept` iken `order_holds`; maskeleme altında dashboards | `phase-a1t.md`, 6. bölüm |

**Nedeniyle bırakılanlar** (sahibinin kabulüyle):

| Ne | Neden |
|---|---|
| Yetkisi eksik çağıranın reddi (401/403) izde yok | Ürünün bütününde böyle; ayrı iş |
| 53 anlık geçmiş 50.000 kayıtta 7,3 sn | Ekran sekiz an ister |
| Geçmiş yanıtı `every`'yi verir, `unit`'i vermez | Kılavuz söylüyor |
| Saklanan konum, bir onayla aynı anda gelirse kaybolabilir; iki sunucu süreci birbirine karşı yargılanmaz | Kilit bir sürecin; konum görünüştür |
| İkinci yöneticinin saklaması, kendi ekranında başka yerde duran bir kutu için reddedilebilir (N4) | Ret nedenini söylüyor |
| Çok uzun aşama başlıkları tabloyu kartından taşırıyor (N5); ad uzunluğunun sınırı yok | Tanımı yazan kısaltır |
| İki kez verilen parametrenin ya da gövde anahtarının sonuncusu alınır (N6) | Çatının davranışı |
| Akış klasörüne konan bir FIFO okumaları bekletir | Klasöre yazma hakkı ister; fazdan eski |
| `domain/dashboards/`'ta satır sonunu kabul eden aynı desen; `/ui/access` ve `/ui/sign-in` `nosniff`'siz | Fazın dışında; ayrı küçük iş |
| Dokunulmayan sayfa eski tanımı göstermeye devam eder | Eski özetiyle ve bütün olarak |
| Sunucu yeni başladığında ilk açılış burada yaklaşık 1,95 sn (eşik 2 sn) | Yazıldığında eşiğin içindeydi; sahibin makinesinde değil, yukarıya taşındı |

Gösterilemeyen şüpheler: görünmez harf taşıyan `tj_…` adlı bir tablo SQL Server'da adımla karışabilir; tek ifadeyi süre sınırına iten bir okuyucu o görünümü on dakika herkes için yavaş yola düşürür; sunucu saatinin ileri alınması hemen gelen bir hatayı "beklenmiş" sayabilir.

## 7. Kontrol edilmeyenler

- Akışlar MySQL, Oracle ve SQL Server'da bu kontrolde elle denenmedi; MySQL ve Oracle yalnız CI'ın testleriyle.
- Üretim kipi kimlik doğrulama açıkken yalnız CI'ın duman testiyle; akış rotalarında kimlik sağlayıcı, dizin ve yerel kullanıcıyla giriş; izleme (`otel`) açıkken.
- Büyük bir kaynağa binen yük; ağ üzerinden; birden çok anahtarla.
- Var olan testlerin neyi tuttuğu inceleyicice çoğunlukla okunmadı.
- Firefox, Safari, gerçek ekran okuyucu, dokunmatik ekran, sahibin makinesi.
- Gerçek bir firmanın verisi.
