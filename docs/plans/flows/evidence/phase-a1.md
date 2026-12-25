# Faz A1 sonu: bütünün kontrolü

Plan kuralı 12 (`CLAUDE.md`, "A phase ends with a check of the whole"). Kontrol edilen: `main`, `654c75d` (PR #25'in birleşmesi, A1.5), 2026-12-22. Fazın başladığı commit: `69ba159`.

Sonuç: **bir yüksek güvenlik bulgusu, iki önemli, altı küçük bulgu, üç not ve bütüne bakışta üç tutarsızlık.** Bulguların hepsi kapandı ve `main`'de (PR #27, #28, #29; `690429f`). Kalan tutarsızlık (S1) sahibin kararıyla ve denemeyle kapandı (2026-12-23, `fix/flows-under-masking`). Kontrol edilmeyenler en sonda.

## 1. Entegrasyon

| Ne | Komut | Sonuç |
|---|---|---|
| CI, `654c75d` | Actions koşusu `51134646441` (testler 3.12 ve 3.13 + kapsam eşiği, PostgreSQL + MySQL entegrasyonu, lint/format/tip/kilit/chart/doküman, gerçek imajda smoke, bağımlılık denetimi) | 6/6 başarılı |
| Doküman yayını | Actions koşusu `51134646540` | başarılı |
| Bütün testler, yerelde | `uv run --frozen pytest` | 5426 geçti, 11 atlandı |
| `bench/tests` | `uv run --frozen pytest bench/tests` | 277 geçti |
| Entegrasyon, yerelde | `uv run --frozen pytest tests -m integration`, yalnız PostgreSQL 16 (`WARP_POSTGRES_*`) | 35 geçti, 70 atlandı |
| `make smoke`, `make demo-check` | yalnız CI'da (yukarıdaki koşu) | başarılı, 29 kontrol |

**Koşmadı:** SQL Server ve Oracle'ın ODBC yolu (yalnız gece koşusunda), MariaDB, Docker gerektiren yerel entegrasyon (MySQL'i CI koştu). `bench.redteam` koşmadı: faz asistana dokunmadı ve ona araç vermedi.

## 2. Bütün, parça değil

Sunucu kaynaktan, iki PostgreSQL veritabanıyla (`smoke`, `tedarik`) başlatıldı (`evidence/phase-a1/whole/config.yaml`, uydurma örnek anahtarlar) ve bir kişinin kullanacağı gibi kullanıldı: komutlar, REST, `/olap`, MCP, konsol (başsız Chrome, `whole/shots.py`).

Tutan:

- Üç akış komutla onaylandı ve sunuldu. Aynı sayı üç yoldan aynı çıktı (akış rotası, REST, `/olap` SQL): 11 sipariş ve 9300; iş emirleri 10 = 3/1/6; ödemeler 3/1.
- Çalışırken eklenen veritabanı akışları listeler ve okur; kaldırılınca 404.
- `flows` adı veritabanı adı olarak reddedilir. `flows.min_group` yönetici ve adıyla onay ister, 0 reddedilir; `flows.storage_path` yalnız dosyadan.
- Ayar değişince (yeni nesil) akışlar sunulmaya devam eder.
- OpenAPI üç akış rotasını listeler; MCP'de akış aracı yok (tasarım gereği).
- Konsol açılır; ayarlarda "Akışlar" bölümü Türkçe; Docs ekranı Flows'u listeler. Ekran görüntüleri: `whole/console-*.png` (koşudan alındı, `654c75d`, 2026-12-22).

Uymayan:

| # | Ne | Ne oldu |
|---|---|---|
| S1 | Maskeleme açıkken, akış hiçbir maskeli kolonu okumasa bile, maskeden muaf olmayan yönetici anahtarı dahil herkes bütün veritabanlarında akışlardan reddediliyor (ret çağıran bazında; dashboards da aynı kontrolü kullanıyor) | **Kapandı** (2026-12-23). Sahibin sözü: "akışı oluştururken maskelemeyi hariç tut." Dört kural denendi (`spike/masking/`, `evidence/masking-trial.txt`): maskeyi hiç saymamak, tutarı maskeli 60 siparişin 57'sini kuruşu kuruşuna geri verdi ve **yapılmadı**; okurken akış ve çağıran başına bakan kural altı eşiği de tuttu ve yapıldı. Maskeli kolon okumayan akış herkese açık; okuyan, yalnız o kolonu göremeyene kapalı |
| S2 | Reddedilen akış okuması denetim izi bırakmıyordu; reddedilen `/olap` okuması bırakıyor | Kapandı, PR #27: 403'lü `read` olayı |
| S3 | Tabloları hiç olmayan veritabanında akış için "şema değişti, yeniden onayla" deniyordu | Kapandı, PR #27: "bu akışın veritabanı değil" |

## 3. İnceleme

Fazın bütün farkını (`69ba159..654c75d`) yazmamış bir inceleyici okudu. Bulguların tamamı, dosya ve satırıyla: `evidence/phase-a1/review/code-review.md`; her bulgunun betiği aynı klasörde (`s1` … `s15`, `h.py`).

