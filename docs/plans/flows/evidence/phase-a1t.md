# Faz A1T sonu: bütünün kontrolü

Plan kuralı 12 (`CLAUDE.md`, "A phase ends with a check of the whole"). Kontrol edilen: `main`, `e5bdc6e` (PR #34'ün birleşmesi, A1T.2), 2026-12-23. Fazın başladığı commit: `f1ce29e`. Fark: 31 kod dosyası.

Sonuç: **iki güvenlik açığı (maskelemenin sessizce kapanması: G1, G2), bir orta güvenlik bulgusu, üç önemli bulgu (inceleme 1 ve 3, ve inceleyicinin doğrulanan şüphesi), sekiz küçük bulgu, on not ve bütüne bakışta üç tutarsızlık.** G2 ve doğrulanan şüphe bu fazdan eskiydi ve onarımlar sırasında çıktı. Kapananlar altı PR'la kapandı (#35–#40); bırakılanlar 6. bölümde, nedenleriyle. Sahibinin kararını bekleyen üç şey 6. bölümün başında.

## 1. Entegrasyon

| Ne | Komut | Sonuç |
|---|---|---|
| CI, `e5bdc6e` | Actions koşusu `51302304192` (testler 3.12 ve 3.13 + kapsam eşiği, `bench/tests`, PostgreSQL + MySQL entegrasyonu, lint/format/tip/kilit/chart/doküman, imajın duman testi, demo kontrolü, bağımlılık denetimi) | 6 işin 6'sı başarılı: 6664 test geçti (iki sürümde), kapsam %95,19; `bench/tests` 277; entegrasyon 76 geçti, 37 atlandı; duman testi 34 kontrol; demo 12/12 |
| Doküman yayını | Actions koşusu `51302304087` | başarılı |
| Bütün testler ve entegrasyon, yerelde | – | **koşulmadı** bu commit'te: CI koşusu sayıldı. Onarım dallarının her birinde bütün takım yerelde koştu (5. bölüm) |
| `bench.redteam` | – | **koşulmadı**: faz asistana dokunmadı, ona araç vermedi |
| `make smoke`, `make demo-check` | yalnız CI'da | Docker Hub'a erişim yok |

Koşmayan: SQL Server, Oracle'ın ODBC yolu, MariaDB (sunucu yok); gece koşusunun işleri.

## 2. Bütün, parça değil

Sunucu kaynaktan, iki PostgreSQL 16 veritabanıyla (`smoke`, `tedarik`) başlatıldı; kurulum `evidence/phase-a1t/whole/config.yaml` (anahtarlar ve parola uydurma örneklerdir). Bakılanlar ve tutanlar:

- **Aynı sayı iki yoldan.** 2026-06-30 21:00'de teslim edilmiş sipariş: akış rotası varsayılanla 4, `entry: last` ile 2; veritabanında kendi yazdığım SQL 4 ve 2. Geç payı varsayılanla 3/7, `grace_days: 3` ile 0.
- **Kuralın kaynağı.** `GET /flows/{name}` ve `flow show`, altı kuralın her birini değeri ve kaynağıyla veriyor (`preset acme`, `preset production`, `definition`, `default`).
- **Onaydan sonra değişen ön ayar.** Sunulan akış eski değeriyle ve aynı özetle kaldı; `flow check` farkı söyledi.
- **Eşikler.** Yetkisiz 403; adı yazılmadan 422; `warn > stop` 422; geçerli çift 200. Kuşak değişiminden sonra akışlar sunulmaya devam etti; komut satırı değişen eşiği yeniden başlatma olmadan gördü.
- **Çağıranlar.** Maskelenen ve satır kuralı olan anahtarlar liste, görünüm ve sayılarda 403; gövdede `counted_by` ya da ön ayar adı yok; yanlış anahtar 401.
- **Denetim izi.** Onaylar `cli:root`, ayar değişiklikleri `admin`; hiçbir olayda SQL, sunucu yolu ya da anahtar yok.
- **Konsol.** Akışlar ayarları Türkçe ve İngilizce (`console-settings-flows-tr.png`, `-en.png`: `truejoin serve`, `e5bdc6e`, 2026-12-23, başsız Chrome).

Tutarsızlıklar:

| # | Ne | Ne oldu |
|---|---|---|
| W1 | Akış ve katalog komutları, ayar dosyasının adlandırdığı parola dosyası yoksa Python dökümü basıyordu; `config validate` aynı durumu tek satırla söylüyor | Kapandı, PR #36: bütün komutlar tek satır, 1 ile çıkış |
| W2 | Maskeleme kuralı hiçbir kataloğun kullanmadığı bir ada yazılırsa (`tc_kimlik: last4`; doğrusu anlam tipi `tc_no`) hiçbir şey maskelenmez ve hiçbir şey söylenmez | **Bırakıldı** (6). Bunu kendi örnek kurulumumda yaptım: bu bölümdeki koşularda `smoke` veritabanının kolonu maskelenmiyordu. Çağıranların reddi bundan etkilenmedi (maskeleme açık, etiket yok: hepsi reddedilir). Yeniden üretimlerde kural düzeltildi |
| W3 | Reddedilen bir ayar değişikliği denetim izine yazılmıyor | **Bırakıldı** (6); bu fazdan eski, ağ geçidinin genel davranışı |

## 3. İnceleme

Kodu yazmamış bir inceleyici (Opus 5.6) fazın bütün farkını okudu. Bulguların tamamı, betikleri ve çıktıları: `evidence/phase-a1t/review/` (`code-review.md`).

| # | Önem | Bulgu | Ne kapattı |
|---|---|---|---|
| 1 | önemli | `shared: equal`, kaydın bir sonrakini kendisinin adlandırdığı bağda bölmüyor, uyarı da susuyor: 950'nin 2750'si gösteriliyor | PR #35 |
| 2 | önemli, güvenlik | Dosyaya tek bir eşik yazılınca sunucu konsolun bütün ayarlarını bırakıp açılıyor: maskeleme kapanıyor | PR #36 (4. bölüm, G1) |
| 3 | önemli | Çok uzun sayı içeren tek ön ayar dosyası bütün ön ayarları düşürüyor | PR #40 |
| 4 | küçük | `equal` iken bileşik anahtarının yarısı boş satırlar tek pay değil, ayrı ayrı pay | PR #35 |
| 5 | küçük | `flow show` çıktısı, ön ayarı silinince yeniden onaylanamıyor | PR #40 |
| 6 | küçük | Ön ayar dosyasında boyut sınırı yok | PR #40 |
| 7 | küçük | Paketin klasörü okunamazsa firma dosyası paket adını alabiliyor | PR #40 |
| şüphe | önemli çıktı | Ara tablo kaydı, iki kaydın paylaştığı bir kolonla adlandırıyorsa her biri satırın tamamını alıyor, hiçbir kontrol söylemiyor (bu fazdan eski) | PR #39: `lines_name_one` kontrolü |
| N1 | not | İki kez yazılmış anahtar sessizce sonuncusu | PR #40 |
| N2 | not | YAML 1.1 sayıları: `grace_days: 010` 8, `1:30` 90 | Bırakıldı (6); artık `certify` de anladığı değeri yazıyor (PR #37) |
| N3 | not | Boş `rules:` tanımda reddediliyor, ön ayarda kabul ediliyor | Bırakıldı (6) |
| N4 | not | Pay olarak `true` 1,0 sayılıyor; yanlış yazılmış bir ayar anahtarı `config validate`'ten sessizce geçiyor | İlki PR #37; ikincisi bırakıldı (6) |
| N5 | not | Bugünkü durumdan okunan akışta hiçbir sayıyı değiştirmeyen bir kural özeti değiştiriyor | Bırakıldı (6) |

İnceleyicinin sağlam bulduğu: elle yazılmış sayılarla 194 karşılaştırma (dört metin ve gerçek PostgreSQL; farklı çıkan 10'u bulgu 1 ve 4); varsayılan yolun 224 girdisi `f1ce29e` ile bayt bayt aynı; 224 kural bileşimi 224 ayrı özet; elle değiştirilmiş saklanan dosyalar; okumanın hiçbir ön ayara dokunmaması; ön ayar klasörünün uç durumları; eşiklerin sınırları.

Üç önemli bulguyu kendi girdilerimle yeniden ürettim (`whole/equal_on_match.py` ve `-before.txt`; `whole/settings_fallback.sh` ve `-before.txt`; `whole/preset_files.py` ve `-before.txt`).

## 4. Güvenlik

Aynı fark ve açtığı bütün girişler; ayrı bir denetçi (Opus 5.6). Bulguların tamamı: `evidence/phase-a1t/security/findings.md`; betikler aynı klasörde.

**G1: konsoldan açılan maskeleme, yeniden başlatmada kapanıyordu.** Konsolun ayarları dosyayla bağdaşmayınca sunucu tek bir günlük satırıyla yalnız dosyanın ayarlarıyla açılıyordu; çalışırken yeniden kurulum da aynısını canlıda yapıyordu. Üç giriş: bu fazın pay çifti (dosyaya yalnız `stop_share: 0.5`; `config validate` "valid" diyordu) ve iki eski giriş (`masking.hash_secret`'in dosyadan çıkması; `olap.terms`'in kapatılması).

- HTTP üzerinden kendim gördüm: analist anahtarı `***0146` yerine numaranın tamamını okudu.
- Deneme, eşikler önce yazılarak: `spike/settings-fallback/THRESHOLDS.md`, `trial.py`, `evidence/settings-fallback-trial.txt`. Üç aday, altı durum: bugünkü davranış olmazsa olmaz eşiği üç durumda tutmadı; "açılmamak" hepsini tuttu.
- **Kapandı, PR #36:** sunucu açılmaz, bağdaşmayan konsol ayarını adıyla söyler; geri dönüş ayarı dosyaya yazmaktır. Aynı dizi onarımdan sonra: `config validate` 1 ile çıkıyor, sunucu tek satırla duruyor, dosya düzeltilince kolon yine maskeli ve konsolun öteki ayarı yerinde (`whole/settings_fallback-after.txt`).

**G2: komutlar konsolun ayarlarını okumuyordu (bu fazdan eski; G1'in onarımı sırasında bulundu).** `truejoin serve --transport stdio` ve `truejoin pilot` maskelemeyi (ve `olap.terms`, `mcp.tools`, üretim kurallarını) dosyadan alıyordu: maskeleme yalnız konsoldan açıksa orada geçerli değildi.

- Kendim gördüm: `pilot compare` `analyst` için `e5bdc6e`'de "nothing masked", onarımda "columns masked". Gerçek bir stdio oturumu geliştiricinin testinde: `a@example.com` yerine `a***@example.com`.
- **Kapandı, PR #38:** komutlar birleşik ayarlarla çalışır; `cli/main.py`'de on okuma düzeltildi, tarama `evidence/commands-settings-build.txt`'te.

**ORTA-1: onaylayan, hangi kurallarla onayladığını görmüyordu.** `flow certify` kuralları yazmıyordu; ön ayar kontrol ile onay arasında değişirse yalnız özet değişiyordu. `backdated: kept` iken `order_holds` hiçbir payda durdurmuyordu: ön ayar klasörüne yazabilen biri, yanlış sıralı bir tanımın `--accept` olmadan onaylanmasını sağlayabiliyordu.

- Kendi ön ayarımla yeniden ürettim (`whole/certify_rules.sh`, `-before.txt`).
- Deneme: `spike/certify-rules/`, `evidence/certify-rules-trial.txt`.
- **Kapandı, PR #37:** onay kuralları kaynaklarıyla ve onaylıdan farkını, bir şey saklanmadan önce yazar; `kept` iken de kontrol paya göre derecelenir; ön ayar, kurallar, paylar ve kabuller akışın yanında ve denetim olayında durur. **Bu, A1T.1'de yapılanı sıkılaştırır** (`whole/certify_rules-after.txt`).

Düşük bulgular:

| # | Bulgu | Ne oldu |
|---|---|---|
| D1 | Uzun sayılı tek dosya hepsini düşürüyor (inceleme 3) | PR #40 |
| D2 | 549 baytlık birleştirme anahtarlı dosya listelemeyi 11,8 sn tutuyor; boyut sınırı yok | PR #40: 64 kB, takma ad ve birleştirme anahtarı yok |
| D3 | "Bağ dışarı çıkıyor" denetimi yarışılabiliyor; ret cümlesi bir yolun var olup olmadığını söylüyor | PR #40: dosya bir kez, bağ izlenmeden açılır; tek cümle |
| D4 | Onay, hangi paylarla geçtiğini söylemiyor; `true` pay sayılıyor | PR #37 |
| D5 | Derlenmiş cümleler ve saklanan dosya özetin 12 karakterine bakıyor (bu fazdan eski) | PR #40: önbellek tanımın tamamıyla; dosya başka bir tanımın yerine yazılmaz. Dosya adı aynı kaldı (6) |

Tutan (ayrıntı `findings.md`): kapalı kümelerin dışında hiçbir değer SQL'e ulaşmadı (33 biçim, dört lehçe); izinli liste 14.080 derlemede; `touched` 6004 cümlede eksiksiz; klasör dışına hiçbir ad çıkmadı; kim neyi çağırabilir; maskelenen iki çağıranla 120 okumada fark alınamadı; izde SQL, yol, ön ayar adı ya da maskeli kolon adı yok; `pyproject.toml` ve `uv.lock` değişmedi, `pip-audit` temiz; eklenen bağımlılık yok.

## 5. Bulgulardan sonra `main`

| PR | Ne | Dayanak | Yerelde bütün takım | CI |
|---|---|---|---|---|
| #35 | `equal` bağda böler; yarım anahtarlar tek pay | `spike/equal-match/`, `evidence/equal-match-trial.txt`, `-build.txt` | 6701 geçti | 6/6 |
| #36 | Konsolun ayarları bağdaşmazsa sunucu açılmaz (G1, W1) | `spike/settings-fallback/`, `evidence/settings-fallback-*.txt` | 6842 geçti, kapsam %95,28 | 6/6 (koşu birleştirmeden sonra bitti) |
| #37 | Onay kurallarını söyler; `kept` durdurmayı kaldırmaz (ORTA-1, D4) | `spike/certify-rules/`, `evidence/certify-rules-*.txt` | 6705 geçti | 6/6 (koşu birleştirmeden sonra bitti) |
| #38 | Komutlar birleşik ayarlarla çalışır (G2) | `spike/commands-settings/`, `evidence/commands-settings-*.txt` | 6889 geçti, kapsam %95,34 | 6/6 |
| #39 | `lines_name_one`: bir satır tek kayıt adlandırır | `spike/line-names-several/`, `evidence/line-names-several-*.txt` | 6837 geçti | 6/6 (koşu birleştirmeden sonra bitti) |
| #40 | Ön ayar dosyaları, saklanan dosyalar, önbellek (3, 5, 6, 7, N1, D1, D2, D3, D5) | `spike/preset-files/`, `evidence/preset-files-*.txt` | 7003 geçti | 6/6 (koşu birleştirmeden sonra bitti) |

Her onarımda eşikler ölçümden önce yazıldı ve işlendi; her birinin testi önce başarısız oldu (sırasıyla 28, 148, 2, 16, 42 ve 39 test). Her PR'ı açmadan önce kendi girdimle yeniden koştum (`whole/*-after.txt`).

Onarımlar sırasında kendi yaptığım ve düzelttiğim hatalar:

- **Yanlış yazılmış bir eşik (#39).** Satırların belgenin kendi ucunu paylaşılan bir kolonla adlandırmasının da durdurulmasını ölçmeden istedim. Yapımdan sonra ölçtüm: orada hiçbir şey şişmiyor (100 ve 200'lük iki ödeme: 300'ün 300'ü, dört lehçede; `whole/from_end.py`). Kontrol artık yalnız payın verildiği ucu soruyor ve yalnız sayılan kayıtları sayıyor; `THRESHOLDS.md` bunu söylüyor.
- **Windows (#40).** İlk yapım yalnız Linux ve macOS'ta olan çağrıları kullanıyordu; proje işletim sisteminden bağımsız olduğunu söylüyor. Yalın bir açıcıya düşüş eklendi.
- **Denemelerin kendi hataları** her seferinde ilk koşunun çıktısıyla birlikte kanıt olarak duruyor (`evidence/*-first-run.txt`).

`main`, altı onarımdan sonra (`bba3493`): Actions koşusu `51347061801`: 7 işin 7'si başarılı (doküman yayını `51347062004` dahil). 7197 test geçti (3.12 ve 3.13), kapsam %95,39; `bench/tests` 277; entegrasyon 78 geçti, 37 atlandı; duman testi 34 kontrol; demo 12/12.

## 6. Bırakılanlar

**Sahibinin kararını bekleyenler:**

| Ne | Durum | Seçenekler |
|---|---|---|
| Depo dosyası kaybolursa (bağlanmamış disk, silinmiş dosya) sunucu bunu boş depo sayıp dosyanın ayarlarıyla açılıyor; maskeleme yalnız konsoldaysa kapalı açılır. İlk açılışta da depo olmadığı için sunucu ikisini ayırt edemiyor | Geliştirici koşarak gördü. Kılavuza uyarı yazıldı (PR #38): depoya ne olursa olsun geçerli olması gereken ayar dosyaya yazılmalı | (a) dosyada bir ayar: "depo olmalı" denmişse yokluğu açılmamak olsun; (b) açılışta ve `/health`'te "konsoldan tutulan ayar yok" denmesi. İkisi de denenmedi |
| `kept` iken `order_holds`'un durdurması, A1T.1'de yapılanı sıkılaştırdı (PR #37) | `main`'de | İstenmezse o kısım geri alınır; onayın kuralları yazması kalır |
| Dashboards, maskelenen çağıranı hâlâ çağıran bazında reddediyor | Faz A1'den devir | Ayrı karar |

**Nedeniyle bırakılanlar:**

| Ne | Neden bırakıldı |
|---|---|
| Deponun tuttuğu, bu sürümün bilmediği bir ayar yolu sessizce atlanıyor | Yukarıdaki kararla birlikte ele alınmalı; kılavuzdaki uyarı bunu da söylüyor |
| Yarım kalmış (bozuk) depo dosyası sunucuyu durduruyor ama ham bir çözümleme hatasıyla | Durduruyor; yalnız cümlesi kaba |
| Açık bir stdio oturumu başladığı ayarlarla kalır | Belgede ve CHANGELOG'da yazılı; HTTP değişikliği alır |
| `config show` konsoldan eklenen veritabanlarını saymaz | Yardımı ve belgesi söylüyor |
| W2: hiçbir kataloğun kullanmadığı bir ada yazılan maskeleme kuralı sessizce hiçbir şey maskelemez | Bu fazdan eski; `config validate`'in katalogları okuması gerekir, ayrı iş |
| W3: reddedilen ayar değişikliği izde yok | Bu fazdan eski, ağ geçidinin genel davranışı |
| N2: YAML 1.1 sayıları (`010` 8, `1:30` 90) | Kontrol ve onay anladığı değeri yazıyor; yükleyiciyi değiştirmek tanımların bütününü etkiler |
| N3: boş `rules:` tanımda ret, ön ayarda kabul | Zararsız; ikisi de hiçbir kural getirmiyor |
| N4: yanlış yazılmış ayar anahtarı `config validate`'ten sessizce geçer | Bu fazdan eski; bütün ayar modellerini ilgilendirir |
| N5: sayıyı değiştirmeyen kural özeti değiştirir | Özet kuralları kapsar; istisna yazmak özetin anlamını bulandırır |
| Saklanan dosyada `rules_from` ve ön ayar adı elle değiştirilebilir, `counted_by` olarak sunulur | Sayılar oynamaz; belgede yazılı |
| Günlük, saklanan dosyanın bozuk kural değerini ve tam yolunu alıntılıyor | Yalnız günlük; yanıt ve iz değil |
| `counted_by`, okuma yetkisi olana firmanın ön ayar adlarını verir | Tanım zaten adlandırdığını veriyordu; yol ve başlık verilmiyor |
| Saklanan dosyanın adı hâlâ özetin 12 karakteri | Depo başka bir tanımın yerine yazmayı reddediyor; ad değişikliği saklanan dosyaların göçünü ister |
| Akış tanımlarında boyut sınırı yok; takma ad ve birleştirme anahtarı serbest | Tanımı onaylayan seçer; ön ayar klasörü öyle değil |
| Paket klasörü dosyalarının yalnız bir kısmını yitirmişse fark edilmez | Bozuk kurulum ister; boş klasör artık fark ediliyor |
| `certify`'ye, kontrolün verdiği özeti koşul olarak verme seçeneği yapılmadı | Ön ayarlar bir kez okunuyor: yazılan onaylanan |
| `service.py`'de saklanan akışın adını olduğu gibi yazan dört ileti | Ad onayda adres kuralına tutuldu; yalnız elle değiştirilmiş dosya başka bir şey taşır |
| `warp_logging.py:16`, kullanımdan kalkmış `datetime.utcnow()` | Bu fazın konusu değil |

## 7. Kontrol edilmeyenler

- Gerçek SQL Server, Oracle, MySQL ve MariaDB üzerinde yeni cümleler (`equal` bölmesi, `lines_name_one`): yalnız metinleri DuckDB'ye okutuldu; PostgreSQL 16'da koşuldu. Yeni entegrasyon testleri PostgreSQL içindir.
- Windows ve macOS: yalın açıcı, çağrıları kaldırılmış bir Linux sürecinde koşuldu; Windows'ta mutlak bağlar ve kavşaklar denenmedi.
- İmaj burada kurulamadı: `make smoke` ve `make demo-check` yalnız CI'da.
- Gerçek bir stdio istemcisi (Claude Desktop gibi); birkaç işçili sunucu; gerçek bir ConfigMap.
- Gerçek bir 12 karakterlik özet çakışması yeniden üretilmedi (denetçi üretti; onarımın testi özeti kısaltarak kuruyor); dosya ile bağın değiştirilmesi yarışını kendim koşmadım (denetçi ve geliştirici koştu).
- Onarımlardan sonra sunucu bütün olarak yeniden kullanılmadı: G1'in dizisi HTTP üzerinden, G2 ve ORTA-1 komutlarla yeniden koşuldu; konsol tarayıcıda yeniden açılmadı.
- Konsolda akış ekranı yok (A2); bakılan, ayarlar sayfasının iki dilde doğru göründüğüydü.
- Aynı anda onaylayan iki süreç; eşikler koşan bir kontrol sırasında değişirse (yalnız kod okundu).
- `bench.redteam` ve gece koşusunun işleri.