| # | Önem | Bulgu | Ne kapattı |
|---|---|---|---|
| 1 | önemli | Aynı güne düşen iki aşamadan önceki kayboluyor; `order_holds` haksız yere durduruyor | PR #29 |
| 2 | önemli | Bağlantı ya da katalog okumasında takılan kaynak iki okuma yerini süresiz tutuyor | PR #27 |
| 3 | küçük | Her okuma sunucunun döngüsünde ~0,2 sn derliyor | PR #27 (330 ms → 29 ms) |
| 4 | küçük | Depo klasöründeki yabancı kopya, onay geçerli olduktan sonra komutu düşürüyor, olay yazılmıyor | PR #27 |
| 5 | küçük | Saat farksız bir `saved_at` bütün akış rotalarını 500'e düşürüyor | PR #27 (profil deposunda da) |
| 6 | küçük | Dosya `0600`: başka kullanıcının onayladığı akış sunulmuyor | PR #27 |
| 7 | küçük | Aynı aşamayı yeniden söyleyen günlük satırı yeni giriş sayılıyor | PR #29 |
| 8 | küçük | Akışlar ana hesapla okuyor, salt okunur hesap varken | PR #27 |
| not | | Oturum adı yokken `certify` hata dökümü; `.nan` konum `null` sunuluyor; `CLAUDE.md` yerleşim sayıları | PR #27 |

İnceleyicinin sağlam bulduğu: dört sayma kuralı 600 rastgele dünyada, paylaşılan belgenin bölünmesi 400 dünyada, 150 tanım biçimi, yerleşim 20.000 durumda, dokümanların kodla uyumu.

Bulgu 1 ve 2'yi kendim yeniden koşup gördüm (`s1_same_day.py`, `s13_hang.py`). PR #27'den sonra aynı betikler: takılan iki okuma biter, üçüncü okur yanıt alır; `[200, 404, 404, 200]` (dördü de 500'dü); dosya `0644`.

## 4. Güvenlik

Aynı fark ve açtığı bütün girişler. Bulguların tamamı: `evidence/phase-a1/security/findings.md`; betikler ve örnek tanımlar aynı klasörde.

**YÜKSEK-1: izinli liste atlatılıyor, onaylanan ifadeyle keyfi SQL.** `EXTRACT` biriminde, `CAST`/`TRY_CAST`/`CONVERT` tipinde, karakter kümesi ve sıralamada tırnak içine yazılan metin SQL'e tırnaksız çıkıyordu. Gerçek PostgreSQL'de `flow check`, `flow certify` ve HTTP rotası üzerinden denendi: tanımın adını vermediği bir tablo okundu, sayı 11'den 12'ye değişti, o tablonun okunduğu denetim izine yazılmadı. Aynı denetleyici dashboards profillerini de koruyor; açık orada akışlardan eski. Kullanabilecek olan: tanım yazıp onaylatabilen kişi.

- Kendim yeniden ürettim: dört lehçede kabul edildi, sayı değişti.
- Onarımın denemesi, eşikler önce yazılarak: `spike/allowlist/THRESHOLDS.md`, `spike/allowlist/trial.py`, `evidence/allowlist-trial.txt`. Yalnız geri okumak eşikleri **tutmadı**; tırnaklı ad yalnız kolon, yerleşik tip ve çıplak birim kurallarıyla tuttu (160 saldırı girdisinin 23'ü ham çıkıyordu, 0'a indi; kabul edilen 338 ifadenin hiçbiri reddedilmedi).
- **Kapandı, PR #28** (`9d24c47`): ifade yazılıp geri okunarak yeniden yargılanır; ikinci ağ her bitmiş sorgunun yalnız tanımın tablolarını okuduğunu denetler. Çalışan saldırı akışlarda 40, profillerde 12 yerin hepsinde reddedilir. Onarımdan sonraki deneme çıktısı: `evidence/allowlist-trial-after-fix.txt`.

Tutan (ayrıntı `findings.md`): kim neyi çağırabilir (401/403 tablosu), kısıtlı çağıranın reddi ve varlık sızdırmaması, `public_paths` altında bile kimliksiz ret, akış sayılarına ikinci bir yol olmaması, ayrılmış adlar, hata ve günlüklerde SQL ya da değer olmaması, ad ve değer kaçışları, okuma sınırı, dosya adları ve yollar, ayarların sınıfı, bağımlılık ve lisans değişikliği olmaması, dosyalarda sır olmaması.

## 5. Bulgulardan sonra `main`

| PR | Ne | CI |
|---|---|---|
| #27 | Servis bulguları (2, 3, 4, 5, 6, 8, notlar, S2, S3) | 6/6; smoke 30 kontrol (ret olayı ayrı sayılıyor) |
| #28 | YÜKSEK-1 | 6/6 |
| #29 | Bulgu 1 ve 7 (sayma kuralı 3 ve 4 değişti, kural 5 eklendi; deneme `spike/sameday/`, `evidence/sameday-trial.txt`, yapım `evidence/sameday-build.txt`) | 6/6 |

Üç onarımdan sonra `main` (`690429f`, 2026-12-23): Actions koşusu `51223608424` 6/6 başarılı. Entegrasyon 73 geçti, 37 atlandı; akışların MySQL testleri atlanmadan geçti (`test_flow_sql_real.py` 10, `test_served_real.py` 3); gerçek imajda smoke 30 kontrol; `demo-check` 12'nin 12'si. Doküman yayını `51223608680` başarılı.

Aynı-gün kuralı yerelde (`bc301b7`): 2106 test, PostgreSQL entegrasyonu 13 geçti; inceleyicinin `s1`, `s6`, `s7` betikleri düzeldi (giriş `placed` 2 → 5; `waiting` 4 → 2, bekleme 1,0 → 3,0 gün; `quoted > paid` yok); elle çıkardığım beş yeni durum dört lehçede tuttu.

İki onarım bir arada, yerelde (`ec78b6d`): akışlar, dashboards, birleşik, uçtan uca ve `bench/tests` 2017 geçti; PostgreSQL entegrasyonu 10 geçti, 8 atlandı.

## 6. Bırakılanlar

Sahibin kabulü bekleniyor; hiçbiri bir çağıranın okuyamayacağını okumasına yol açmıyor.

| Ne | Neden bırakıldı |
|---|---|
| Dashboards, maskelenen çağıranı hâlâ çağıran bazında reddediyor (akışlar artık akış bazında bakıyor: S1) | Ayrı karar; denenmedi |
| Kapalı bir akış adıyla sorulunca 403 dönüyor, 404 değil: varlığı öğrenilebilir | Akışın adı ve okuduğu kolonlar sır sayılmıyor; `/olap` da böyle |
| İkinci ağ, tanımın **kendi** tabloları üzerindeki bir alt sorguyu görmez | Onu yalnız birinci koruma durdurur; bugün durduruyor |
| T-SQL `TO_CHAR(d, 'biçim')` cast olarak yazılıyor, biçim hatasız düşüyor | Bu fazdan eski; sayı yazarının istediğinden başka biçimlenebilir |
| `FlowChecker`'ın kontrol başına 60 sn sınırı (yalnız komutlar) sessiz bağlantıda aşılabilir | Sunucuyu etkilemiyor |
| Profil dosyaları hâlâ `0600`; imajın salt okunur kökünde `./profiles` yazılamıyor | Dashboards'ın konusu, bu fazın değil |
| Vazgeçilen bir sorgu kaynakta sürüyor mu | Ölçülmedi |
| Hiçbir şey değiştirmeyen günlük satırı, araya tarihli bir aşama girmişse nesneyi geri götürür | Kural 5 kapsamıyor; yeni kural uydurulmadı. Günlüğe bir koşul çözer (`flows.md`); A1T ayarlarına aday |
| Tam gece yarısı atılmış saat damgası gün gibi okunur | Aynı-gün kuralının bedeli; tanım biçimi değişmesin diye değerden okunuyor |
| Aynı-gün kuralıyla büyük veride bir sayı 1,5 ila 3 kat uzun sürer (50.000 kayıt: DuckDB 0,62 → 1,56 sn, PostgreSQL 4,0 → 7,8 sn) | Ölçüldü, kabul edilebilir bulundu; daha büyüğü ölçülmedi |
| Küçük grup gizleme korumadır denemez (gizlenen 7 sayının 5'i geri çıkarılabiliyor) | ADR 18 öyle yazıyor; gösterim kararı |

## 7. Kontrol edilmeyenler

- Gerçek SQL Server, Oracle, MySQL ve MariaDB üzerinde saldırının kendisi ve onarım: yalnız her lehçe için yazılan metne bakıldı; yalnız PostgreSQL'de çalıştırıldı.
- T-SQL ve Oracle için üretilen sorgular hiçbir motorda koşmadı (gece koşusu dışında); Oracle'da gün farkı tam gün olmayan geçişlerde doğrulanamadı.
- İmaj burada kurulamadı (Docker Hub'a erişim yok): `make smoke` ve `make demo-check` yalnız CI'da.
- Aynı anda onaylayan iki süreç; sunucu okurken komutun yazması (yalnız kod okundu).
- Tekrarlanan toplamların kaynağa yükü.
- Onarımlardan sonra sunucu yeniden elle kullanılmadı: bütüne bakış `654c75d` üzerindeydi; sonrası için dayanak onarımların kendi testleri, betiklerin yeniden koşulması ve `690429f` üzerindeki CI.
- Saat dilimi taşıyan kolonlarda gece yarısı (yalnız cast denendi, akış değil).
- Konsolda akış ekranı yok (A2); bakılan, var olan ekranların bozulmadığıydı.
- `bench.redteam` ve gece koşusunun işleri.
