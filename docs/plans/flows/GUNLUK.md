# Günlük

Dal dal ne yapıldı, ne ölçüldü, ne açık kaldı. En yeni üstte.

| Dal | Görev | Durum |
|---|---|---|
| `docs/phase-a2-close` | A2 faz sonu: güvenlik denetiminin dosyaları, düşen iki CHANGELOG maddesi, `main`'in CI'ı | PR açık |
| `feat/flow-files-kept` | Saklanan akış dosyası yalnız baytları değişince çözümlenir (A3'ten önce) | `main`'de (PR #62) |
| `docs/phase-a2-report` | A2 faz sonu raporu (kural 12): `evidence/phase-a2.md` | `main`'de (PR #61) |
| `fix/flows-screen-recertified` | A2 faz sonu incelemesi: açıkken yeniden onaylanan akış yeniden açılır (inceleme 1, 2, 5) | `main`'de (PR #60) |
| `fix/flow-positions-judged` | A2 faz sonu incelemesi: konumlar yazıldıkları yerde yargılanır (inceleme 3, 4; D1–D3) | `main`'de (PR #59) |
| `feat/a2-checkpoint-2` | Kontrol noktası 2: eşiklerin raporu; sahibin makinesinde okunacak iki sayı için betik (denemede O1 tutmadı) | `main`'de (PR #58) |
| `feat/a2.6-screen-smoke` | A2.6: ekranın duman testi, gerçek Chrome'da, içerik politikası altında | `main`'de (PR #57) |
| `docs/a2.5-flows` | A2.5: akış belgeleri koda karşı yeniden okundu; README ve `llms.txt` "deneysel" | `main`'de (PR #56) |
| `feat/a2.4-time` | A2.4: kendi penceresi; gün, hafta, ay kovaları | `main`'de (PR #55) |
| `feat/a2.3-saved-positions` | A2.3: konumu saklamak, "Arrange" kipi | `main`'de (PR #54) |
| `feat/a2.2b-goal` | A2.2b: akışın hedefi | `main`'de (PR #53) |
| `feat/a2.2-flow-dashboard` | A2.2: pano, konsolun beşinci ekranı | `main`'de (PR #52) |
| `feat/a2.1a-fallback-memory` | Tek ifadenin düşüşü hatırlanır (yalnız beklenmiş olan) | `main`'de (PR #51) |
| `feat/a2.2a-place-layout` | A2.2a: yerlerin konumu ve simge adları | `main`'de (PR #50) |
| `trial/a2.1-layout` | A2.1: yerleşim denemesi (dagre alınmadı) | `main`'de (PR #49) |
| `feat/a2.1a-history` | Geçmiş rotası: sekiz an tek ifadede | `main`'de (PR #48) |
| `feat/a2.1a-one-statement` | Bir okumaya bir ifade (PostgreSQL) | `main`'de (PR #47) |
| `feat/a2.0b-step-names` | A2.0b: adımlar `tj_` ile; `documents`, `visits` gibi tablolar okunur | `main`'de (PR #46) |
| `fix/flow-table-named-as-step` | Adım adını taşıyan tablo reddedilir (yanlış tutar veriyordu) | `main`'de (PR #45) |
| `feat/a2.1a-places` | A2.1a: yerler (aşamaya `place`, `by=place`) | `main`'de (PR #44) |
| `fix/flow-transitions-order` | Geçişler tanımın sırasıyla | `main`'de (PR #43) |
| `design/a2.0-flow-screen` | A2.0: pano tasarımı (onaylandı) ve istediklerinin denemeleri (yerler, geçmiş, tek ifade) | `main`'de (PR #42) |
| `docs/phase-a1t-report` | A1T faz sonu raporu (kural 12): `evidence/phase-a1t.md` | `main`'de (PR #41) |
| `fix/preset-files-hardening` | A1T faz sonu incelemesi: bozuk, büyük, bağ olan ve iki kez yazılmış dosyalar (P1–P7) | `main`'de (PR #40) |
| `fix/line-names-several` | A1T faz sonu incelemesi: iki kaydı birden adlandıran satır (`lines_name_one`) | `main`'de (PR #39) |
| `fix/commands-use-console-settings` | A1T faz sonu kontrolü: komutlar konsolun ayarlarıyla çalışır | `main`'de (PR #38) |
| `fix/certify-says-its-rules` | A1T faz sonu denetimi: onaylayan hangi kurallarla onayladığını görür; `kept` durdurmayı kaldırmaz | `main`'de (PR #37) |
| `fix/console-settings-fail-closed` | A1T faz sonu kontrolü: konsolun ayarları dosyayla bağdaşmazsa sunucu açılmaz | `main`'de (PR #36) |
| `fix/equal-on-match` | A1T faz sonu incelemesi: `shared: equal`, kaydın bir sonrakini kendisinin adlandırdığı bağda | `main`'de (PR #35) |
| `feat/a1t.2-presets` | A1T.2: ön ayarlar, denetim eşikleri, kuralın kaynağı (G28) | `main`'de (PR #34) |
| `feat/a1t.1-flow-rules` | A1T.1: sayma kuralları tanımdan ayarlanıyor (G28) | `main`'de (PR #33) |
| `trial/tuning` | A1T.0: ince ayar denemesi (G28) | `main`'de (PR #32); ayar listesi onaylandı (altı ayar) |
| `fix/flows-under-masking` | A1 faz sonu incelemesi: maskeleme açıkken akışlar (bulgu S1) | `main`'de (PR #31); imajın duman testi 33 kontrol |
| `docs/phase-a1-report` | A1 faz sonu: bütünün kontrolü, rapor ve kanıtlar | `main`'de (PR #30) |
| `fix/flow-same-day` | A1 faz sonu incelemesi: aynı güne düşen aşamalar, değişmeyen günlük satırı (bulgu 1 ve 7) | `main`'de (PR #29); MySQL testi CI'da geçti |
| `fix/allow-list-reread` | A1 faz sonu denetimi: izinli listenin atlatılması kapandı | `main`'de (PR #28) |
| `fix/flow-service-hardening` | A1 sonu incelemesi: servis, depo, komut ve rota bulguları | `main`'de (PR #27); imajın duman testi 30 kontrol |
| `plan/tunable-rules` | G28: sektöre ve firmaya göre ince ayar; faz A1T planı | `main`'de (PR #26) |
| `feat/a1.5-flow-service` | A1.5: servis, rotalar, komutlar | `main`'de (PR #25); MySQL testi ve imajın duman testi CI'da geçti |
| `feat/a1.4-flow-store` | A1.4: depo, parmak izi, yerleşim | `main`'de (PR #23) |
| `feat/a1.3-flow-checks` | A1.3: kontroller; tuzakların bugünkü yeri | `main`'de (PR #22); MySQL testi CI'da geçti |
| `feat/a0.2-adr-18-accepted` | A0.1 ve A0.2: onaylar, ADR 18 kabul | `main`'de (PR #21) |
| `feat/a1.2b-flow-decisions` | A1.2b: sahibin dört kararı (bölüştürme, an, pencere, tarih) | `main`'de (PR #20); MySQL testi CI'da geçti |
| `feat/a1.2-flow-sql` | A1.2: ölçü SQL üretici; sayma kuralları denemesi | `main`'de (PR #19); MySQL testi CI'da geçti |
| `feat/a1.1-flow-model` | A1.1: akış tanımı modeli; biçim denemesi | `main`'de (PR #18) |
| `feat/a1.0-flow-worlds` | A1.0: zincirli iki dünya, yasak kelime testi | `main`'de (PR #15, sonra PR #16) |
| `feat/a0.3-flows-plan` | A0.3: plan, ADR 18 taslağı, denemeler, A3.0 | `main`'de (PR #14) |

## 2026-12-25 — Akış dosyaları her istekte yeniden çözümlenmiyor; dört karar

Sahibi dört öneriyi onayladı: kare süresi kendi makinesinde `owner.py` ile okunacak; dosya okuma A3'ten önce denenecek; saat dilimi ayarı ayrı iş; faz A2 raporunun 6. bölümündeki "nedeniyle bırakılanlar" kabul edildi.

Deneme `spike/kept-files/` (eşikler `fdeabed`, ölçümden önce). İki yol da bütün eşikleri tuttu; dosyanın baytlarına bakan yapıldı, çünkü eski bir içeriği gösteremez. 100 bakış 9,2–9,7 sn'den 1,5–1,7 sn'ye indi, `/health` 4,7 yerine en çok 0,5 sn bekliyor. İlk koşu "kazanç yok" dedi ve yanlıştı: istenen yol sunucuya ulaşmamıştı. Testler önce düştü (2), karşılaştırma kör edilince 4'ü düşüyor.

## 2026-12-24 — Faz A2 sonu: bütünün kontrolü (`docs/phase-a2-report`)

Rapor `evidence/phase-a2.md`. Bir önemli bulgu (açık sayfada yeniden onaylanan akışın sayıları eski adla çiziliyordu), dört küçük, yüksek ya da orta güvenlik bulgusu yok; hepsi PR #59 ve #60'ta. Kendi sınamam #60'ta bir hata daha buldu (odak tarih kutusundayken). Karar bekleyenler raporun 6. bölümünde; güvenlik denetiminin dosyaları onarımlar birleşince girer.

## 2026-12-24 — Kontrol noktası 2: rapor; sahibin makinesinde okunacak iki sayı

Rapor `evidence/checkpoint-2.md`: ekranı görmek için iki komut, on üç eşiğin burada okunan değerleri (on üçü tuttu), ve kapanmayan tek şey: kare süresi eşiği sahibin makinesi içindir, orada okunmadı.

O iki sayıyı (ilk sayılar, kare süresi) Node ve Playwright kurmadan okuyan betik denendi (`spike/owner/THRESHOLDS.md`, eşikler `b17970a`'da ölçümden önce; `spike/screen/owner.py`; `evidence/owner-trial.txt`). Duman testinin yardımcısını kullanır, Chrome'u pencerede açar. O2–O5 tuttu: kare süresi iki yolda aynı (16,7–16,8 ms, 1.000 nokta), sanal ekranda pencerede koştu, tarayıcı ve sunucu yokken birer cümle, geride süreç yok.

**O1 tutmadı** (iki yolun "yedi açılışın en yavaşı" arasındaki fark ≤ 0,3 sn): kayda geçen oturumda üç koşuda tuttu (0,21 / 0,20 / 0,07), kayda geçmeyen altı koşunun üçünde tutmadı (0,83 / 0,49 / 0,81). Eşiği gürültüsüne bakmadan koymuşum: eski betiğin kendi en yavaşı bugün 1,13 / 1,61 / 1,47 sn. Ortancalar arasındaki fark en çok 0,09 sn (bu sayım birinci koşudan sonra eklendi). Kurala göre betik sahibine verilmeyecekti; karar sahibine bırakıldı.

Yan bulgular: sunucu yeni başladıktan sonraki ilk açılış burada yaklaşık 1,95 sn (eşik 2 sn; iki kez denendi); `measure.mjs`'in Playwright'lı Chrome'u her koşuda `accounts.google.com`'u arıyor, yardımcınınki aramıyor. İkisi de faz sonu denetimine.

Ayrıca aynı ölçüm günün önceki sessiz koşusundan yavaş (ilk sayılar 0,88 sn yerine 1,1–1,5 sn): makine paylaşılıyor, neden ayrıştırılmadı.

## 2026-12-24 — A2.6: ekranın duman testi

Eşikler ölçümden önce (`6aaab86`). Önerilen: tarayıcıyı Node ve Playwright'la değil (ikisi de bağımlılık değil, CI'da yok, test orada hep atlanırdı), Python'dan, kilitteki `websockets` ile Chrome'un kendi protokolü üstünden sürmek. Deneme (`spike/smoke/trial.py`, `evidence/smoke-trial.txt`) örnek sunucuya karşı üç koşuda sekiz eşiği tuttu: 5 kutu ve rotada 5 yer, ilk sayı 11 ve rotanın `counted`'ı 11, ihlal 0, konan ihlal görüldü, iki saniyede 121–122 kare (p95 16,7–16,8 ms), tarayıcının açılıp kapanması 4,5–4,8 sn, tarayıcı yokken tek cümle ve ayrı çıkış kodu, geride süreç ve klasör yok.

İlk koşu iki şey gösterdi: betiğin kendi hatası (`/metrics`'i penceresiz sordu; şimdi ekranın sorduğu adresi soruyor) ve Chrome'un açılırken kendi güncelleme sunucusunu araması. Chrome artık bileşen güncellemesi kapalı ve 127.0.0.1 dışındaki her adı çözülemez sayarak başlıyor; dokuzuncu eşik (sayfanın sunucu dışına isteği: 0) ilk koşudan sonra eklendi ve öyle yazıldı.

Yapım (Opus): `tests/flows/browser.py` (tarayıcıyı bulan ve süren yardımcı), `tests/flows/integration/test_screen_smoke.py`, beş birim testi (`test_browser_finder.py`; önce düştü). Test tedarik dünyasını PostgreSQL'e koyar, tarihlerini bugüne taşır, akışı yerleri ve hedefiyle onaylar, `truejoin serve`'ü kendi sürecinde kimlik doğrulama açıkken başlatır ve okuyucu anahtarıyla `#flows/<ad>`'ı açar. Ürün kodu değişmedi. CI'ın entegrasyon komutuna `-rs` eklendi: atlanan test nedeniyle birlikte görünür.

Kendi girdimle: test olduğu gibi geçti (10,3 sn; 122 kare, p95 16,7 ms). Üç yerinden kör ettim, üçünde de düştü ve hepsini geri aldım: ürünün politikasına `'unsafe-inline'` eklenince "konan ihlal görülmedi"; ekrana başka bir adrese istek eklenince `connect-src` ihlali, satırıyla; ilk kutu bir fazlasını gösterince `'12' == '11'`. Geliştirici de üç yerinden kör etti (satır içi stil, yanlış sayı, betik hatası). Koşudan sonra Chrome ve sunucu süreci yok, profil klasörü yok, veritabanında dünyanın tablosu yok.

**CI'da koştu (PR #57'nin ilk koşusu, `938acd8`, entegrasyon işi):** `test_screen_smoke.py` geçti, atlananlar arasında yok (99 geçti, 37 atlandı; atlananların hepsi SQL Server, Oracle ODBC ve Superset). Koşucuda Chrome var ve kök olmayan kullanıcıyla, korumalı alanı açıkken başlıyor. CI'ın entegrasyon işine `TRUEJOIN_REQUIRE_BROWSER=1` kondu: Chrome bir gün koşucudan kalkarsa test sessizce atlanmaz, iş düşer.

**Vekil (kendi bulgum, PR açıldıktan sonra):** yardımcının Chrome'u ortamdaki vekili kullanıyordu; vekil varken `https://example.com/` isteği vekile gidiyordu (ad çözme kuralı vekilin çözdüğü ada işlemiyor), yani "127.0.0.1 dışına çıkamaz" cümlesi vekilli makinede doğru değildi. `--no-proxy-server` ile denedim: `http` ve `https` ikisi de `ERR_NAME_NOT_RESOLVED`, vekile istek yok, kendi sunucusu açılıyor. Geliştirici önce düşen testi yazdı (`test_browser_stays_here.py`: vekil yerine dinleyen bir soket, beş ortam değişkeni; bayraksız 7 bağlantı görüyor), sonra bayrağı ekledi. Bayrağı kaldırıp kendim koştum: düştü; geri koydum: geçti. Yalnız adlar sınandı; 127.0.0.1 dışında sayıyla yazılmış bir adres denenmedi.

Bırakılan, söylenerek: kare süresi CI kaydında görünmez (geçen testin çıktısı yazılmaz). Bulunan ama açılamayan bir Chrome testi atlatmaz, düşürür. Burada denenmedi: testcontainers yolu (Docker yok; CI'da koştu); Chromium, Firefox, Safari.

## 2026-12-24 — A2.5: belgeler koda karşı yeniden okundu

Kılavuzun (`docs/docs/flows.md`) çoğu PR PR yazılmıştı; davranış anlatan cümleyi hiçbir test tutmuyor. Geliştirici (Opus) kılavuzu, CHANGELOG'un akış maddelerini, `CLAUDE.md`'nin akış bölümünü ve konsolun kılavuzunu koda karşı baştan okudu; ben değişen her cümleyi kodda ayrıca aradım.

Eskimiş çıkanlar: "ekran hiçbir şey değiştirmez" (yönetici konum saklayabiliyor); "Oracle'ın SQL'i hiç koşmadı" (entegrasyon testleri Oracle'a elle çıkarılmış küçük durumları soruyor: yerler, geçmiş, tek ifade; denetimler, servis, tutar ve gecikme sorulmuyor); yer görünümünün adım adları (`tj_` öneki yoktu); aynı adlı akış iki veritabanındaysa adres `veritabanı:ad`; gecikme kutusunun çizgisi yok; sekizden biri gizliyse ortalama çizgisi çizilmiyor; `/metrics` yanıtında `database` ve `digest`; CHANGELOG'da "sayı başına bir toplam" ve "her çağrı bir olay bırakır" cümleleri; `CLAUDE.md`'de rotalar ve alan modülleri eksikti. ADR 18'in aynı cümlesine tarihsiz bir düzeltme değil, "karar verildiğinde böyleydi, sonra şu oldu" notu kondu. Konsolun kılavuzunda eskiyen çıkmadı.

Kılavuzun başındaki not artık motor motor neyin sorulduğunu tabloyla söylüyor: PostgreSQL (bir dünya, denetimler, servis, her ayar elle), MySQL (öteki dünya; ayarlar yalnız "iki sorma yolu aynı sonucu veriyor" diye), Oracle (küçük durumlar), SQL Server (hiç; SQL'i yalnız DuckDB'de çevrilerek koşuyor). README'nin yetenek satırı, konsol satırı ve Türkçe özeti "deneysel" diyor ve nedenini söylüyor; iki `llms.txt`'ye akış satırı eklendi.

Koştu: `mkdocs build --strict`, paket testleri, konsol kılavuzu ve dil testleri. Koşmadı: sunucu, tarayıcı, veritabanı (ekran kodu okunarak denetlendi); sayma kurallarının örnekleri yeniden hesaplanmadı, onları tutan testlere güvenildi.

Faz sonu denetimine not: geçmiş yanıtı `every`'yi veriyor, birimini (`unit`) vermiyor; belgede söylendi, yanıta eklemek ayrı iş.

## 2026-12-24 — A2.4: pencere ve kovalar

Eşikler ölçümden önce (`5a421be`). Önerilen: pencerenin sonu bir gündür; kova pencerenin sonunda biter ve bir gün, bir hafta ya da bir takvim ayı uzunluğundadır (k ay öncesi sonun kendisinden sayılır; o gün yoksa ayın son günü); sekiz kova; rotada `unit=days|months`. Geçmişin ifadesi her anın penceresini bağlanan değer olarak aldığı için ifade değişmiyor: deneme ayın hesabını betikte yapıp pencereleri bugünkü ifadeye bağladı (`spike/time/trial.py`, `evidence/time-trial.txt`).

Sonuç: T1 (elle dokuz durum), T2 (müşteri dünyasında haziran ve mayıs, elle tutulanlarla aynı), T3 (16 geçmiş, 1.858 satır, her an penceresinin tek tek okunanıyla aynı; 31'inden geri aylar 28, 30, 31 gün) tuttu. T4 tutmadı: sekiz gün ve sekiz ay sekiz haftanın 0,90 ve 0,79 katı (tuttu), ama 53 gün 7,30 sn, 3,33 katı (sınır 3). Aşan yeni birim değil an sayısı; 53 an bugün de istenebiliyor. Kurala göre yapıldı, süre burada ve PR'da söylendi. T5 (beklenen sınırlama) görüldü: tedarik dünyası saatini UTC tutuyor, ayları 21:00'de başlıyor; 06-30 21:00'den bir ay geri 05-30 21:00, dünyanın ay başı değil. Rotanın günü ve ayı veritabanı saatinindir.

Yapım (önce başarısız testler `e98cad9`; sonra `bdb89af`, `e1e0bf7`, `2613d32`, `9ca1f3e`, `bd1dc32`): `domain/flows/windows.py` (`months_back`, `windows_back`), `Flows.history(unit=)`, rotada `unit`; ekranda iki tarih girişi (tarayıcının kendi denetimi, yeni bileşen yok), **Days / Weeks / Months**, başlık, oynatma, kutular ve açıklama birime uyar; tam takvim ayı olan kova ayın adıyla yazılır; pencere artık tarayıcının o anki saatinde değil bugünün sonunda biter. Ekranın eşikleri yapımdan önce yazıldı (`6d9ad00`).

Kendi girdimle, rotalardan (`spike/time/verify_build.py`, `evidence/time-verified.txt`, 29 kontrolün 29'u): iki dünyada, iki görünümde, altı pencere dizisinde (sekiz ay; 31'inden ve saatli; dört çeyrek; artık günden; sekiz gün; 53 gün) pencereler denemenin hesabıyla aynı ve her an `/metrics`'in o penceredeki yanıtı; `unit=days` birimsiz yanıtla harfi harfine aynı; yedi bozuk istek 422; bugünü tutan akış 409.

Tarayıcıda, gerçek sunucuda, makine boşken (`spike/time/verify_screen.mjs`, `evidence/time-screen-verified.txt`, 12 kontrolün 12'si): tablonun 40 hücresi haftada, günde, ayda ve tam takvim aylarında, pencerelerini kendim hesaplayıp `/metrics`'e ayrıca sorduğumla aynı; klavyeyle yazılan geçen ay için kutular rotanınki; hiçbir adres iki kez sorulmuyor; pencere olmayan tarihler hiçbir şey sormuyor. İlk koşuda betiğim tablonun hücrelerini yanlış yerden okuyordu (her hücre farklı çıktı); betiği düzelttim. Eşikleri kendim ölçtüm (`evidence/screen/measure-time-quiet.txt`): değişiklikten sonra farklı sayı 0 (90 durumda 6.516 sayı); klavyeyle çalışmayan denetim 0; değişim en yavaş 0,80 sn (eşik 2); yeniden sorulan adres 0. Önceki dokuz eşik de tuttu (ilk sayılar 0,88 sn, kare 16,7 ms, saklama 0,22 sn). Design Slop Cop: 14'ün 0'ı.

Bırakılan: gün ve ay veritabanı saatinindir (saat dilimi ayarı yok); 53 anlık geçmiş 50.000 kayıtta 7,3 sn; tarih alanları tarayıcının biçiminde yazılır, konsolun dilinde değil; pencere ve birim adreste değil, ziyaretin durumu; tutarın ve gecikmenin geçmişi yok. Koşulmadı: `tests/flows`'un tamamı, MySQL/Oracle/SQL Server entegrasyonu, smoke, demo (CI); Firefox, Safari; sahibin makinesi.

## 2026-12-24 — A2.3: konumu saklamak

Akış rotalarının ve ekranın ilk yazan işlemi. Eşikler ölçümden önce (`1f95ed3`): iki yol, onaylı dosyayı yeniden yazmak (R) ve yanında ayrı dosya (S). Deneme paketi değiştirmeden iki yolu `FileFlowStore`'un üstüne yazdı (`spike/redraw/trial.py`, `evidence/redraw-trial-1.txt`, `-2.txt`). R, yeniden onayla yarışı tutmadı: komutun sildiği eski tanım geri yazılıyor, adın iki onaylı tanımı kalıyor; saklama anının saatiyle yazılsa ad silinen tanımı okurdu. S onay, dosya (baytı baytına aynı), yarış, geri alma, yeniden onayda taşıma ve bozuk kayıt eşiklerini tuttu. Hız eşiğini (50 ms) yazıldığı gibi ölçülünce ikisi de tutmadı (R 174–177, S 77–100 ms): ölçüm saklamayı akışı geri okumakla birlikte saymıştı. Sonradan eklenen ayrıştırma (önceden yazılmış eşik değil): yazmanın kendisi S'de 0,5 ms, R'de 84 ms. Kural gereği bulgu sahibe gitti; sahibi S'yi ve `DELETE`'i onayladı.

Yapım, arka uç (önce başarısız testler `20c446c`: 71 başarısız; sonra `1bf095d`, `9d8ac5b`, `1a1efe0`): `FlowStore.redraw` / `as_certified`, yan dosya `<ad>.layout.json` (`truejoin-flow-layout/0`), depo okurken üstüne koyar; `Flows.redraw` / `drawn_as_certified`; `PUT` ve `DELETE …/flows/{ad}/layout` (`admin`, `read`, satır kuralı yok, akışın `may_read`'i); denetim kaydında `flow layout <özet>: N positions` / `as certified`. Onay yan dosyayı siler (konumlar adla yeni onaya taşındıktan sonra).

Kendi girdimle, rotalardan (`spike/redraw/verify_build.py`, `evidence/redraw-verified.txt`, 25 kontrolün 25'i; müşteri dünyası, kendi anahtarlarım ve gövdelerim): yedi yetkisiz çağrı reddedildi; iyi bir istekten sonra bakış yeni konumları veriyor, `/metrics` ve `/history` harfi harfine aynı, onaylı dosya baytı baytına aynı; 21 bozuk gövde 422; ad olmayan adlar 404 ve hiçbir yerde dosya oluşmuyor; yan dosyanın yerine konmuş bir bağlantının gösterdiği dosyaya dokunulmuyor; aynı anda sekiz saklamanın hepsi kalıyor; `DELETE` iki kez; yeniden onayda konumlar taşınıyor; denetim kaydında ve günlükte hiçbir koordinat ya da gövde sözü yok. İki şey beklediğim gibi değildi ve betiği ürünün kuralına göre düzelttim: eksik yetkiyle reddedilen çağrı (401/403) denetim kaydına yazılmıyor (ürünün bütün rotalarında böyle: yetki denetimi rotanın kodundan önce); bir gövdede iki kez söylenen ad kabul ediliyor ve sonuncusu geçerli (JSON'un kuralı). Testlerin DuckDB kaynağı birkaç iş parçacığından sorulamıyor (aynı anda sekiz bakış da orada düşüyor); eşzamanlılığı tek döngüde ve gerçek sunucuda denedim.

Yapım, ekran (önce başarısız testler `0b924e2`; sonra `2c31726`, `a4d3cdb`, `fa36c9c`, `fe8524b`): yöneticiye **Arrange**; kipte kutular işaretçiyle (parmak dahil) ve ok tuşlarıyla hücre hücre taşınır, dolu hücreye gitmez; **Save positions** yalnız yeri değişen kutuları yollar; **Cancel**; **As certified** önce sorar. Kip sürerken liste ve haftalar kullanılamaz, noktalar durur. Kılavuz iki dilde.

Düzenlemenin eşikleri yapımdan önce yazıldı (`1289288`); makine boşken kendim ölçtüm (`evidence/screen/measure-arranging-quiet.txt`): klavyeyle taşınamayan kutu 0 (67 kutu, dört çizim); okuyana gösterilen denetim 0; üst üste kalan kutu 0 (dört çizimde ellişer rastgele hamle); saklama en yavaş 0,36 sn (eşik 1). Ekranın beş eşiği yeniden: CSP 0, ilk sayılar 1,19 sn, kare 16,7 ms, azaltılmış harekette oynayan 0, klavyeyle ulaşılamayan 0. Tarayıcıda kendi kontrolüm (`spike/redraw/verify_screen.mjs`, `evidence/redraw-screen-verified.txt`, 16'nın 16'sı): ekranın sakladığını rotaya ayrıca sordum (yalnız taşınan yer, iki sıra aşağıda); okuyan sayfayı yeniden açınca yeni yerinde görüyor ve hiçbir denetim görmüyor; dolu hücreye sürüklenen kutu geri dönüyor; gerçek sunucuda aynı anda sekiz saklamanın hepsi kalıyor; onaylandığı gibi çizim soruyor ve geri getiriyor. Design Slop Cop: 14'ün 0'ı.

Bırakılan: eksik yetkili denemeler denetim kaydında yok (ürün genelinde; faz sonu güvenlik denetimine not); bir onay eski konumları okuduktan sonra ve eski akışı silmeden önce saklanan konum kaybolabilir; deponun kilidi süreç içidir (iki sunucu süreci, ayarlar değişirken iki kuşak: denenmedi); yan dosya onaylı dosyayla yedeklenmezse akış onaylandığı gibi çizilir; `touch-action` SVG içinde işe yaramadı, yerine kip sürerken `touchmove` dinleyicisi var (yalnız Chrome'da denendi); reddedilen ok tuşu ekran okuyucuya bir şey söylemiyor; elli aşamalı akışta son kutudan "Save positions"a klavyeyle dönmek elli kadar tuş; Türkçede gecikme satırı kutusundan taşıyor (bu işten önce de öyleydi). Yan bulgu: her istek saklanan bütün akış dosyalarını yeniden okuyup doğruluyor (elli aşamada 34–46 ms). Koşulmadı: `tests/flows`'un tamamı, entegrasyon, smoke, demo (CI); Firefox, Safari, gerçek ekran okuyucu; Windows; sahibin makinesi.

## 2026-12-24 — Düşüşün neyi hatırlanır: yalnız beklenmiş olan

Sahibi "yalnız zaman aşımı hatırlansın" önerisini onayladı; öneri denenmemişti. Eşikler ölçümden önce (`5a55584`): gerçek PostgreSQL'de kaynağın dört hâli (hiç bitmeyen ifade, hemen gelen hata, sunucunun kendisinin 1,2 sn sonra kestiği ifade, 0,3 sn sonra kopan bağlantı) ve üç kural (bugünkü; A: yalnız `TimeoutError`; B: ayrıca en az 1 sn beklendikten sonra gelen hata).

Sonuç (`spike/fallback-kinds/THRESHOLDS.md`, `evidence/fallback-kinds-trial-1.txt`, `-2.txt`): hemen gelen hatayı her okumada yeniden denemenin ölçülebilir bedeli yok (0,55–0,59 sn; düz tek tek okuma 0,61 sn). A, sunucunun kestiği ifadeyi hatırlamıyor: her okuma yeniden deniyor ve 1,93 sn sürüyor. B onu da hatırlıyor (0,54 sn). Yazılan süre sınırı birinci koşuda B'de de tutmadı: sınır çok okuma yapmış bir servisin ortancasına dayanıyordu, karşılaştırılanlar yeni servislerin okumalarıydı. İkinci sayım (benzer benzerle, dörder servisin ortancası) birinci koşudan sonra eklendi ve öyle yazıldı.

Ölçümden önce yazılan kurala göre **A'nın yerine B yapıldı** (`643e1be`; önce başarısız testler `6aa6156`): `FALL_BACK_WORTH` 1 sn; `TimeoutError` ya da servisin saatiyle en az 1 sn beklenmiş hata hatırlanır. Sahibin onayladığından ayrıldığı yer bu ektir; PR #51'de yazıyor.

Kendi girdimle, yapılan kodda (`spike/fallback-kinds/verify_build.py`, `evidence/fallback-kinds-verified.txt`, 13 kontrolün 13'ü): hemen gelen hata sürerken her okuma dener ve hiçbir şey hatırlanmaz, kaynak düzelince ilk okuma tek ifadeyle; kopan bağlantıdan sonra sayılar gelir ve sonraki okuma tek ifadeyle; sunucunun kestiği ifade hatırlanır, on dakikaya 5 sn kala denenmez, geçince denenir; yarım saniyelik bekleme süresinin dolması da hatırlanır; sayılar her okumada aynı.

Bırakılan: servisin saati duvar saati; deneme sırasında ileri alınan bir saat (yaz saati) hemen gelen bir hatayı beklenmiş sayar, o akış on dakika tek tek okunur (sayılar değişmez). Bir saniyeden kısa sürede gelen ama süren hata her okumada günlüğe bir satır yazar. 1 saniyenin değeri seçimdir. Koşulmadı: entegrasyon, smoke, demo: CI.

## 2026-12-24 — Sahibinin kararları: yerleşim; düşüşü hatırlamak

PR #46, #47, #48, #49 `main`'de. Sahibi iki öneriyi onayladı: sunucunun yerleşimi kalır, yerler aynı işlevle yerleşir, dagre alınmaz; tek ifadenin düşüşünü hatırlamak denenir. Ekran iki PR'da yapılacak: önce sunucuda yerlerin konumu ve simge adları (`feat/a2.2a-place-layout`), sonra konsoldaki pano. Düşüşü hatırlamanın eşikleri ölçümden önce yazıldı (`spike/fallback-memory/THRESHOLDS.md`).

**Düşüşü hatırlamak: deneme ve yapım (`feat/a2.1a-fallback-memory`).** Deneme paketi değiştirmeden gerçek PostgreSQL'de koşuldu (`evidence/fallback-memory-trial.txt`): dört eşik de tuttu (tek ifade hiç bitmezken üç okuma 2,9 / 3,1 / 2,7 sn yerine 2,9 / 0,6 / 0,6 sn). Yapım önce başarısız olan 14 birim testi ve bir entegrasyon testiyle: `FALL_BACK_FOR` 10 dakika, `FALL_BACKS_KEPT` 100, anahtar veritabanı + tam tanım + görünüm, zaman servisin saatinden.

Kendi girdimle, yapılan kodda (`spike/fallback-memory/verify_build.py`, `evidence/fallback-memory-verified.txt`, 11 kontrolün 11'i): denemenin hiç bitmeyen ifadesi, ürünün kendi hatırlaması ve benim oynattığım saatle: ilk okuma düşüyor ve bekliyor, ikinci ve üçüncü denemiyor; başka akış ve öbür görünüm etkilenmiyor; 10 dakikadan bir saniye önce denenmiyor, sonra deneniyor; kaynak düzelince süre dolana kadar tek tek, sonra tek ifade ve hatırlanan siliniyor; yeni servis hatırlamıyor.

Açık nokta: her hata hatırlanıyordu; aşağıdaki girişte değişti (yalnız beklenmiş olan). Koşulmadı: PostgreSQL dışındaki entegrasyon, smoke, demo: CI.
## 2026-12-24 — A2.2b: akışın hedefi

Sahibi tanıma hedef eklenmesini onayladı ("eklensin"). Eşikler ve el sayıları ölçümden önce (`1fdb03f`): hedef bir aşama; varan o aşamanın girişi; bekleyen, tanımın sırasında hedeften önce yazılmış aşamalarda duranların tutarı. Deneme paketi değiştirmeden, rotaların bugünkü yanıtlarından hesapladı (`spike/goal/trial.py`, `evidence/goal-trial.txt`); altı eşik de tuttu: el sayıları (tedarik haziran 4 ve 3.500; müşteri 1, 3.200, faturalanan 900); onaylanan tasarımın iki kutusu dokuz pencerenin dokuzunda aynı; hedefin yeri hedef değil (müşteride dokuz pencerenin dördünde `cash` yerine giriş, `paid`e varandan farklı); ekranın toplayabildiği 14 durumda tutarın altında kalıyor (en küçük grup 3 iken tedarikte 0'a karşı 3.500), öyleyse bekleyen sunucuda tek sayı; bugünü tutan akışta verecek bir şey yok.

Yapım (`549416b` önce başarısız testler: 30 başarısız; sonra `6e5d8c0`, `f47cd4e`, `51745ae`, `7864b69`, `e5b8cfe`): `Flow.goal` (söylenince özette; bugünü tutan akışta ve olmayan aşamada reddedilir), `GoalGiven` (yalnız aşama görünümünde), rotanın yanıtında `goal`, `flow show` satırı, ekranda iki kutu (yer görünümünde aşama görünümü de okunur), kılavuz iki dilde. `sqlglot_flow.py` ve ifadelerin sabit dosyası değişmedi.

Kendi girdimle (`spike/goal/verify_build.py`, `evidence/goal-verified.txt`, 23 kontrolün 23'ü): iki dünyada on birer pencerede rotanın söylediği, denemenin hedefsiz akıştan hesapladığıyla aynı ve öbür bütün sayılar olduğu gibi; el sayıları; tasarımın dokuz penceresi; geçmişin sekiz haftası her haftanın varanı; kendi hedeflerim (`stored`: 4 ve 800; ilk aşama: 2 ve 0); en küçük grup 3 ve 5 iken bekleyen, okumanın satırlarındaki nesne sayısına göre tek sayı olarak veriliyor ya da tutuluyor (27 durumun 14'ünde bir aşaması tutulmuşken veriliyor); yer görünümünde ve hedefsiz akışta anahtar yok; üç ret. Hedefsiz üç tanımın özeti `main`dekiyle aynı.

Tarayıcıda, makine boşken (`spike/goal/verify_screen.mjs`, `evidence/goal-screen-verified.txt`, 15 kontrolün 15'i): iki akışta iki kutu rotanın ayrı sorulan yanıtıyla aynı (4 ve 3.500; 1 ve 3.200); hafta seçilince o haftanın varanı; iki görünümde aynı; hiçbir adres iki kez sorulmuyor; hedefsiz akışın kutuları eskisi gibi. Yerleri ve hedefi olan akışın ilk sayıları (iki okuma) yedi ziyarette en yavaş 1,81 sn: ölçüldü, önceden yazılmış bir eşik değil (yazılan eşik elli aşama içindi). Beş eşik makine boşken yeniden ölçüldü ve tuttu (`evidence/screen/measure-goal-quiet.txt`: ilk sayılar 1,71 sn, kare 16,7 ms). Design Slop Cop iki akışta 14'ün 0'ı.

Bırakılan: "önce" tanımın sırasıdır, denetlenmiyor (hedeften önce yazılmış bir yan aşama bekleyene girer); bekleyenin sekiz haftalık çizgisi yok (tutarın geçmişi rotada yok); `check` ve `certify` hedefin onaylı akışınkinden farkını söylemiyor; yer görünümünde açılan böyle bir akış iki okumayı birlikte sorar; 412 px'te "Before delivered: amount" iki satıra kırılıyor. Koşulmadı: `tests/flows`'un tamamı, MySQL/Oracle/SQL Server entegrasyonu (MySQL'de `check_goal` yazıldı, koşmadı), smoke, demo: CI.

## 2026-12-24 — A2.2: pano, konsolun beşinci ekranı

Eşikler yapımdan önce depoya yazıldı (`bench/flows/thresholds.yaml`, `45679bc`). Ekran: `console/flows.js` ve `flowmap.js`, adres `#flows/<ad>/<yer ya da aşama>`; yerler ve aşamalar arasında geçiş; dört kutu, tuval (simgeler, şeritler, noktalar, son sekiz haftanın sütunları, ortalama yalnız bir şeyin çıktığı yerde), yer × hafta tablosu (zaman denetimi) ve seçili yer. Simgeler `@carbon/icons` 11.94.0'dan, `ICONS` listesiyle iki yönlü tutuluyor. Kılavuz bölümü iki dilde.

Ölçüm (`spike/screen/measure.mjs`, `evidence/screen/measure.txt`; başsız Chrome, iki çekirdek, sahibin makinesi değil): CSP ihlali 0; ilk sayılar 50 aşamada en yavaş 1,25 sn (eşik 2); 1.000 hareketli noktada karelerin %95'i 16,8 ms (eşik 33); azaltılmış harekette oynayan öğe 0; klavyeyle ulaşılamayan kutu 0 (67 kutuda). Beşi de tuttu. Sayfadaki 510 sayı rotalarınkiyle aynı. Yönlendirme 200 rastgele akışta denendi: kutu kutunun, şerit kutunun, yazı yazının üstüne gelmiyor. Design Slop Cop: iki akışta 14'ün 0'ı.

Kendi girdimle (`spike/screen/verify_build.mjs`, `evidence/screen/verified.txt`, 9 kontrolün 9'u): sunucuyu kaynaktan başlattım, ekranı tarayıcıda sürdüm; kutulardaki bekleyen, sayılan ve tutar kutusu rotaların ayrı okunan yanıtlarıyla aynı; klavyeyle seçilen yer adrese yazılıyor; sayfa hatası ve CSP ihlali yok; hiçbir öğede `style` yok. Görüntülere baktım.

Onaylanan tasarımdan farklar: üstteki iki tedarike özel kutu yerine "yeni giren" ve akıştaki toplam tutar (tanımda hedef yok); yerin içindeki aşamalar küçük tablo; gecikme kutunun içinde; tuvalin nokta ızgarası yok. Rotaların eksiği: okunabilen veritabanlarını listeleyen rota yok (ekran `/health`'ten alıyor); pencere tarayıcının saatiyle bitiyor.

Koşulmadı: bütün paket ve kapsam eşiği, entegrasyon, smoke, demo (CI); Firefox, Safari, ekran okuyucu; sahibin makinesi.

## 2026-12-24 — A2.2a: yerlerin konumu ve simge adları

Sahibi yerleşim önerisini onayladı (sunucunun yerleşimi ve Y1; dagre alınmaz). Yapım `feat/a2.2a-place-layout`: `Layout.place_positions` ve `Layout.icons`; ikisi de görünüş (özette yok, onaylı akıştan adla devralınır, konumu olan yer oynatılmaz). Simgeler `domain/flows/icons.py`'deki 32 Carbon adından; listeden ad çıkarılmaz. Bakış (`GET …/flows/{ad}`) ikisini de söyler, yoksa anahtarı koymaz.

Kendi girdimle (`spike/layout-places/verify_build.py`, `evidence/place-layout-verified.txt`, 12 kontrolün 12'si): iki dünyada yerler denemenin Y1 konumlarında; aşamalar yerinde; yer söylemeyen akışın bakışı `main`'in verdiğiyle aynı; liste dışı simge reddediliyor; sürüklenen yer yerinde kalıyor, özet değişmiyor. İlk koşuda iki kontrol betiğin kendi kusuruyla düştü (karşılaştırdığı döküm `places` anahtarından önce alınmıştı).

Bırakılan: dosyadan çıkarılan simge geri gelir; olmayan bir adın konumu sessizce atılır. Koşulmadı: entegrasyon, smoke, demo: CI.

## 2026-12-24 — A2.1: yerleşim denemesi

Eşikler ölçümden önce (`6bb9a03`). İki dünyada sunucunun yerleşimi, dagre (`dagre-d3-es` 7.0.14, bu makinede vardı; bir şey kurulmadı) ve yerler için iki aday (Y1: aynı işlev yerlerin üstünde; Y2: aşamaların ortalaması), düz çizgiyle kesişme ve kutunun üstünden geçme sayılarak karşılaştırıldı. Kesişme hiçbirinde yok. Üstünden geçme: tedarik aşama 4'e 2-3, müşteri aşama 2'ye 0 dagre lehine; müşteri yer görünümünde Y1 3, dagre 0. **L1 gereği dagre sahibine gidiyor; L2 ve (şeride sığan kutuyla) L3 tutmadı.** İlk koşunun kutusu şeride sığmıyordu; ikinci koşu sonradan eklendi ve öyle yazıldı.

Sayılan şey panonun çizmediği düz çizgi: yönlendirilmiş çizimde (atlayan üstten yay, yan şeride inen o şeridin içinden, geri dönen alttan kesikli) sunucunun yerleşiminde hiçbir şerit kutunun üstünden geçmiyor (göz kararı; `evidence/layout-places/`). Öneri: sunucunun yerleşimi ve Y1; dagre alınmasın. Ekran için bulgu: panonun kutusu şeritten yüksek, konumlar hücre olarak okunmalı.

## 2026-12-24 — A2.0b: adımların adları; tek ifadenin onayı

**Sahibinin kararı:** iki öneri de onaylandı: adımlara hiçbir tablonun taşımayacağı adlar; bir okumaya bir ifade. PR #42, #43, #44, #45 `main`'de.

**Adımların adları, deneme** (`spike/step-names/`, eşikler `2f05e1b`, ölçümden önce): adımlar `tj_` ile başlayınca üç akışın 288 ifadesinin (aşama ve yer görünümü, sayılar ve denetimler, dört lehçe) satırları bugünkülerle aynı; adı eski bir adım adı olan 24 tablo dört lehçede ve gerçek PostgreSQL'de doğru okunuyor (bugünkü adlarla 8'i yanlış ya da hatalı). Dört eşik tuttu. Denenmedi: gerçek MySQL, SQL Server, Oracle.

**Yapım (aynı dal):** ön ek tek yerde söyleniyor (`_OURS`, `as_written`); adımlar yazıldıkları yerde ad alıyor, ret kuralı yeni adlarla duruyor. Hiçbir sayı değişmedi; tanımların özeti ve dosyası aynı; eski ifadelerin özetleriyle fark yalnız adlar (test bunu tutuyor); önceden onaylı akış yeniden onay istemeden okunuyor. Kendi girdimle: yeniden üretme betiğindeki on iki tablonun on ikisi tutar 1 ve 1 veriyor, hiçbiri reddedilmiyor; HTTP üzerinden aşama görünümü `main`'in yanıtıyla, yer görünümü tedarikte 3, 2, 1, 4, 1 (16 kontrolün 16'sı). Koşulmadı: son küçük düzeltmeden sonra bütün `tests/flows`, MySQL ve Oracle entegrasyonu, kapsam eşiği: CI koşar. Not: `test_step_names.py` artık 5 dakika sürüyor.

**Bir okumaya bir ifade, yapım (`feat/a2.1a-one-statement`, adımların adlarının üstünde).** Derleyici bir okumanın bütün sayılarını, adımları paylaşan tek ifade olarak da yazıyor (`CompiledFlow.whole`); ifade derleyicinin ağaçlarından kuruluyor, kolonlar tipli, her ölçünün tutarı kendi kolonunda (tek kolonda kesin sayı hanesini yitiriyordu). Şimdilik yalnız PostgreSQL böyle okuyor (`READS_WHOLE`), çünkü ölçülen tek motor o. Tek ifade hata verir ya da süresi dolarsa sayılar bugünkü gibi tek tek okunur ve günlüğe yalnız veritabanının adı ile hatanın türü yazılır. Aynı adı taşıyıp metni başka olan ikinci adım numara alır (`tj_documents_2`) ve tablo adı olarak reddedilir.

Ölçüm (`spike/single/measure_build.py`, `evidence/single-build.txt`; servis üzerinden, 50.000 kayıt, PostgreSQL 16): tek tek 9,5–10,1 sn, tek ifade 1,6–2,0 sn; **eşik (2 sn) tuttu, payı dar** (bir tur 2,10 sn). Kendi koşum: 7,34 sn ve 1,70 sn (0,23 kat), sayılar aynı, düşen okuma yok. Kendi girdimle rota yanıtları `main`'inkilerle aynı (16 kontrolün 16'sı; tedarik dünyası PostgreSQL lehçesinde, yani tek ifadeyle okunuyor).

Koşulmadı: MySQL ve Oracle entegrasyon testleri (yazıldı; CI ilk kez koşacak), SQL Server, 200.000 kayıt servis üzerinden. Bulunan: tek ifadeyi hiç bitirmeyen kaynakta her okuma 30 sn'ye kadar fazla sürer (servis düşüşü hatırlamıyor): sahibin kararı. `pytest tests/flows` bu makinede artık 32 dakika.

**Geçmiş rotası, yapım (`feat/a2.1a-history`, tek ifadenin üstünde).** `GET …/flows/{ad}/history`: N an için bekleyen, sayılan, giren tek ifadede; her motor böyle okur. Servis üzerinden sekiz hafta 50.000 kayıtta 1,8–2,0 sn, 200.000 kayıtta 8,2–8,7 sn: H2 tuttu (200.000'de pay dar). Kendi girdimle: rotanın sekiz haftası `main`'den hafta hafta alınan dökümle aynı, yere göre de (13 kontrolün 13'ü). Tutarın ve gecikmenin geçmişi yok. Koşulmadı: MySQL, Oracle (CI), SQL Server. `pytest tests/flows` artık 34 dakika.

## 2026-12-23 — A2.0: ekranın çizimi (`design/a2.0-flow-screen`)

Düğüm, kenar, kart ve lejant, iki örnek dünyada rotaların verdiği gerçek sayılarla çizildi (ANALIZ §5.6, `spike/design/`, `evidence/design/`): tedarik akışı açık ve koyu temada, müşteri akışı yan şeridi ve geri dönüşüyle, bir de varsayılan en küçük grupla (her sayı eşiğin altında). Ekran kodu yazılmadı; onay bekliyor.

**Çizimde olmayan:** doluluk (rota ortalama stok vermiyor), "Superset'te aç" (A3), zaman denetimi (A2.4), hareket.

**Denenmedi:** 50 aşamalı akış.

**Genel durum panosu (aynı gün, sahibinin isteğiyle: "gösterişli bir pano", doluluk ilk sürümde).** Hareketli tek sayfa: `evidence/design/dashboard.html`. Veri rotalardan, haftada bir çağrıyla (`spike/design/buckets.py`, 18 çağrı); yerler simgeli, aralarında kalınlığı geçen sipariş olan şeritler ve hareket eden noktalar, her yerde son sekiz haftanın bekleyeni ve ortalaması, altta yer × hafta tablosu (zaman denetimi de o), seçili yerin içindeki adımlar. Design Slop Cop (`e2fab6c`): sistemin temasında 14'ün 0'ı; koyu tema zorlanınca "Perma dark", bırakıldı (sayfa sistemi izler). Sayfa kullanılarak denendi (`evidence/design/dashboard-tried.txt`).

**Bulunan:** sonda duran yerde ortalamaya göre doluluk bir şey söylemiyor; `/metrics` geçişleri her çağrıda aynı sırayla vermiyor (sayılar aynı); haftalık seri 18 çağrı istiyor; özetle ayrıntıyı bugün yalnız betik birbirine bağlıyor.

**Sahibinin kararı (2026-12-23):** pano onaylandı; soyut görünüm B yolu; ortalama çizgisi yalnız bir şeyin çıktığı yerlerde. `TODO.md` A2.0 kapandı, A2.0a (denemeler) ve A2.1a (yapım) eklendi.

**A2.0a denemeleri (aynı gün; eşikler ve elle sayılar ölçümden önce, `c8aa34a` ve `4099054`):**

- **Yerler** (`spike/places/`): eklenen bir adımla yerin sayıları aşamalarınkinin toplamı, ortanca gün bağımsız okunanla aynı, elle sayılar dört lehçede ve gerçek PostgreSQL'de aynı, yer verilmeyince SQL bayt bayt aynı, süre 1,07 kat. Dört lehçe eşiği yazıldığı gibi tutmadı (Oracle'ın gün sayısı DuckDB'de tam güne iniyor; aşamaların kendi sayısı da öyle). A yolunun genel olarak yanlış olduğu görüldü (ilk aşamayı atlayan nesne).
- **Geçmiş** (`spike/history/`): eşikler tutmadı. İlk görüntü 50.000 kayıtta 7,4 sn (eşik 2); sekiz hafta en iyi yolla (K: bir ifadede sekiz an) 4,6 sn (eşik 3). Süreyi ifade sayısı belirliyor. Sıradaki deneme: bütün sayılar tek ifadede.
- **Tek ifade** (`spike/single/`, eşikler `2380593`): bütün sayılar adımları paylaşan tek ifadede. Dört eşik tuttu: ilk görüntü 50.000 kayıtta 7,2 sn yerine 1,5 sn; sekiz hafta 1,9 sn. Sayılar aynı. Yalnız PostgreSQL'de ölçüldü; "bir sayıya bir ifade" kuralını değiştirir, sahibin onayını ister.
- **Geçişlerin sırası:** `fix/flow-transitions-order` (PR #43), önce başarısız olan iki testle; sıra tanımın sırası. Haftalık döküm düzeltilmiş kodda iki kez koşuldu: bayt bayt aynı.

**A2.1a, yerlerin yapımı (aynı gün; `feat/a2.1a-places`, PR #44, PR #43'ün üstünde).** Denemenin adımı derleyiciye girdi (`stage_entries`, `in_place`, `place_turns`, `entries`); `late` aşamanın sayısı olarak kaldı. `GET …/flows/{ad}/metrics?by=place`, `GET …/flows/{ad}` yerleri söyler; `flow check`, `certify`, `show` da. Yer söylemeyen tanımın özeti, dosyası ve ifadeleri bayt bayt aynı. Yapımın seçimleri: yerin adı hiçbir aşamanın adı olamaz (yeri olmayan aşama kendi adıyla yerdir); yalnız bugünü tutan akışta bir yerin iki aşamasında birden duran nesne yerde bir kez sayılır; eklenen adımların adını taşıyan tablo reddedilir.

Kendi girdimle doğruladım (`spike/places/verify_build.py`, `evidence/places-build-verified.txt`: 37 kontrolün 37'si): elle sayılar dört lehçede ve gerçek PostgreSQL'de; iki dünyada dört lehçede yapımın her yer sayısı denemenin adımının verdiğiyle aynı; HTTP üzerinden aşama görünümü `main`'in yanıtıyla aynı, `by=place` tedarikte 3, 2, 1, 4, 1.

Koşulmadı: MySQL ve Oracle entegrasyon testleri (Docker yok; Oracle testi bir akışın ifadelerinin gerçek Oracle ile ilk karşılaşması), son küçük düzeltmeden sonra bütün paket, kapsam eşiği: CI koşar.

**Yolda bulunan, `main`'de bugün de olan hata:** derleyicinin kendi adımlarından birinin adını taşıyan tablo (`visits`, `entries`, `dated`, `firsts`, `kept`, `still_in`, `stands_at`, `in_turn`) hata vermeden yanlış tutar veriyor (elle 1, okunan 2). Yeniden ürettim: `spike/places/step_name.py`, `evidence/table-named-as-step.txt`. Düzeltmesi kendi PR'ında, önce başarısız olan testle: `fix/flow-table-named-as-step`.

**Düzeltme (PR #45):** böyle bir tablo artık reddediliyor (21 adım adı; liste yazılan ifadelere iki yoldan bağlı); hiçbir ifade değişmedi. Yeniden üretme betiğim on bir adın on birini reddediyor. **Bedeli ve sahibin kararı:** `documents`, `visits`, `entries`, `moves`, `dates`, `totals`, `limits` olağan tablo adlarıdır ve çıkış yolu yok (akış görünümden okuyamıyor). Kimseyi reddetmeyen çare, adımlara hiçbir tablonun taşımayacağı adlar vermektir: her ifadenin metni değişir, hiçbir sayı değişmez; önce denenir. PR #44 ile ilişkisi: yerlerin üç adımı listeye eklenmeli (ikinci birleşende).

## 2026-12-23 — Faz A1T sonu: bütünün kontrolü (`docs/phase-a1t-report`)

Kural 12'nin dört parçası `main`, `e5bdc6e` üzerinde yapıldı; rapor `evidence/phase-a1t.md`, kanıt `evidence/phase-a1t/`.

- **Bulundu:** iki güvenlik açığı (konsoldan açılan maskelemenin sessizce kapanması: yeniden başlatmada ve komutlarda), bir orta güvenlik bulgusu (onaylayan kuralları görmüyordu), üç önemli, sekiz küçük bulgu, on not, üç tutarsızlık. İkisi bu fazdan eskiydi.
- **Kapandı:** altı PR, hepsi `main`'de: #35 (`equal` bölmesi), #36 (konsol ayarları bağdaşmazsa açılmama), #37 (onay kurallarını söyler), #38 (komutlar birleşik ayarlarla), #39 (`lines_name_one`), #40 (ön ayar dosyaları). Her birinde eşikler önce yazıldı, test önce başarısız oldu, PR açılmadan önce kendi girdimle yeniden koşuldu.
- **Kendi hatalarım:** #39'da ölçmeden yazdığım bir eşik (yanlış ucun durdurulması) yapımdan sonra ölçümle düzeltildi; #40'ın ilk yapımı Windows'ta olmayan çağrılara dayanıyordu; bütüne bakıştaki örnek kurulumumda maskeleme kuralı yanlış ada yazılmıştı (W2).
- **Sahibinin kararını bekleyen:** depo dosyası kaybolunca sunucunun dosyanın ayarlarıyla açılması; `kept` iken `order_holds`'un durdurması (A1T.1'i sıkılaştırdı); dashboards'ın maskelenen çağıranı çağıran bazında reddetmesi.

**Denenmedi:** gerçek SQL Server, Oracle, MySQL ve MariaDB üzerinde yeni cümleler; Windows; imaj (yalnız CI'da); onarımlardan sonra sunucunun bütün olarak yeniden kullanılması.

## 2026-12-23 — Ön ayar dosyaları, tanımlar ve saklanan akışlar sağlamlaştı (`fix/preset-files-hardening`)

Dayandığı deneme `spike/preset-files/` (bulgular P1–P7, eşikler), `evidence/preset-files-today.txt` ve `preset-files-trial.txt`. Kanıt: `evidence/preset-files-build.txt`.

**Ne yapıldı:** ön ayar dosyası en çok 64 kB okunuyor; takma ad, birleştirme anahtarı ve iki kez yazılmış anahtar reddediliyor (tanımda yalnız sonuncusu). Klasörde bitmeyen her bağ aynı cümleyi alıyor; yargılanan ne ise okunan o. Bir dosyanın getirdiği her şey o dosyanın reddi. Paketin klasörü okunamıyorsa hiçbir ön ayar çözülmüyor. Altı kuralı kendi yazan tanım, ön ayarı yokken de onaylanıyor. Derlenmiş cümleler tanımın tam özetiyle tutuluyor; 12 karakteri aynı başka bir tanım saklanan dosyanın yerine geçmiyor.

**Sıra:** önce testler. Eski kodda 49 testin 39'u düştü; geçen onu bugünkü davranışın kaldığını gösterir, değişiklik hakkında bir şey kanıtlamaz. Sonra yapım, sonra 17 körleme.

**Yazarken bulunanlar:**

- Denemenin yükleyicisi, başka bir eşlemeye birleştirilmiş eşlemeyi "iki kez yazılmış" sanabilirdi. Anahtarlara artık değer kurulmadan bakılıyor.
- Dışarıdan geçip klasöre dönen bağ (`../yol/../klasör/x.yaml`) `yol`un var olup olmadığını söylüyordu. Dışarıya artık hiç bakılmıyor.
- Paketin klasörü gerçekten listelenemeyince hata `OSError` değil "böyle paket yok" oluyor; eski kod dökümle biterdi.
- Bir körleme (dışarıya bakmak) ilk testte yakalanmadı: test dışarıya klasör koyuyordu, bağ koymuyordu. Test keskinleştirildi.
- Yarış testinin ilk hali aynı süreçte bir iş parçacığıydı ve 2000 listelemede yalnız 29 değişiklik yapabildi; şimdi ayrı süreç.
- `test_a_file_its_reader_may_not_open_is_told` okuma hatasını `Path.read_text`'e koyuyordu; dosya artık `os.open` ile açıldığı için hata oraya taşındı, beklenen sonuç aynı.

**`main` ile birleştikten sonra eklendi:** ilk hal Windows'ta olmayan çağrılara dayanıyordu ve orada firmanın her ön ayarını reddederdi. Artık çağrılar yoksa düz açma kullanılıyor; onda yalnız okuma sırasında dosyanın bağ ile değiştirilmesine karşı koruma yok. Boş paket klasörü P5'e girdi; saklanan dosyada iki kez yazılmış anahtar ve servis retlerinde ham yazılan akış adı düzeltildi. Yeni testlerin dokuzu önce düştü. Açma yolu ilk yazışta her `PresetFiles` kurulurken seçiliyordu; `os.open`'ı değiştiren iki eski test bunu gösterdi, artık modül yüklenirken seçiliyor.

**Hiçbir sayı değişmedi:** depodaki tanımların özetleri, dört lehçede 1064 sorgunun metni ve bütün ön ayarlar önceki kodla aynı.

**Denenmedi:** gerçek bir 12 karakter çakışması (testte özet kısaltıldı); gerçek ConfigMap; okunamayan paket klasörü (testte yerine geçen kuruldu); Linux dışında bir sistem (Windows yalnız çağrıları silinmiş bir süreçle taklit edildi); imaj.

## 2026-12-23 — A1T faz sonu: iki kaydı birden adlandıran satır durduruyor (`fix/line-names-several`)

Dayandığı deneme `spike/line-names-several/THRESHOLDS.md`, `evidence/line-names-several-trial.txt` (U1). Kanıt: `evidence/line-names-several-build.txt`. Dal `fix/equal-on-match`'in üstünde.

**Bulgu:** ara tablonun satırı siparişi numarasıyla adlandırıyor ve numarayı iki sipariş taşıyorsa her biri satırın bütün payını alıyordu (900'ün 1800'ü) ve hiçbir kontrol bir şey demiyordu.

**Ne yapıldı:** on dördüncü kontrol, `lines_name_one`. Sayılara dokunulmadı. Bir yolun `through` ile vardığı nesneyi satırlar anahtarı olmayan kolonlarla adlandırıyorsa, bir satırın sayılan kayıtlardan en çok kaçını adlandırdığı soruluyor; birden çoksa durduruyor, adıyla kabul edilebiliyor.

**Sıra:** önce testler (`520d10d`: 68 düştü), sonra kod (`48c1df8`). Dokuz körlemenin dokuzunda test düştü; ilk turda biri (yalnız ilk kolona bakmak) hiçbirini düşürmedi, teste iki sipariş eklendi.

**Verilen kararlar:**

- **`link_fans`'ın parçası değil, ayrı bir ad:** kabul adla veriliyor; birini kabul eden ötekini de kabul etmiş olmasın.
- **Soracak şey yoksa sonuç da yok**, günlüğü olmayan akışta `log_orphans`'ın olmaması gibi. İki dünyada durum bu.
- **Hiçbir yolun yürümediği bağ sorulmuyor.**

**Var olan testlerden değişenler:** "her kontrol dünyalarda soruluyor" diyen test artık bunu ayrı bir akışta arıyor; her kontrolü deneyen iki test, satırları numarayla adlandıran bir müşteri dünyasında koşuyor.

**Aynı gün düzeltildi** (el durumları `3c75b1a`, kod `e1167a2`): ilk yapım doğru sayıları iki yerde durduruyordu.

- Yolun **ayrıldığı** uç da soruluyordu. Y2 bunu istemişti, ama ölçülmemişti: iki ödeme bir numarayı paylaşınca her biri kendi tutarıyla gidiyor, 300'ün 300'ü veriliyor. Artık yalnız **varılan** uç soruluyor.
- **Sayılmayan** kayıt da sayılıyordu: iptal edilip aynı numarayla yeniden açılan sipariş, 900'ün 900'ü doğru verilirken durduruyordu. Artık yalnız sayılanlar.
- Ölçüm betiğinin siparişleri "sayılır" demiyordu; düzeltmeden sonra kontrol 0 deyince görüldü, betik düzeltilip yeniden ölçüldü.

**Denenmedi:** MySQL, SQL Server ve Oracle'ın kendileri; imaj.

## 2026-12-23 — Komutlar konsolun ayarlarıyla çalışır (`fix/commands-use-console-settings`)

Dayandığı eşikler `spike/commands-settings/THRESHOLDS.md`. Kanıt: `evidence/commands-settings-build.txt`.

**Kusur:** maskeleme yalnız konsoldan açıkken `truejoin serve --transport stdio` maskeli kolonu ham veriyor, `truejoin pilot` "nothing masked" diyordu: ikisi de kabı kurduktan sonra dosyanın ayarlarını okuyordu.

**Ne yapıldı:** bir komut ayarını `container.settings`'ten alıyor; dosyayı yükleyen tek yer `cli/loading.py`, onu kimin çağırdığını bir test sayıyor. `config show` sunucunun çalışacağı ayarları basıp hangisinin konsoldan geldiğini söylüyor; `config validate` kuralları birleşiğe uyguluyor. Geçersiz bir dosyanın hatası artık içindeki değeri göstermiyor.

**Sıra:** önce testler; eski kodda 16 düştü, 31 geçti. Sonra yapım, sonra altı körleme: hepsinde en az bir test düştü.

**Taramada görülen:** kusur yalnız `cli/main.py`'deydi (on yer). Katalog komutlarının örnek ve model ayarları zaten birleşikten okunuyordu.

**Açık kaldı:** açık bir stdio oturumu konsoldaki değişikliği görmez, yeniden başlatılır (belgede). Deponun dosyası kaybolursa ya da tutulan bir yol yeni sürümde yoksa sunucu sessizce daha azıyla açılır (denendi, bilerek bırakıldı).

**Denenmedi:** imaj ve duman testi, gerçek motorlar, gerçek bir stdio istemcisi.

## 2026-12-23 — Onaylayan, hangi kurallarla onayladığını görür (`fix/certify-says-its-rules`)

A1T'nin faz sonu güvenlik denetiminin bulgusu. Dayandığı deneme `spike/certify-rules/`, `evidence/certify-rules-trial.txt`; karar M1 ve M2. Kanıt: `evidence/certify-rules-build.txt`.

**Bulgu:** ön ayar, `flow check` ile `flow certify` arasında değişirse onaylayan görmediği kuralları onaylıyordu. `backdated: kept` iken `order_holds` hiçbir şeyi durdurmadığından, ön ayar klasörüne yazabilen biri adıyla kabul edilmesi gereken tek durdurmayı kaldırabiliyordu. Onayın kaydı kuralları da payları da söylemiyordu.

**Ne yapıldı:** `flow certify` bir şey saklamadan önce altı kuralı kaynaklarıyla ve aynı addaki onaylı akıştan farkını yazıyor. `order_holds`, `kept` iken de paylara göre derecelendiriliyor; yalnız cümlesi başka. Onayın neyle geçtiği (ön ayarın adı, varsayılan olmayan kurallar, paylar) akışın yanında `passed_by` altında duruyor, denetim olayında ve `flow show`'da görünüyor. Pay olarak `true` / `false` reddediliyor.

**Sıra:** önce iki test, eski kodda ikisi de düştü; sonra yapım, sonra dokuz körleme: hepsinde en az bir test düştü.

**Verilen kararlar:**

- **Ön ayarlar onayda bir kez okunuyor**: komut, yazdığı çözülmüş akışı onaya veriyor. Yeniden okunsaydı yazılan ile onaylanan yine ayrılabilirdi; her okunuşta değişen bir ön ayarla sınandı.
- **Paylar varsayılan olsa da akışın yanına yazılıyor**: yoksa "varsayılandı" ile "tutulmamış" ayrılamazdı. Eski akışta "not kept" deniyor.
- **M2, A1T.1'de yapılanı sıkılaştırır:** bir aşamaya girişlerinin yarısı ya da fazlası daha ileri bir aşamadan sonra gelen `kept` tanımı artık `--accept order_holds` istiyor. Onaylı akışlar onaylı kalıyor.

**Açık kalan:** konsolda önceden `true` diye saklanmış bir pay artık dosyaya uymayan ayar sayılır; ne olacağı `bootstrap.py`'deki ayrı düzeltmenin işi.

## 2026-12-23 — Konsolun ayarları dosyayla bağdaşmayınca (`fix/console-settings-fail-closed`)

Dayandığı deneme `spike/settings-fallback/` (F1), `evidence/settings-fallback-trial.txt`. Kanıt: `evidence/settings-fallback-build.txt`.

**Kusur:** birleşim geçerli değilse sunucu bir günlük satırı yazıp yalnız dosyanın ayarlarıyla açılıyordu; konsolda açılmış maskeleme düşüyor, maskeli kolon ham okunuyordu.

**Ne yapıldı:** `build_container` artık açılmıyor; bağdaşmayan ayarları adıyla, nedenini ve dönüş yolunu söylüyor (dosyaya yazılan yol kilitlenir, dosya karar verir). Adları `SettingsMisfitError` buluyor; sunucu, `config validate` ve bütün komutlar aynı kodu kullanıyor. `truejoin serve` bunu sunucuyu başlatmadan söylüyor: tek satır, çıkış 1.

**Sıra:** önce testler; eski kodda 148 düştü, 35 geçti. Sonra yapım, sonra sekiz körleme: hepsinde en az bir test düştü.

**Yazarken bulunanlar:**

- Çalışan sunucu da aynı yoldan düşüyordu: ayar değişikliği ya da yoklama yeniden kurarken dosyanın ayarlarına geçiyordu. Artık eski kuşak sürüyor.
- pydantic'in kendi hata metni girdiyi alıntılıyor (D2'de `hash_secret` alanıyla maskeleme bloğu); dökümde bir gizli değer görünebilirdi. Ret, o hatayı taşımadan yükseltiliyor.
- Başka anahtarla yazılmış depoya `config validate` "valid" diyordu; artık söylüyor.
- Olmayan bir gizli dosya 26 komutta Python dökümü basıyordu; hepsinde tek satır.

**Açık kaldı:** `serve --transport stdio` ve `pilot`, çağıranın maskesini birleşimden değil dosyadan kuruyor: yalnız konsolda açılmış maskeleme orada uygulanmıyor (denendi, kanıt dosyasında). Bu dalın dışında, ayrı onarım ister.

**Denenmedi:** imaj ve duman testi (Docker yok), gerçek motorlar, çok işçili sunucu, tarayıcıda konsol.

## 2026-12-23 — A1T faz sonu: `equal` eşleştirme bağında bölüyor (`fix/equal-on-match`)

Dayandığı deneme `spike/equal-match/THRESHOLDS.md`, `evidence/equal-match-trial.txt` (G1). Kanıt: `evidence/equal-match-build.txt`.

**Bulgu:** ödeme siparişi bir numarayla adlandırıyor ve numarayı üç sipariş taşıyorsa, `shared: equal` diyen akış ödemeyi bölmüyor, üçüne de bütününü yazıyordu (950'nin 2750'si); uyarı da `info`'ya düşmüştü. İkincisi: birkaç kolonlu anahtarın bir yanı boş satırlar tek pay olacakken her farklı yarım anahtar ayrı pay oluyordu.

**Ne yapıldı:** `equal` iken belge, kendisinin adlandırdığı farklı kayıtlara eşit bölünüyor; yarım anahtarlı satırlar birlikte tek pay. `by_line` değişmedi: bölünmüyor, `link_fans` uyarıyor.

**Sıra:** önce testler (`0d0e73d`: 28 düştü, 20 geçti), sonra kod (`50b8242`). Sekiz körlemenin sekizinde en az bir test düştü; ilk turda biri (aynı kolonu adlandıran iki kolon) hiçbir testi düşürmedi, testin verisi düzeltildi.

**Onaylı akışlar:** `equal` diyen ve böyle bir bağı ya da yarım anahtarı olanların tutarları yeniden onaysız değişir (özet aynı). Paketteki `services` ön ayarı `equal` diyor. Ötekilerin 7.380 cümlesi `main`'dekiyle bayt bayt aynı.

**Yazarken bulunanlar:**

- Denemenin adayı iki yollu belgede yolların sayısını da değiştiriyordu (`_leaves`) ve `routes_reach`'e başka şey söyletiyordu; deneme bunu sormamıştı. Yapımda ikisi de `by_line`'daki gibi.
- Aday `link_fans`'ı varılan tablodan sayıyordu: hiçbir ödemenin adlandırmadığı bir numara da "çok kayda gidiyor" görünürdü. Belgelerin adlandırdığı sayılıyor.

**Açık, bu dalda düzeltilmedi (sonraki dalda kapandı):** `through.to` tekil olmayan bir kolonu adlandırınca her kayıt satırın bütün payını alıyor (900'ün 1800'ü), `equal` ve `by_line` aynı; `link_fans` "en çok 1" diyor, `nobodys` de geçiyor (`spike/equal-match/not_unique.py`). Kılavuza uyarı kondu.

**Denenmedi:** MySQL, SQL Server ve Oracle'ın kendileri (metinlerini DuckDB okudu); imaj.

## 2026-12-23 — A1T.2: ön ayarlar, denetim eşikleri, kaynak (`feat/a1t.2-presets`)

Dayandığı deneme `ANALIZ.md` §5.11, `spike/presets/`, `evidence/presets-trial.txt`; denemenin dosyalarına dokunulmadı. Kanıt: `evidence/presets-build.txt`.

**Ne yapıldı:** ön ayar dosyaları iki kaynaktan okunuyor (pakette `production`, `retail`, `services`; firmanınki `settings.flows.presets_path`). Her kuralın kaynağı onayda akışın yanında saklanıyor; `flow check`, `flow show` ve `GET /flows/{ad}` (`counted_by`) gösteriyor. `truejoin flow presets` kullanılabilenleri ve reddedilen dosyaları nedeniyle listeliyor. Eşikler `settings.flows.checks.warn_share` ve `stop_share`.

**Sıra:** önce testler. Eski kodda 149 düştü; yeni testlerden beşi geçti (yalnız deneme dosyalarını okuyan üçü ve kodun zaten verdiği iki sonuç; değişiklik hakkında bir şey kanıtlamaz). Sonra yapım, sonra 24 körleme: hepsinde en az bir test düştü (tablo kanıt dosyasında).

**Verilen kararlar:**

- **Ön ayarlar her denetimde ve onayda yeniden okunuyor**, hiçbir şey akılda tutulmuyor: firma dosyayı düzeltince sonraki `flow check` onu görüyor. Sayı okunurken klasöre hiç bakılmıyor. 500 dosyada liste 115 ms, onay 598 ms yerine 721 ms.
- **Kaynaklar akışın içinde değil, yanında** (saklanan dosyada `rules_from`). İçinde olsaydı bir tanım kendine kaynak uydurabilirdi; önceki sürüm de saklanan dosyayı tanımadığı anahtar yüzünden atlardı. Önceki sürümle okundu: onaylı görüyor.
- **Eskiden onaylanmış akışta kaynak tahmin edilmiyor**: `not kept` / `null`. Hiç kural yazmayan akışta hepsi zaten varsayılan.
- **Klasörün dışına çıkan bağ izlenmiyor, içinde kalan izleniyor.** Bütün bağları reddetmek, Kubernetes'in ConfigMap'i bağladığı düzende her dosyayı reddederdi.
- **Büyük harfli dosya adı ad değildir** ve küçük harflisinin yerine geçmez. Büyük-küçük ayırmayan dosya sistemi yalnız düşünüldü, denenmedi.
- **Eşikler ad yazılarak onaylanan ayarlardan**: yükseltilince yanlış sıralı bir tanım sessizce onaylanabilir. Konsolun "veriyi açığa çıkarabilir" sözü bunlar için doğru değildi; "ya da bir kontrolü zayıflatabilir" eklendi, kılavuzda da.

**Yazarken bulunanlar:**

- Halka kusuru kapandı: halkadaki her dosyaya halkada olduğu, ona dayananlara da halkaya çıktıkları söyleniyor.
- Reddetme sözü dosyadaki değeri olduğu gibi yazıyordu: iç içe on liste on satırlık dosyadan bitmeyen bir metin üretirdi. Değer artık kısaltılıyor, iç içe olan yazılmıyor.
- Dört kontrolden üçüne eşik geçirilmese hiçbir test düşmezdi: el dosyası yalnız `order_holds`'u dünyada soruyor. Dördünü de soran test eklendi.
- "Checks" sözcüğünün Türkçesi dashboard ekranında "Kontroller"; ayar grubu için başka bir çeviri o ekranı da değiştiriyordu. Aynısı kullanıldı.
- Boş `presets_path`, sürecin durduğu klasörü listelerdi; "yok" sayılıyor.

**Denenmedi:** imajın kendisi (Docker yok; duman testi 34 kontrol, CI'da koşacak); konsolun ayar sayfası tarayıcıda; büyük-küçük ayırmayan dosya sistemi; gerçek ConfigMap (bağ düzeni elle kuruldu). Üç ön ayarın değerleri ölçülmedi: başlangıç noktasıdır, sahibinindir.

## 2026-12-23 — A1T.1: ayarlanabilen sayma kuralları (`feat/a1t.1-flow-rules`)

Dayandığı deneme `ANALIZ.md` §5.11, `spike/tuning/`, `evidence/tuning-trial.txt`. Sahibin onayladığı altı ayar tanımın `rules` bloğunda; varsayılan olmayanlar özetin içinde. `preset` bir ad: onayda çözülmüş altı kural saklanan akışa yazılır, ad özetin dışında kalır. Ön ayarların nereden geleceği A1T.2'nin: port var (`ports/flow_presets.py`), bağlı bir kaynağı yok, ön ayar adı veren tanım sözle reddediliyor.

**Sıra:** aynı kayda iki ayarın dokunduğu durumlar elle çıkarılıp tek başına commit edildi (`686c9fd`, `spike/tuning/together.yaml`), sonra testler, sonra kod. Hepsi ilk koşuda tuttu; dosyaya sonra dokunulmadı. Testler eski kodda: 485 düştü, 4 hata, 19 geçti (varsayılan sayılar, özetler ve modelin zaten başka nedenle reddettikleri; değişiklik hakkında bir şey kanıtlamaz).

| Ayar | Değişen adım | Kör edilince düşen test |
|---|---|---|
| `entry` | `firsts`: `MIN` yerine `MAX` | 42 |
| `backdated` | `kept`: hiçbir şey düşmez | 24 |
| `days` | `moves`: iki uç da kendi gününe iner | 37 |
| `due_day` | `limits`'ten sonra yeni adım, `deadlines` | 25 |
| `grace_days` | aynı `deadlines` | 63 |
| `shared` | `documents`: satır değil, gidilen farklı kayıt sayılır | 33 |

Varsayılanın SQL'i değişmedi: 372 sorgu, dört lehçe, önceki kodla bayt bayt aynı. Sorgu sayısı da aynı. Büyütülmüş durumda (50.000 kayıt) hiçbir değer varsayılanın iki katını geçmedi; `kept` daha ucuz (PostgreSQL'de 0,76). Ham çıktı: `evidence/tuning-build.txt`.

**Elle çıkarırken ve yazarken bulunanlar:**

- **`entry: last` geçmişi değiştirir.** Temmuzda gelen ikinci sevkiyat, haziranın sayılarından teslimi siler. İlk belgede bu olmuyordu. Kılavuzda yazıyor.
- **Son belge ileri bir aşamadan sonraysa aşama bütünüyle düşer** (`dropped`); ilk belge yerine geçmez. `kept` ile sipariş `paid`'de değil `shipped`'de durur.
- **Vade tarihinin anlamı en erkeni seçilmeden önce verilir.** 3 Haziran (saatsiz) ile 3 Haziran 10:00 yan yana gelince sonuç buna bağlı. Tolerans için sıra fark etmez: her tarihi aynı kadar kaydırır.
- **"Vade yok" diye 9999-12-31 yazan sistemler:** bir gün eklemek MySQL'de boş, T-SQL ve Oracle'da hata verir. Günün sonu tek toplamayla yazıldı, 9999 yılına tolerans eklenmiyor. Gerçek motorda denenmedi.
- **`shared: equal` her adımda böler**, yolun sonundaki siparişler arasında değil. `match` bağında satırların kendisi kayıttır: üretim, siparişlere değil hareketlere eşit bölünür.
- **`order_holds`, `kept` altında** hiçbir şeyi durdurmuyor, ama geriye giden girişi yine sayıp söylüyor (bilgi). `link_fans`, `equal` diyen tanıma "pay yok" uyarısı vermiyor.

**Denenmedi:** MySQL, SQL Server ve Oracle'da gerçek koşu (metinleri DuckDB okudu); saat dilimi taşıyan kolonda takvim günü; aşama başına birden çok belgesi olan büyük veride `entry: last`'ın süresi.

## 2026-12-23 — A1T.0: ince ayar denemesi (`trial/tuning`)

Kod yok; deneme ve plan. Eşikler, el sayıları ve üç ön ayar önce işlendi (`0952d4b`), deneme sonra yazıldı.

**Nasıl:** her değer, ürünün derlediği sorgunun tek bir adımı değiştirilerek kuruldu (`firsts`, `kept`, `entries`, `moves`, `limits`, `documents`); varsayılandan farklı çıkan sayıların kümesi elle yazılanla birebir karşılaştırıldı. Dünyaların tutmadığı üç durum için dünyaya tek satır eklendi ya da değiştirildi ve o satırla varsayılanın ne verdiği de elle yazıldı.

**Sonuç:** yedi ayarın on iki değeri iki dünyada tuttu; biçim (kapalı kümeler, çözüm sırası, özet) tuttu; üç ön ayar değerleri bir arada tuttu. İlk koşu iki yerde durdu, ikisi de denemenin hatası (PostgreSQL sorgusunda `timed` adımı yok; bir yazım hatası); çıktısı duruyor.

**Sahibine giden:** ilk sürümün ayar listesi (🛑); 2026-12-23'te öneriyi olduğu gibi onayladı. Öneri ve gerekçe `ANALIZ.md` §5.11'de: altı ayar içeride; `shared = undivided` ve `re_entry = counted` dışarıda.

**Denenmedi:** aynı kayda iki ayarın birden dokunması; T-SQL ve Oracle metinleri, gerçek motorlar; iş günü; son belgenin ileri bir aşamadan sonraya düşmesi.

## 2026-12-23 — Maske, yalnız okuduğu kolon maskeli olan akışı kapatır (`fix/flows-under-masking`)

Dayandığı deneme `ANALIZ.md` §5.10 "Maskeleme ve akışlar", `spike/masking/`, `evidence/masking-trial.txt`; kodu alınmadı. R2 yapıldı: maskelenen çağıran, akışın okuduğu kolonlardan biri **onun rolleri için** maskeliyse o akıştan reddedilir, değilse sunulur. Karar her istekte, çalışan sürecin o anki etiketleriyle verilir (`runtime.maskings`; kopya tutulmaz). Satır kuralı olan yine her akıştan reddedilir. Sayı, SQL, tanımın biçimi, özet ve depo aynı.

| Çağıran × akış (gerçek uygulama; liste, bakış, sayılar) | Önce | Sonra |
|---|---|---|
| `okur` × `supply-chain` (tutarlı) | 403 | 403, listede de yok |
| `okur` × ölçüsüz, `work-orders` | 403 | 200 |
| `finans` × üçü | 403 | 200 |
| `denetci` (muaf) × üçü | 200 | 200 |
| maskeleme açık, akışların okumadığı bir kolon etiketli: yönetici ve düz `read` anahtarı (S1) | 403 | 200 |
| maskelenen çağıran, etiketi olmayan veritabanı | 403 | 403 |

Ham çıktılar: `evidence/masking-build.txt`.

**Sıra:** testler önce yazıldı ve eski kodla koşuldu: `tests/flows/test_masking.py`'nin o günkü 40 testinin 18'i düştü. Geçen 22'si değişiklik hakkında bir şey kanıtlamaz: eski kural da reddettiği için geçen ret testleri, muaf rol, satır kuralları, onaylayana bir şey denmeyen durumlar ve `touched` testi. Sonra yazıldı, kurallar tek tek kör edildi:

| Kör edilen | Düşen (`test_masking.py`, sonda 43 test) |
|---|---|
| ret yine çağıran bazlı | 17 |
| maskeye bakılmıyor | 14 |
| etiketsiz veritabanında maskelenecek şey yok sayılıyor | 6 |
| etiketsizlik yalnız akış yargılanırken soruluyor, listenin başında değil | 1 |
| veritabanlarının eşlemesi açılışta kopyalanıyor | 2 |
| etiketler de kopyalanıyor | 3 |
| liste süzülmüyor | 12 |
| etiketin harf büyüklüğü korunuyor | 4 (biri `domain/test_masking.py`) |
| akışın harf büyüklüğü korunuyor | 1 (`domain/test_masking.py`) |
| maske reddi denetim izine yazılmıyor | 1 |
| satır kuralına bakılmıyor | 2 |
| yargılandıktan sonra adıyla yeniden bakılıyor | 1 |
| onaylayana söylenmiyor | 2 |

İlk ikisi 40 testle koşuldu.

"Harf büyüklüğü" ilk körlemede hiçbir testi düşürmedi: testler yalnız etiketi büyük harfle yazıyordu, akışı değil. Akışın adları büyük harfli olan durum (Oracle'ın bildirdiği gibi) eklendi.

**Yazarken bulunanlar:**

- **Yargılanan ile okunan aynı tanım olmalı.** Rota önce "bu akış ne okuyor" deyip sonra adıyla okutsaydı, arada o adla onaylanan başka bir tanımın sayıları yargılanmadan verilirdi. Karar servise işlev olarak veriliyor (`may_read`); servis elindeki tanımı yargılayıp onu okuyor. Testi var.
- **Ret, pencerenin hatasından önce gelir.** Ters ya da farklı saat dilimli pencere maskelenen çağırana 422 veriyordu.
- **`touched` gerçekten hepsi mi:** iki dünyanın akışları, listede olmayan bütün kolonlar silinmiş tablolarda koşuldu; bütün sayılar aynı.
- **Geçişlerin sırası belirsiz.** `transitions` listesi kaynağın döndürdüğü sırada geliyor ve iki okuma arasında değişebiliyor; sayılar aynı. Bu dalda değiştirilmedi.

**Listenin bedeli** (`spike/masking/list_cost.py`, `evidence/masking-list-cost.txt`; DuckDB, akışların yarısı tutarı okuyor):

| Saklanan akış | Muaf: ilk liste; sonrakiler | Maskelenen: ilk liste; sonrakiler | Yalnız yargılama (1; 1000 etiketli tablo) |
|---|---|---|---|
| 1 | 182 ms; 39 ms | 483 ms; 21 ms | 0,1; 0,2 ms |
| 20 | 5,4 sn; 0,60 sn | 5,3 sn; 0,44 sn | 1,6; 3,0 ms |
| 100 | 25,4 sn; 2,5 sn | 20,4 sn; 2,2 sn | 5,8; 10,6 ms |

Bedel yargılama değil, akışların ilk kez yazılması ve kaynağın kataloğuna bakılması; ikisi de önceden vardı. Maskelenen çağıranın listesi çoğunlukla daha ucuz, çünkü kapalı akış kaynağa sorulmuyor. Yazma iş parçacığında (testi var). 100 akışta ilk listenin 20 saniyeyi geçmesi bu dalın işi değil ama bilinmeli.

**Seçilen varsayılanlar** (sahibin onayına açık):

- Onaylı kataloğu olup hiçbir kolonu etiketlemeyen veritabanı da "etiketsiz" sayılır: maskelenen çağırana kapalı. Tablo rotaları ile `/olap` arasındaki var olan ayrımda `/olap`'ın yolu.
- Adlar harf büyüklüğüne bakılmadan karşılaştırılır; yalnız harf büyüklüğü farklı iki kolondan biri maskeliyse ikisi de maskeli sayılır (kapalı düşer).
- Kapalı akış adıyla sorulunca 404 değil 403: var olduğu öğrenilir, hangi kolonun kapattığı öğrenilmez.
- Onaylayana söylenen, on üç kontrolden biri değil, ayrı bir satır. Kontroller kaynağa sorulan toplamlardır, `--accept` ile kabul edilir ve onaya yazılır; bu ise kimin okuyacağıyla ilgili, bir şeyi durdurmaz ve yarın değişebilir.

**Duman testi:** `payments` maskeli kolon okumuyor (`islemler.islem_id`, `durum`; etiketli tek kolon `musteriler.tc_kimlik`), yönetici artık onu alıyor. Koşulunda `tc_kimlik` okuyan küçük bir akış eklendi (`customers`): yöneticiye kapalı, `dpo`'ya açık. 30 kontrol 33 oldu. İmajla **koşulmadı** (Docker yok). Aynı betik kaynaktan çalışan sunucuya ve PostgreSQL 16'ya karşı koştu: 33'ün 32'si geçti, kalan biri kabın kendisini soruyor (kök olmayan kullanıcı, salt okunur dosya sistemi).

**Denenmedi:** imajın duman testi; gerçek MySQL, SQL Server ve Oracle (kural SQL üretmiyor); dashboards (çağıran bazlı reddi duruyor, ayrı karar); üzerinde etiket olmayan bir görünümden (view) maskeli kolonu okuyan akış: tablo rotalarındaki gibi, görünümün kendi etiketi yoksa maskeli sayılmaz.

## 2026-12-23 — Faz A1 sonu: bütünün kontrolü (`docs/phase-a1-report`)

Kural 12'nin ilk uygulanışı. Rapor `evidence/phase-a1.md`; inceleyicilerin bulguları, betikleri ve konsol görüntüleri `evidence/phase-a1/` altında.

**Ne bulundu:** bir yüksek güvenlik bulgusu (izinli listenin atlatılması, onaylanan ifadeyle keyfi SQL; dashboards profillerinde akışlardan eski), iki önemli (aynı güne düşen aşamalar; takılan kaynağın okuma yerlerini tutması), altı küçük bulgu, üç not ve bütüne bakışta üç tutarsızlık. Hiçbiri testlerde görünmüyordu: 5426 test geçiyordu.

**Ne kapattı:** PR #27 (servis), #28 (izinli liste), #29 (sayma kuralları). Üçünde de sıra aynıydı: eşik, deneme, düşen test, onarım, kuralın kör edilmesi. Güvenlik onarımında yalnız geri okumak eşikleri tutmadı ve öyle yazıldı; aynı-gün kuralında beş yoldan biri on durumun onunu verdi.

**Kuralın kendisi için öğrenilenler:**

- İnceleyen ve denetleyen yazmamış olmalı; ikisi de yazarın testlerinin tutturduğu şeyi değil, tutturmadığını aradı (aynı gün, sessiz bağlantı, tırnaklı işlenen).
- Açık depoda güvenlik bulgusunun ayrıntısı onarımdan sonra yazılır: rapor bu yüzden üç onarımın ardından geldi.
- Onarımlar birbirine dokunuyor (ikisi de üreticide): sıra önce güvenlik, sonra kural oldu; günlük dosyası her birleşmede çakıştı ve elle birleştirildi.
- Bu ortamda imaj kurulamıyor; `make smoke` ve `make demo-check` için CI koşusu sayıldı ve rapor koşunun adını veriyor.

**Açık kalan:** S1 (maskeleme açıkken akışların herkese kapalı olması) sahibin kararı; seçenekler denenip getirilecek. Bırakılanlar raporun 6. bölümünde, kontrol edilmeyenler 7. bölümünde.

## 2026-12-22 — Aynı güne düşen aşamalar ve değişmeyen günlük satırı (`fix/flow-same-day`)

Dayandığı deneme `ANALIZ.md` §5.4, `spike/sameday/`, `evidence/sameday-trial.txt`; kodu alınmadı. Kural 3 ve 4 değişti, kural 5 eklendi. Tanımın biçimi, özeti ve depo biçimi aynı: önceki sürümün sakladığı bir dosya (`tests/flows/fixtures/kept/`) olduğu gibi okunuyor, parmak izi tam tutuyor, sayıları yeni kuralla geliyor.

| Koşu | Önce | Sonra |
|---|---|---|
| Elle çıkarılan on durum, üreticiden, dört lehçe (DuckDB'de okunarak) | 5 | 10 |
| Aynısı gerçek PostgreSQL 16'da | düştü | 10'un 10'u |
| İki dünyanın `expected.yaml` sayıları | hepsi | hepsi, hiçbiri değişmeden |
| `s1`: konduğu gün gönderilen sipariş, `placed` girişi | 2 | 5; geçiş 0 gün; `order_holds` durdurmuyor |
| `s7`: sipariş, fatura, ödeme bir günde | `quoted > paid` 1, `invoiced` girişi 0 | o geçiş yok, `ordered` 2, `invoiced` 1 |
| `s6`: her kayıtta satır yazan günlük, `waiting` girişi | 4; `waiting > waiting` 2 | 2; o geçiş yok; bekleme 3 gün |

Ham çıktılar: `evidence/sameday-build.txt`.

**Sıra:** testler önce yazıldı ve eski kodla koşuldu: yeni dosyanın 89 testinin 59'u, gerçek PostgreSQL'in üç yeni testinin üçü düştü. Eski kodda da geçen 30'u bir şey kanıtlamaz; çoğu elle çıkarılan durumlardan eski yolun da doğru saydığı beşi (dört lehçede 20), kalanı sınırları tutan testler. Sonra yazıldı. Kurallar tek tek kör edildi:

| Kör edilen | Düşen |
|---|---|
| kural 3 yine "aynı anda ya da önce" | 37 |
| kural 4 yine yalnız an, sonra tanımın sırası | 34 |
| kural 5 yok | 25 |
| geç kalma ve saat kayması, girişin durduğu andan okunur | 3 |
| gün, aynı aşamanın o günkü saatinden sonra durur | 12 |
| aynı anda duranlardan saatliler önce, günler sonra | 13 |

Son ikisi yalnız `test_same_day.py` ile koşuldu; ötekiler akış testleriyle (rota ve bekleme testleri dışında).

**Değişen eski test:** `test_rule_3_a_date_only_moves_an_object_forward`. "Tam teslim alındığı anda onaylandıysa sonraki aşamanındır" (3) diyordu; artık "hangisinin önce olduğu söylenmiyor, onaylandı" (4) ve bir saat sonrası için 3 diyor.

**Yazarken bulunanlar:**

- **Denemenin SQL'i kuralın yazılışından bir yerde ayrılıyor.** Aynı saniyede açılıp kaybedilen, o gün teklif verilen nesnede deneme teklifi kayıptan sonraya koyuyor; kural "açık"tan hemen sonraya diyor. On durumda böylesi yok. Kural yapıldı, testi var.
- **Girişin iki anı oldu.** Gün, kendinden önceki saatin yanında durunca, 10:00'da durmuş bir ödeme aynı günkü vadeye (gece yarısı) göre geç çıkardı. Geç kalma ve `clock_shift` artık kolonun söylediği andan (`written`) okunuyor; pencere, stok ve gün sayısı durduğu yerden (`entered`).
- **İlk yazılışı yavaştı.** Günün yeri, adımın kendisiyle birleştirilmesiyle bulunuyordu: sayılar doğru, ama 50.000 kayıtta DuckDB her sayıya bir dakika harcadı. İki dünyada görünmüyordu. Pencere fonksiyonuna çevrildi.
- **Oracle'da `TRUNC(d, 'DAY')` haftanın başıdır.** `TRUNC(d)` yazıldı.
- **Değişmeyen satır, araya tarihli bir aşama girince nesneyi hâlâ geri alıyor** (açık, teklif, yine "açık" satırı). Kural 5 yalnız nesnenin durduğu aşamaya bakıyor. Günlüğe konan bir koşul (`old IS NULL OR old <> new`) kapatıyor; test ve belge bunu söylüyor. Kural uydurulmadı; sahibin kararına açık.

**Ölçü** (aynı makine, arka arkaya; `spike/sameday/measure.py`; süreler üçte bir oynuyor):

| | Önce | Sonra |
|---|---|---|
| Sorgu sayısı, ölçüler + kontroller: tedarik; müşteri | 8 + 11; 11 + 16 | aynı |
| Ölçülerin yazılması: tedarik; müşteri | 174 ms; 188 ms | 134 ms; 231 ms (fark gürültünün içinde) |
| Bütün ölçüler, DuckDB: tedarik; müşteri | 128 ms; 290 ms | 127 ms; 257 ms |
| Bütün ölçüler, PostgreSQL 16: tedarik; müşteri (çevrilerek) | 7,6 ms; 8,9 ms | 5,1 ms; 9,9 ms |
| 50.000 kayıt, 150.000 günlük satırı, yedi ölçü ve `order_holds`: DuckDB | 0,62 sn | 1,56 sn |
| Aynısı, PostgreSQL 16 | 4,0 sn | 7,8 sn |

İki dünya küçük: orada fark görünmüyor. Büyük veride ölçü başına iki kat kadar.

**Seçilen varsayılanlar** (sahibin onayına açık):

- Bir saatten sonra duran günün anı o saattir: aralarında 0 gün. Günden o günün bir saatine geçiş günün başından sayılır (15:00: 0,63 gün); tarih daha çoğunu söylemiyor.
- Tam gece yarısı atılmış günlük satırı da gün sayılır. Gece yarısı kaybedilip o gün 10:00'da açılan nesne kaybedilmiş görünür. Satırlarını gece yarısıyla damgalayan bir iş varsa bu her seferinde olur.

**Denenmedi:** ifadeler gerçek MySQL, SQL Server ve Oracle'da (metinleri DuckDB'de okundu; Oracle'ın `TRUNC`'ı DuckDB'ye makroyla verildi). Saat dilimi taşıyan kolon: PostgreSQL'de yalnız dönüştürme denendi, UTC gece yarısı İstanbul oturumunda 03:00 oluyor, yani gün sayılmıyor. 50.000'den büyük veri. Gerçek bir müşterinin verisi.

## 2026-12-22 — İzinli listenin atlatılması kapandı (`fix/allow-list-reread`)

Dayandığı deneme `spike/allowlist/` (eşikler denemeden önce), sonucu `evidence/allowlist-trial.txt`; kodu alınmadı. İzinli liste ağaca bakıyordu, veritabanına giden ise ağaçtan yazılan metin. Artık yargılanan, yazılanın kendisi: kabul edilen ifade yazılır, yeniden okunur, yeniden yargılanır. Dashboards profilleri de aynı denetimden geçer; açık orada akışlardan eskiydi.

| Ölçü | Önce | Sonra |
|---|---|---|
| Kırk girdi × dört lehçe (160): işaret ham çıkan | 23 | 0 |
| Yazarken bulunan üç girdi × dört lehçe (12): ham çıkan | 3 | 0 |
| Çalışan saldırı: akışın 5 yeri × 4 lehçe × 2 derleyici | 40 kabul | 40 ret |
| Çalışan saldırı: profilin yerleri (rol, koşul, ek kolon) × 4 lehçe | 12 kabul | 12 ret |
| Gerçek PostgreSQL 16, `flow check` ve `certify`: kaçırılan metindeki dizi (`nextval`) | oynadı | oynamadı |
| Bugüne dek kabul edilen 338 ifade | 338 | 338, yazılan metin aynı |

**Sıra:** testler önce yazıldı, eski kodla koşuldu ve düştü (gerçek PostgreSQL'de dizi gerçekten oynadı). Sonra her kural ve ağ tek tek kör edildi; her birinde en az bir test düştü.

**İkinci ağ:** akışın her bitmiş sorgusu ve profilin veri kümesi bir kez geri okunur; tanımın kendi tablolarından (ve sorgunun kendi adımlarından) başkasını okuyan verilmez. `:from` ad olarak okunamadığı için sorgu, geçidin kendi bağlayıcısından (`bind_named_params`) geçirilip sürücünün gördüğü yer tutucuyla okunur; adını söylemediği bir değer varsa reddedilir.

**Yazarken bulunanlar** (üçü de kapandı, girdisi testte):

- T-SQL'de `DATETRUNC('...', d)`: düz yazı olan birim tırnaksız yazılıyordu. Kırk girdide yalnız `DATE_TRUNC` vardı.
- Oracle'da türün boyundan sonraki sözcük (`VARCHAR2(10 "...")`) ham çıkıyordu; denemenin G3'ü yalnız boyun kendisine bakıyor, bunu yeniden okuma yakalıyor.
- Tırnaksız bir adın içinde denetim karakteri: ayrıştırıcı tek ad sayıyor, bir motor boşluk sayabilir. Şema verilince "böyle kolon yok" diye zaten düşüyordu. **Gerçek SQL Server ya da Oracle'da denenmedi.** Tırnaksız ad artık tek sözcük olmak zorunda.

**Artık reddedilen, zararsız olanlar** (testlerde ve 338 içinde yok; sahibin kararına açık):

- (Kabul ediliyor, sonradan eklendi) SQL Server'da `VARCHAR`, `NVARCHAR` ve `VARBINARY` için boy olarak tırnaksız, tek başına `MAX`; `MAX` ile yazıldığı için `CAST(x AS TEXT)` de. Gerçek SQL Server'da koşmadı.
- Veritabanının kendi tanımladığı türler (`citext`), yazı olarak verilen birim (`EXTRACT('epoch' FROM d)`), hedef lehçede olmayıp çevrilen yazımlar (MySQL'de `DATE_TRUNC`, T-SQL'de `CURRENT_DATE`).
- Bunlardan birini taşıyan onaylı bir akış artık okunmaz; söylenen söz ise "şema değişmiş", çünkü parmak izi derlenemeyen tanımı öyle sayıyor. Yanlış yönlendirebilir; değiştirilmedi.

**Bedeli:** ağ, derlemeyi tedarik akışında 99 ms'den 152 ms'ye, müşteri akışında 108 ms'den 269 ms'ye çıkarıyor (bu makinede, on koşunun ortalaması; bir okuma iki kez derler).

**Kapanmayan:** tırnaklı ama tek sözcük olan birim (`EXTRACT("epoch" FROM d)`) kabul ediliyor; ayrıştırıcı tırnağı atıyor, yazılan da çıplak sözcük. Bir ifade kendi tanımının tablolarını alt sorguyla okursa ağ bunu görmez; onu tutan yalnız ilk denetim. Kaynakta koşan testler yalnız PostgreSQL'de.

## 2026-12-22 — A1 sonu incelemesinin bulguları: servis, depo, komutlar, rotalar (`fix/flow-service-hardening`)

A1'in bütününü okuyan bağımsız inceleme (`654c75d`'de) sekiz bulgu ve üç küçük not verdi; sistemin bütününe bakan kontrol iki bulgu daha ekledi. Burada kapananlar aşağıda. **Bu dalda olmayanlar:** bulgu 1 (aynı gün iki aşama) ve bulgu 7 (değeri değişmeyen günlük satırı) sayma kurallarını değiştirir, önce denenecek; ifadelerin izin listesi başka dalda.

| Bulgu | Ne oluyordu | Ne kapatıyor |
|---|---|---|
| 2 | Bağlantı ve katalog okuması süresizdi: takılan bir kaynak iki yeri de sonsuza dek tutuyordu; liste ve tek akış sınırsızdı | Bağlanma, katalog, her ölçü ve bırakma ayrı ayrı 30 sn; 502. Liste ve tek akışın kendi 4 yeri var (`LOOKS_AT_ONCE`) |
| 2'nin devamı, **burada bulundu** | `asyncio.wait_for` iptal ettiğinin bitmesini bekliyor; asyncpg sessiz kalan bağlantıda bitmiyor. Ölçülerin var olan sınırı da tutmuyordu | `patience.in_time`: iptal eder ve beklemez |
| 3 | Her istek dosyaları okuyup akışı iki kez sunucunun döngüsünde derliyordu | Derlenen hâl serviste saklanıyor (özet ve lehçe; en çok 100; akış depodan kalkınca atılır). Dosya okuma ve derleme ayrı iş parçacığında |
| 4 | Klasördeki yabancı bir kopya, onay geçerli olduktan sonra komutu düşürüyor, denetim olayı yazılmıyordu | Deponun adlandırmadığı dosya akış değildir. Onaydan sonra düşen adım söylenir, olaya türüyle yazılır; komut 1 ile çıkar |
| 5 | Saat farkı olmayan bir `saved_at` bütün rotaları 500'e düşürüyordu | O dosya atlanır, ötekiler sunulur. Dashboards'ın deposunda da aynısı |
| 6 | Dosya `0600` yazılıyordu: başka kullanıcının onayladığı akışı sunucu göremiyordu | Dosya umask'e göre yazılır |
| 8 | Akışlar ana hesapla okuyordu | Varsa salt okunur hesap; gerçek PostgreSQL'de yalnız `SELECT` yetkili hesapla 24 sayı kümesinin 24'ü |
| Notlar | Oturum adı yoksa `certify` hata dökümüyle düşüyordu; `.nan` konum `null` sunuluyordu; `CLAUDE.md` geride kalmıştı | `cli` adıyla onaylar; o aşamanın konumu yok sayılır, yeniden yerleştirilir; `CLAUDE.md` güncel |
| Bütün, 1 | Tabloları hiç olmayan veritabanı için "şema değişti, yeniden onayla" deniyordu | "Bu akışın veritabanı değil" ayrı söylenir; ikisi de 409 |
| Bütün, 2 | Kısıtlı çağıranın reddi iz bırakmıyordu | `/olap`'taki gibi 403'lü bir olay: kim, hangi akış, hangi veritabanı |

**Sıra:** her düzeltmenin testi önce yazıldı ve düştüğü görüldü. Saklanan derlemelerin atılması ise testi önceden de geçtiği için kör edilerek sınandı: 1 test düştü.

| İncelemenin denemesi, aynı düzenle | Önce | Sonra |
|---|---|---|
| Katalogda takılan kaynak, sınır 0,05 sn | 1 sn sonra iki okuma da sürüyor, üçüncüsü "meşgul" | ikisi de bitmiş, üçüncüsü "cevap vermedi" |
| Tek okumada döngünün dönmediği en uzun süre | 330 ms | 29 ms (testler yanında koşarken 53 ms) |
| Gerçek PostgreSQL 16, araya giren vekil sessizleşiyor, sınır 1 sn (test değil, elle) | 20 sn'de elle kesildi | 2,1 sn (katalog 1, bırakma 1) |

**Seçilen varsayılanlar:**

- Liste ile tek akışın yerleri ölçülerinkinden ayrıdır: dakikalar süren bir okuma listeyi gizlemesin, liste de okumayı bekletmesin.
- Oturum adı olmayan ortamda onaylayan `cli` diye yazılır; denetim olayının zaten yaptığı buydu.
- Konumu yer olmayan aşama, akış gösterilirken tanımın sırasına göre yerleştirilir (geçişler sorulmaz); kalıcı yerini yeniden onayda alır.
- Reddedilen çağıranın yazdığı akış ve veritabanı adı, olaya yalnız gerçekten ad olabilecekse yazılır.
- Kimliksiz istek ve `read` yetkisi olmayan anahtar olay bırakmaz, geçersiz anahtar `sign_in` olayı bırakır: ağ geçidinin geri kalanı da böyle.
- Bu sürümün SQL'ini yazamadığı saklanmış akış, şeması değişmiş diye değil, öyle olduğu söylenerek reddedilir.

**Denenmedi:** vazgeçilen bir sorgunun kaynakta sürüp sürmediği; MySQL, SQL Server ve Oracle sürücülerinin sessiz bağlantıda ne yaptığı. Kontrollerin kendi 60 sn'lik sınırı (yalnız komutta) hâlâ `wait_for` ile.

## 2026-12-22 — Yeni gereklilik: sektöre ve firmaya göre ince ayar (G28, `plan/tunable-rules`)

Sahibi sordu: akış kuralları nasıl saklanıyor, kullanıcı değiştirebilir mi. Yanıt üç katmandı (tanım: değişir; iki ayar: değişir; sayma kuralları ve denetim eşikleri: kodda sabit) ve sahibi gerekliliği koydu: sektöre ya da firmaya göre ince ayar yapılabilmeli.

- `ANALIZ.md` §5.11: öneri ve çizimi (varsayılan → sektör ön ayarı → firmanın ön ayarı → tanımdaki `rules` → özetin içindeki çözülmüş kurallar), altı ilke, sekiz aday ayar. **Hiçbiri denenmedi;** öyle yazıldı.
- `TODO.md`: yeni faz A1T (deneme, model ve üretici, ön ayarlar ve görünürlük). A1'in faz sonu bulguları kapanınca başlar.
- Ana ilke: ayar tanımın parçasıdır ve onayın özetine girer; hiçbir ayar onaylı bir akışın sayılarını kendiliğinden değiştirmez.

## 2026-12-22 — A1.5: onaylı akışın sayıları sunuluyor (`feat/a1.5-flow-service`)

Dayandığı denemeler `spike/service/`, `evidence/service-readonly-root.txt`, `service-masking.txt`; kodları alınmadı. Bir okuma tek yoldan gider: depodaki onaylı akış → parmak izi → pencere başına ölçü ölçü toplam sorgu, kaynakta → küçük grup kuralı → denetim olayı.

| Koşu | Sonuç |
|---|---|
| DuckDB, servisten, `min_group` 1 | tedarik 24, müşteri 27 sayı kümesi: hepsi |
| Gerçek PostgreSQL 16, servisten (test) | tedarik 24'ün 24'ü; yanında çalışan analitik depoda tablo 0 |
| Gerçek PostgreSQL 16, müşteri (çevrilerek, elle, test değil) | 27'nin 27'si |
| Gerçek MySQL / MariaDB | **koşmadı**: burada yok. Test yazıldı; CI'da MySQL 8 koşar, MariaDB koşmaz |
| `scripts/smoke.py`, imajın dosya sistemi elle kurularak (salt okunur kök, kullanıcı 1000, gerçek PostgreSQL 16) | 29'un 29'u; akış `./data/flows`'a yazıldı |
| `make smoke`, imajın kendisi | **koşmadı**: imaj burada kurulamıyor; CI'da koşar |

**Sıra:** testler önce yazıldı, gövdesi boş bir servis, rotasız bir yönlendirici ve komutsuz bir grupla koşuldu: 82'si düştü (64'ü `NotImplementedError`). Sonra yazıldı. Kurallar tek tek kör edildi:

| Kör edilen kural | Düşen |
|---|---|
| `blocking` hiç bakılmaz / raporun kendi `blocking`'i kullanılır | 4 / 2 |
| aynı adlı ötekiler kaldırılmaz | önce **0**, sonra 1 |
| parmak izine bakılmaz; elle değişen dosya "yok" denir | 2; 3 |
| dosyanın konumları atılır; saklanmış konumlar taşınmaz | 1; 1 |
| küçük grup sayıyla verilir (hepsi) | 8 |
| yalnız ortanca; yalnız geç payı; tutar stokla ölçülür | 2; 2; 2 |
| okuma sınırı yok; yer geri verilmez | 2; 4 |
| kaynağın hatası sözüyle çıkar | 3 |
| sunulmayan tablo sunulur | 1 |
| kısıtlı çağıran girer; `read` istenmez; herkese açık yoldaki kimliksiz girer | 10; 3; 3 |
| kimlik doğrulama kapalıyken geliştirme dışında sunulur | 3 |
| okuma / onay denetlenmez; olaya koşul yazılır | 2 / 1; 1 |
| ad ayrılmış değil; birden çok veritabanından ilki alınır | 1; 2 |
| `min_group` tehlikeli değil; depo eski yerinde | 2; 1 |

Kör etmenin bulduğu: aynı adlı eski kayıtlar kaldırılmayınca **hiçbir test düşmüyordu**, çünkü okuma zaten her adın en yenisine bakıyor ve eskisini gizliyor. Test artık klasörün kendisine bakıyor.

**Seçilen varsayılanlar** (sahibin onayına açık):

- **Hiç nesnesi olmayan sayı verilir (0).** Küçük grup "biri var ama azdan az" demektir; `small_groups` kontrolü de öyle sayıyor. "Eşiğin altında" o yüzden 1 ile 4 arası demektir.
- Sayının kaç nesneyle ilgili olduğu: sayılan, stok: kendisi. Giriş, çıkış, geçiş: giriş, çıkış ve geçiş sayısı (iki kez gelen nesne iki sayılır). Ortanca: arkasındaki geçişler. Tutar: aşamada duranlardan **tutarda payı olanlar**; bunun için `amount` sorgusu üçüncü bir kolon veriyor. Geç payı: tarihi olup karşılaştırılan girişler. Tarihsiz: tarihsizler.
- `min_group` konsoldan değişir ve "tehlikeli" ayardır: düşürmek için adı yazılır (maskeleme ayarları gibi).
- Satır kuralı olan çağıran, kural akışın okumadığı bir tabloda olsa da reddedilir (dashboards'ınki gibi). Kimliği bilinmeyen (herkese açık yapılmış yol) da.
- Sunucunun hiç sunmadığı tabloyu (`excluded_tables`, `included_tables`) okuyan akış onaylanmaz ve sunulmaz; görev bunu yazmıyordu.
- Veritabanı `?database=` ile söylenir; tek veritabanı varsa gerekmez.
- Pencerenin anları veritabanının saatindedir; saat farkı yazılmış an reddedilir (422). Kontrollerin "şimdi"si sunucunun yerel saatidir.
- Aynı anda 2 okuma, 5 sn bekleme, sorgu başına 30 sn. Sınır servisin başınadır: ayar değişince kurulan yeni servis kendi iki yeriyle başlar, eskisinin bitmemiş okumaları birkaç saniye onun yanında sürebilir.
- Konumu olmayan dosya yeniden onaylanınca, aynı adlı saklanmış akışın konumları korunur (ADR 18 madde 8); dosyanın getirdiği konum ondan önce gelir. Sonlu olmayan konum reddedilir.
- `certify` verilen dosyaya yazmaz (`profile certify` yazıyor): onaylı hâli depodadır, `flow show` yazar.
- Akışın adı adresinin parçası olduğundan harf, rakam, boşluk, `_`, `-`, `.` ile sınırlıdır; bunu model değil onay denetler.
- Denetim olayına `flow` alanı eklendi (yalnız doluyken yazılır). CEF biçimindeki SIEM kopyasında bu alan yok, JSON'da var.

### ANALIZ'de ve görevde belirsiz ya da eksik çıkanlar

1. §5.10 "bir ad tek onaylı tanımı gösterir" diyor. İki veritabanında aynı adlı iki akış o yüzden yan yana duramaz: ikincisini onaylamak birincisini kaldırır. Komut "Replaced" diye söylüyor.
2. §5.10 eşik altını "sayı verilmez" diye yazıyor, sıfırı söylemiyor; tutarın kaç nesneyle ilgili olduğunu da.
3. **Giriş ve geçiş sayıları nesne değil olay sayar.** Tek bir nesne beş kez yeniden açılırsa giriş 5 görünür ve gösterilir. Gösterim kuralı için yeterli; koruma sanılmamalı.
4. Kontrol noktası MariaDB diyor; test düzeninde ve CI'da MySQL 8 var.
5. §5.10'un "üretimde kimlik doğrulama kapalıysa sunucu açılmaz" cümlesini üretim denetimi zaten sağlıyor. Geliştirme ile üretim arasındaki ortamlarda (`staging`) sunucu açılır, rotalar 409 verir.

**Denenmedi:** bir okumanın kaynağa yükü; aynı akışı iki sürecin aynı anda onaylaması; gerçek MySQL, MariaDB, SQL Server ve Oracle; imajın kendisi.

**Sahibin kararına kalan:** dashboards'ın `./profiles`'ı (imajda yazılamıyor); aynı ad iki veritabanında gerekecek mi; sıfırın gösterilmesi.

**Sıradaki:** kontrol noktası 1'in MySQL koşusu, sonra A2.0.

## 2026-12-22 — A1.5 öncesi: depo nereye yazılır, küçük grup gizlenir mi (deneme, `feat/a1.5-flow-service`)

- **Depo klasörü.** İmaj burada kurulamadı (taban imajlar çekilemiyor), o yüzden imajın dosya sistemi elle kuruldu (salt okunur kök, yazılabilir `data`, kullanıcı 1000) ve ürünün deposu içinde çalıştırıldı: `./flows` ve `./profiles` yazılamıyor, `./data/flows` ve `./data/profiles` yazılıyor (`evidence/service-readonly-root.txt`). Akışın varsayılanı `./data/flows` olacak; gerçek kanıt duman testine eklenecek adım. **Dashboards'ın `./profiles`'ı sahibin kararına bırakıldı.**
- **Küçük grup.** Eşiğin altındaki sayıyı vermemek onu gizlemiyor: müşteri dünyasında gizlenen 7 stokun 5'i gösterilen sayılardan geri çıktı (`evidence/service-masking.txt`). Gösterim kuralı olarak kalıyor, koruma diye yazılmıyor; koruma yetkidir. ADR 18'e eklendi.
- **Seçimler (benim):** bir ad tek onaylı tanımı gösterir, onay eskisini kaldırır; `metrics` tek pencere verir, `grain` yükün ölçümüyle A2.4'e kaldı.

## 2026-12-22 — A1.4: depo, parmak izi, yerleşim (`feat/a1.4-flow-store`)

Dayandığı deneme `spike/store/`, `evidence/store-trial.txt`, `store-trial-first-run.txt` ve `store-layout-*.svg`; denemenin kodu alınmadı. Yerleşim `domain/flows/layout.py`'de ve saf; depo dashboards'ınkinin kalıbı; yeniden tanıma `application/flows/reuse.py`'de, yalnız katalogdan okur. Bunları henüz hiçbir şey sunmuyor.

| `hand.yaml` | Sonuç |
|---|---|
| İki dünyanın konumları ve geri geçişleri (geçişler DuckDB'de üretilen SQL'den) | aynı; ileri geçişlerin hepsi sağa, üst üste binen 0 |
| Yerinde kalma: üç durum | aynı; oynayan 0 (araya giren aşamada baştan yerleşim 4'ünü oynatırdı) |
| Yeniden tanıma: sekiz durum | aynı |
| 50 aşamalı uydurma akış, beşer beşer | oynayan 0, üst üste binen 0, sola bakan ileri geçiş 0; baştan yerleşim 0,1 ms |

**Sıra:** testler önce yazıldı ve boş bir yerleşim, boş bir depo ve hiçbir şey tanımayan bir parmak iziyle koşuldu: 265'i düştü (194'ü aynı özellik testinin tohumları; o test sonra `hypothesis`'e çevrildi). Sonra yazıldı. Kurallar tek tek kör edildi, düşen test sayısı: katman (en uzak kaynak yerine bir önceki aşama) 5, şerit sırası 2, "yerleşen oynamaz" 8, ilk koşunun şerit kuralı 3, ortaya koyma 2, parmak izinin `needed`'ı 2, `whole`'u 3, taslağın reddi 1. Şerit sırasını yalnız uydurma akışlar tutuyor: iki dünyada bu kural hiçbir konumu değiştirmiyor.

**Seçilen varsayılanlar:**

- Üst üste binmek, yatayda 240'tan **ve** dikeyde 120'den yakın olmaktır. Deneme yalnız aynı şeride bakıyordu; kişinin sürüklediği bir aşama şeridin üstünde durmak zorunda değil.
- "Geldikleri aşamaların şeridine göre": şeritlerin ortalaması; eşitlikte tanımın sırası. Aynı geçişin iki kez verilmesi ağırlığı değiştirmez.
- Yeni aşama, komşularının (kaynakları ve hedefleri) ortalamasına en yakın boş şeride konur, eşitlikte üsttekine; sıfırın üstüne şerit açılmaz.
- Henüz hiçbir şeyin gelmediği aşama, şeridini de ardına konduğu aşamadan alır. Deneme onu ilk şeride çekiyordu; `hand.yaml`'da böyle bir aşama yok.
- Tanımın başına eklenen aşamanın kaynağı yoktur: 0'a, hedefi orada ya da daha soldaysa hedefinin bir katman soluna konur (konum eksi olabilir). Deneme onu hedefinin altına koyuyordu.
- Tanımda artık olmayan bir aşamanın saklanmış konumu atılır; görünmeyen bir kutu yer tutmaz.
- Deponun dosya adı lehçe, izlenen tablo ve özettir; akışın kendi adı değil. Ad özetin dışında olduğu için adı değişen akış aynı dosyadır.

### ANALIZ'de belirsiz ya da eksik çıkanlar

1. §5.6 yukarıdaki varsayılanların hiçbirini söylemiyor: iki kutunun ne zaman üst üste bindiği yalnız yatayda yazılı, tanımın başına eklenen ve henüz kimsenin gelmediği aşamanın şeridi hiç yazılı değil.
2. **Araya giren aşamada "yarı yol" yalnız hedef kaynağın sağındaysa anlamlı.** Kişi hedefi kaynağın soluna sürüklediyse yeni aşama yine ikisinin ortasına konur ve ileri geçiş sola bakar. Var olan oynamadığı sürece çaresi yok; ekran ileri geçişi yönüyle göstermeli (A2.2).
3. **Aynı tanımın iki akışı saklanamaz:** ad, başlık ve `drill` özetin dışında; yalnız bunlarda ayrılan ikinci akış birincinin yerine geçer. Profilde de böyle.
4. **Tanımı değişen akışın eskisi depoda kalır.** Profilde sorun değildi; akışın adresi adıyla (`#flows/<ad>`), o yüzden A1.5 aynı adlılardan hangisini göstereceğine karar vermeli.
5. Akış modeli konumların sonlu sayı olduğunu ve bir aşamaya ait olduğunu denetlemiyor. Konumu dışarıdan alan yol (A2.3) denetlemeli.

**Denenmedi:** gerçek bir akış; aynı dosyaya aynı anda iki sürecin yazması (son yazan kalır).

**Sıradaki:** A1.5.

## 2026-12-22 — A1.4 öncesi: yerleşim ve yeniden tanıma (deneme, `feat/a1.4-flow-store`)

El sayıları önce commit edildi (`8d1a566`), sonra `spike/store/trial.py` koştu.

- **İlk koşu 32'nin 32'si, ama kural yanlıştı.** Araya giren aşamanın kutusu iki komşusunun üstüne biniyordu; bunu hiçbir sayı göstermedi, koşunun yazdığı resim gösterdi. Eşik ("aynı konumda olmasın") ve kural düzeltildi; ikinci koşu yine 32'nin 32'si. İki çıktı ve iki resim de `evidence/` altında.
- **Yerinde kalma:** üç durumda ve 50 aşamalı uydurma akışta eski aşamalardan oynayan 0. Baştan yerleşim, araya giren tek aşama için 4 aşamayı oynatırdı.
- **Yeniden tanıma** dashboards'ın parmak iziyle olduğu gibi çalışıyor; pay kolonu da okunanların içinde. Bulunan sınır: tablo adı büyük harfle gelirse tanınmıyor (dashboards'ta da öyle; değiştirilmedi).
- **Rapor edilen, eşiği olmayan:** 50 aşamalı akışta 68 geçişin 55'i kesişiyor. Gerçek akışlar küçük; A2.1 gerçek akışta ölçecek.
- Depo denenmedi: `FileProfileStore`'un kalıbı, denenecek bir öneri yok.

## 2026-12-22 — A1.3: on üç kontrol (`feat/a1.3-flow-checks`)

Dayandığı deneme `spike/checks/`, `evidence/checks-trial.txt` ve `checks-trial-first-run.txt`; denemenin kodu alınmadı. Her kontrol kaynağın yanıtladığı bir toplam SELECT, üreticinin kendi adımlarından yazılıyor (`adapters/outbound/sqlglot_flow_checks.py`): kontrol, sayıların okunduğu girişlere, ziyaretlere ve bölüştürmeye bakıyor, tanımın ikinci bir okumasına değil. Notlama `domain/flows/checks.py`'de, sorma `application/flows/checker.py`'de. Raporu henüz hiçbir şey sunmuyor.

| Koşu | Sonuç |
|---|---|
| DuckDB, `hand.yaml` | bütün sayılar ve bütün "ne der"ler: üç tanım, on ekilmiş yanlış, `unseen`'deki dört |
| Gerçek PostgreSQL 16, test | tedarikin iki akışı; bölünmüş teslimatlarda `nobodys` ve `undated` |
| Gerçek PostgreSQL 16, elle (test değil) | ekilmiş yanlışların hepsi ve müşteri dünyası (PostgreSQL'e çevrilerek): aynı sayılar |
| Gerçek MySQL | **koşmadı**: bu ortamda yok; test yazıldı, CI'da koşar |
| T-SQL, Oracle | metin; kendi lehçesinin ayrıştırıcısı geri okuyor, DuckDB'ye çevrilince aynı sayıları veriyor. Motorda **denenmedi** |

**Sıra:** testler önce yazıldı ve boş bir üretici ile boş rapor veren bir denetleyiciyle koşuldu: 52'si düştü (sonuç yok). Sonra yazıldı. Ardından her kontrol tek tek kör edildi (sorgusu ya da notlaması bozularak); her seferinde o kontrolün testi düştü.

**`conserved`** üreticinin özellik testi oldu: iki dünyada, dokuz andan kurulan 36 pencerede, her aşamada giriş eksi çıkış stok farkına eşit.

**Tuzaklar:** `expected.yaml`'da `caught_by` artık dört türden biri: bir kontrolün adı (warn ya da stop der), `compiler` (olamaz), `info of <kontrol>`, `nothing`. Sayılar değişmedi. Hiçbir şeyin göstermediği iki tuzak bir testle adıyla tutuluyor.

**Seçilen varsayılanlar** (sahibin onayına açık):

- Yanıtlanmayan kontrol (hata, süre aşımı, sorulanı söylemeyen cevap) `stop`'tur ve öteki kontroller sürer. Dashboards'ın denetleyicisi böyle bir hatada bütünüyle durur; burada görev raporlanmasını istiyordu. Böyle bir kontrol **adıyla kabul edilemez**: kabul etmek "bulduğunu gördüm" demektir, sorulamayan kontrol bir şey bulmamıştır. Yeniden sorulup yanıt verene kadar onayı tutar (`domain/flows/checks.py`, `blocking`). Sahibi değil, işi yürüten oturum güvenli varsayılan olarak kararlaştırdı; değiştirmek sahibin elinde.
- `nobodys` büyüklükleri belge belge toplar, işarete bakmaz: kimsenin olmayan bir iade, kimsenin olmayan bir satışı gizlemesin. Bölmenin yuvarlaması (bütünün milyarda biri) sıfır sayılır.
- `link_fans`, bir ölçünün yolundaki bağ satırsız olduğu hâlde birden çok kayda gidiyorsa da warn der: orada pay kolonu işe yaramaz, belge bütünüyle ikisine de yazılır. Bağın bütün satırlarına bakar, sayılmayanlara gidenler dahil (bölme de öyle).
- `unclaimed` sahipsiz satır yoksa `pass`; `excluded` sıfırda da `info` (koşul her zaman göze konur). `excluded` nesnelerin koşullarıdır, günlüklerinki değil.
- `small_groups` hangi aşamalar olduğunu söyler, kaç nesne olduğunu söylemez. `snapshots` akışında da sorulur.
- `at` ve `clock_shift`'in farkı zorunlu verilir; varsayılanları yok, çünkü sessizce sıfır alınan bir fark "kayma yok" derdi.
- `undated` ve `clock_shift` bütün geçmişe bakar, pencere almaz.

### §5.9'da ve `hand.yaml`'da belirsiz ya da eksik çıkanlar

1. **Hiçbir şeyin göstermediği iki tuzak tam olarak "hiç fark etmiyor" değil.** Siparişin koşulu silinince `routes_reach` info'dan pass'e *iniyor*: iptal edilmiş siparişin belgeleri artık sayılan bir nesneye varıyor. Hiçbir kontrol daha çok şey söylemiyor; test bunu böyle tutuyor. Koşulsuz tanım daha temiz görünüyor.
2. **`routes_reach`'in info'su üç şeyi birden sayıyor:** sayılmayan bir nesneye varan, silinmiş bir kaydı gösteren ve yolu ortada kesilen belge. Metin yalnız birincisini diyor. Yolun kesildiği yer, kesildiği nesnenin kendi satırında `no_route` olarak görünür.
3. **Yalnız gün tutan tarihler `clock_shift`'i yanıltır:** gece yarısı sayılırlar, eksi bir fark hepsini bir önceki güne iter (koşuldu: müşteri dünyasında −60 dakikayla 48 girişin 21'i, warn). Kolonun türü tanımda yok; A0.4'te ele alınmalı.
4. `hand.yaml` müşteri akışında `amount`'un `undated` ve `nobodys` sayılarını yazmıyor; ikisinde de `at` olan, başka nesnedeki bir ölçü. Üretici soruyor, ikisi de 0.
5. Tablo `consolidated_invoice`'ı "üreticide olamaz" diye yazıyor, ama aynı bölümde pay kolonu yazılmamış hâli `link_fans`'ın warn'ı. `caught_by` tabloya uyuyor.
6. Dünyalardaki `log_orphans`, `small_groups` ve `clock_shift` için ekilmiş bir yanlış yok; onları olduğu gibi tanımların sayıları tutuyor.

**Denenmedi:** gerçek MySQL, SQL Server ve Oracle; büyük veri (`link_fans` ve `routes_reach` tabloları bütünüyle okur); eşiklerin gerçek veride ne kadar gürültü yaptığı; yaz saati.

**Sıradaki:** A1.4.

## 2026-12-22 — A1.3 öncesi: bir tanım hangi tuzağa hâlâ düşebilir (deneme, `feat/a1.3-flow-checks`)

A1.0 her tuzağa bir kontrol yazmıştı; biçim o günden beri değişti. El sayıları önce commit edildi (`29733df`), sonra `spike/checks/trial.py` kontrolleri tek toplam sorgu olarak yazıp koştu.

- **İlk koşu 77'nin 73'ü.** Tutmayan dördü benim el hatamdı (`unclaimed`'ı tek nesneli tablolarda saymamıştım); düzeltilince 79'un 79'u. İki çıktı da `evidence/` altında.
- **On üç tuzaktan yedisi üreticide artık olamaz,** ikisini bir kontrol warn ile yakalıyor, ikisi yalnız info ile görünüyor, ikisini hiçbir şey göstermiyor: `cancelled_after_shipping` ve `draft_payment`. İkisi de yazılmamış bir koşul; yeri keşfin sorusu (A5.5).
- **Koşunun bulduğu:** dar yazılmış sipariş koşulu, `cancelled` aşamasına hiç giren kalmadığı için `has_objects`'te görünüyor. Elle bunu öngörmemiştim.
- **`conserved` kontrol olmaktan çıktı:** kendiliğinden tutuyor, hiçbir yanlışı yakalayamaz.
- Eşikler (beşte bir warn, yarı stop) benim seçimim; dünyalar çok küçük olduğu için gerçek veride sınanmadı.

## 2026-12-22 — Sahibi bekleyen kararları onayladı; ADR 18 kabul edildi (`feat/a0.2-adr-18-accepted`)

"Hepsini onaylıyorum": §8'deki varsayılanlar, A1.2b'de benim seçtiğim beş varsayılan, yalnız gün tutan vadenin günün başı sayılması, ekran eşikleri ve kimlik için iki yolun denenmesi.

- **A0.1** zaten bitmişti (PR #17); kutu işaretlendi, `86d39dc`'nin `main`'de olduğu doğrulandı.
- **A0.2:** ADR 18 kabul edildi ve yayımlanan belgelere taşındı. Taslak A1.1'den önce yazılmıştı; kabulden önce üç karar (izlenen nesne ve sayma kuralları, bölüştürme, her sayının bir zamanı) ve dünyalarda denenenler eklendi, "akış tanımı hiçbir veride denenmedi" cümlesi çıkarıldı.
- **Onayın kapsamadığı iki şey:** tasarım (gösterilmeyen bir çizim onaylanamaz; A2.0'da gösterilecek) ve kimlik yolunun seçimi (iki seçenekten biri; denenip kanıtıyla gelinecek).

## 2026-12-22 — A1.2b: dört karar üreticide (`feat/a1.2b-flow-decisions`)

Dayandığı deneme `spike/decisions/` ve `evidence/decisions-trial.txt`; denemenin kodu alınmadı. Bir belgenin payı satır satır yazılıyor (`documents`), belgenin anı ayrı bir adım (`dates`), izlenen nesnenin toplamı üçüncüsü (`totals`). Sayıları henüz hiçbir şey sunmuyor.

| Koşu | Sonuç |
|---|---|
| DuckDB, `hand.yaml` | kararlara göre olan bütün sayılar; bırakılan okumanınkiler (`whole`, `today`) üretilmiyor |
| DuckDB, `expected.yaml` | müşteri 27, siparişler 22, iş emirleri 2 sayı kümesi; var olanların hiçbiri değişmedi |
| Gerçek PostgreSQL 16, test | tedarik 22 + 2; teslimatlar satırla ve miktarla bölünmüş, iki anda; ağırlığı sıfır satırlar |
| Gerçek PostgreSQL 16, müşteri (PostgreSQL'e çevrilerek, elle, test değil) | 27'nin 27'si; faturalar satırla ve payla; vadesi ve fatura tarihi silinmiş hâller |
| Gerçek MySQL | **koşmadı**: bu ortamda yok; test yazıldı, CI'da koşar |
| T-SQL, Oracle | metin; motorda **denenmedi** |

**Sıra:** testler önce yazıldı. Eski üreticiyle (yalnız `late.after`'ın ilk tarihini okuyacak kadar uyarlanıp) 50 test düştü: INV-01 iki adaya da 3000, Haziran'da LEAD-07'ye 900, `days` pencere almıyor. Sonra üretici yazıldı. Kararlar tek tek koddan çıkarıldı; düşen test sayısı: bölme 24, pay kolonu 12, yollar arası bölme 2, tutarın anı 12, sürenin penceresi 6, geç payının penceresi 7, tarihsiz girişi zamanında saymak 1, `late.after`'ın ikinci tarihi 1, `at`'in ikincisi 1, tarihsiz belgeyi saymak 1.

**Seçilen varsayılanlar:**

- Ağırlıklarının toplamı sıfır (ya da hepsi boş) olan satırların belgesi kimsenin değildir: payı `NULL` çıkar, hiçbir toplama girmez, hata vermez. Belge yine belgedir; tarihsizse tarihsiz sayılır.
- Hiç kimseyi göstermeyen satırın payı da kimsenindir. Ama bütün satırları boş gösteren bir belge o yoldan ayrılmış sayılmaz (deneme sayıyordu).
- Başka nesneden alınan tarih, belgenin **izlenen nesneye varan** yollarındaki kayıtların en erkenidir. Deneme yalnız o nesneye kadar yürüyordu; ileride sayılmayan bir kayda çıkan sipariş orada tarih verirdi.
- `undated`, izlenen bir nesneye varan belgeler arasında sayılır.
- Bölünen tutar kayan noktalı sayıdır (MySQL ondalık bölmede dört, SQL Server altı hane tutabiliyor). Bölünmeyen ölçü (kaydın kendisi bir sonrakini gösteriyorsa) veritabanının kendi sayısıyla kalır.
- İzlenen nesnenin kendi ölçüsünde `at` reddedilir: iki ayrı "ne zamandan beri" olurdu.
- `late` üç kolon verir: `late_share`, `judged`, `undated`.

### §5.4'te belirsiz ya da yanlış çıkanlar

1. **"Birden çok yolla ayrılan belge önce yolları arasında eşit bölünür" yetmiyor.** Tedarikin iadesinin iki yolu da aynı bağla başlar (`return_of_delivery`) ve teslimatta ayrılır. Sözüne uyulursa RET31, teslimat 23'ün yalnız bir yolu olduğu hâlde yarıya bölünür ve P002 1 yerine 0,50 alır; denemenin kodu da 0,50 veriyor (koşuldu). Bu, bölmenin kendi eşiğini (a) bozar. Üretici **yolların ayrıldığı kayıtta** böler. İlk bağda ayrılan yollarda iki okuma aynıdır; `hand.yaml`'ın bütün sayıları değişmez. Sahibin onayına açık.
2. **`hand.yaml`'daki `whole` ve `today` üretilemez;** bırakılan okumanın sayıları. `billed_whenever` ve `deliveries_whenever` ise belge adayın ya da siparişin tarihiyle tarihlenince çıkıyor ve öyle sınanıyor.
3. **Tutar, dağıtılmayan payı söylemiyor.** SO-02 taslakken 5400'ün 2000'i sessizce yok. A1.3 raporlayana kadar bir tutarın yanında görünmez.
4. **`due_date` yalnız gün tutuyorsa** o günün başıdır: aynı gün saat 10'daki giriş geç çıkar. A1.2'den beri açık, kararlar bunu kapsamıyor.
5. **Biçim değişince denemeler koşmaz oldu:** `spike/measures/trial.py` ve `spike/decisions/trial.py` `late.after`'ı tek kolon diye okuyor, tanımlarda artık liste. `spike/format/` da eski biçimde. Kanıtlar `b99873b`'deki tanımlarla koşmuştu; betiklere dokunulmadı.
6. §5.4'teki süre ve geç payı tanımları ("bütün geçişler üzerinden", "yoksa paydada") artık kararların tablosuyla çelişiyor; geçerli olan tablo.

**Denenmedi:** gerçek MySQL, SQL Server ve Oracle; büyük veri (pay, satır tablosunun bütünü üzerinden hesaplanıyor); ikiden çok yol; eksi ağırlıklı satır; yüzde 90.

**Sıradaki:** A1.3.

## 2026-12-22 — Sahibin dört kararı, yapılmadan önce denendi (`feat/a1.2b-flow-decisions`)

A1.2'nin açık bıraktığı dört soruya sahibi yanıt verdi: paylaşılan belge bölüştürülür; tutar bir ana aittir; süre ve geç payı tarih aralığı alır; tarih olmalıdır, olmayan kaydınki ilgili kayıtlarından alınabilir.

Sayılar önce elle çıkarıldı ve commit edildi (`spike/decisions/hand.yaml`, `c40f24c`), sonra `spike/decisions/trial.py` aynılarını tanımdan kurdu: 45'in 45'i ilk koşuda, eklenen bir durumla 47'nin 47'si (`evidence/decisions-trial.txt`). Ayrıntı, çizim ve tablo `ANALIZ.md` §5.4'ün sonunda.

**Bulunan:** bugünkü okuma faturalanan 5400'ü adaylara 8400 diye yazıyor; vadesi silinen bir faturanın iki geç ödemesi "zamanında" görünüyor; 1 Haziran'ın stokuna 22 Haziran'ın faturası giriyor. Üçü de kararlarla düzeliyor.

**Benim seçtiklerim** (sahibin sözünde yok): pay kolonu yoksa satır sayısı; sayılmayana giden pay kimsenin; hiçbir yerde tarihi olmayan dışarıda ve sayılır; izlenen nesnenin kendi ölçüsü tarih istemez; geçiş çıkış anının penceresine aittir.

## 2026-12-22 — A1.2: ölçü SQL üretici (`feat/a1.2-flow-sql`)

Bir akış tanımı, kaynağın lehçesinde ölçü başına bir toplam SELECT oluyor (`ports/flow_sql.py`, `adapters/outbound/sqlglot_flow.py`). Dayandığı deneme `spike/measures/`, çıktıları `evidence/measures-trial.txt` ve `measures-trial-without-a-rule.txt`; denemenin kodu alınmadı. Sayıları henüz hiçbir şey sunmuyor.

| Koşu | Sonuç |
|---|---|
| DuckDB, üç akış | 34 sayı kümesinin 34'ü `expected.yaml` ile ve yanındaki hakem sorgusuyla aynı |
| Gerçek PostgreSQL 16, tedarik | 18'in 18'i (siparişler 16, iş emirleri 2) |
| Gerçek PostgreSQL 16, müşteri (tanım ve veri PostgreSQL'e çevrilerek, elle, test değil) | 16'nın 16'sı; günlük değerleri de gerçek sürücüyle bağlandı |
| Gerçek MySQL/MariaDB, müşteri | **koşmadı**: bu ortamda yok; test yazıldı, CI'da koşar |
| T-SQL, Oracle | metin; kendi lehçesinin ayrıştırıcısı geri okuyor, DuckDB'ye çevrilince sınanan sayıları veriyor. Motorda **denenmedi** |

**Sıra:** testler önce yazıldı, boş bir üreticiyle koşuldu (175 test `NotImplementedError` ile düştü), sonra üretici yazıldı. Kurallar sonra tek tek koddan çıkarıldı; her seferinde o kuralın testi düştü (yoldaki koşullar 1, ilk belge 5, yalnız ileri 4, "aynı anda" 1, eşit anlarda sıra 1 test).

**Seçilen varsayılanlar:**

- Günlük değeri (`becomes`) metne yazılmaz, bağlanır (`:becomes_<aşama>`). `sql_literal` ters bölü içeren değeri reddediyor; bağlanan değerde böyle bir sınır yok.
- Bir akışın ifadesinde kolon yalındır (`state = 'done'`); üretici tablosunun takma adını önüne koyar. Böylece Oracle'ın `USER`'ı da hesabın adı değil, tablonun kolonu olur.
- Süre geçen zamandır (yarım gün 0,5), dört lehçede de. Ortanca tek sorguda, geçiş başına bir satır.
- İçinde tek tırnak ya da `:ad` geçen tablo ve kolon adı reddedilir: `db/params.py` onu bağlanacak bir değer sanıyor.
- `touched`, tanımın adını andığı her kolondur (`old`, `unit` ve nesnelerin anahtarları dahil), yalnız sorguların okudukları değil.

### §5.3 ve §5.4'te belirsiz ya da yanlış çıkanlar

1. **Kural 3'ün metni fazla geniş.** "Daha ilerideki bir aşamaya" diyor; doğrusu "daha ilerideki **tarihli** bir aşamaya". Metne uyulsaydı LEAD-05'in kaybedildikten sonraki teklifi ve siparişi düşerdi (`lost` tanımda daha ileride). Deneme de yalnız tarihlilere bakıyordu.
2. **"Yol boyunca toplanır" satırlarda şişer.** Denemenin sorgusu bir belgeyi ona varan satır sayısı kadar topluyordu; dünyaların tek ölçüsü bunu göstermiyor. Üretici her belgeyi izlenen nesne başına bir kez toplar (INV-02: 1500, 3000 değil). İki nesnenin paylaştığı belge ise ikisine de bütünüyle yazılır (INV-01); bölüştürme tanımda yok, karar ister.
3. **Tutarın anı yok.** 1 Haziran stokunun tutarı, 22 Haziran'da kesilen faturayı da sayar (LEAD-07). Yalnız sonradan doğan belgelerin ölçüsünde görünür.
4. **Geç payının paydası.** Metin "aşamaya girenler" diyor; deneme, karşılaştırılacak belgesi olmayanı dışarıda bırakıyordu. Üretici metne uyar: tarihi olmayan giriş sayılır ve geç sayılmaz. Ayrıca yalnız gün tutan bir vade o günün başıdır: aynı gün saat 10'daki giriş geç çıkar.
5. **Sayılan nesne ile stokların toplamı** tarihli akışta aynı girişlerden okunuyor, eşitlik kendiliğinden tutar. Hiçbir aşamaya girmemiş sayılan nesneyi göremez; A1.3 onu ayrı saymalı.
6. **Günlükte aynı an.** Aynı nesneyi aynı anda aynı aşamaya sokan iki satır tek giriştir: bir satıra iki belge satırından varılması bundan ayırt edilemiyor (günlüğün anahtarı tanımda yok).
7. `old` hiçbir ölçüde okunmuyor; `unit` de: karışık para birimini toplamadan önce A1.3 bakmalı.
8. **`late` aynı aşamaya iki kez yazılabiliyor;** model kabul ediyor, üretici reddediyor. Yeri model.
9. Süre ve geç payı bütün geçmiş üzerinden; pencere almıyorlar. Rotanın `from` ve `to`'su (A1.5) onlara ne diyecek, yazmıyor.
10. §5.4'ün tablosu stokun tutarını `snapshots` için de veriyor, görev tanımı vermiyor. Göreve uyuldu: reddedilir, nedeni söylenir.
11. Müşterinin hakem sorgusu takvim günü sayıyor (`DATEDIFF`), tedarikinki geçen zamanı. Sınanan geçişler gün tuttuğu için aynı; saatli bir geçişte ayrılırlar.

**Denenmedi:** gerçek MySQL, SQL Server ve Oracle; büyük veri; yüzde 90.

**Sıradaki:** A1.3.

## 2026-12-22 — A1.2 öncesi: sayılar tanımdan çıkıyor mu (deneme)

Kural 11. Hakem sorguları elle ve dünya dünya yazılmıştı; üretici tek kural kümesiyle çalışmak zorunda. `spike/measures/trial.py` her sorguyu tanımdan kurdu (yalnız DuckDB) ve `expected.yaml` ile karşılaştırdı: 34 sayı kümesinin 34'ü aynı (`evidence/measures-trial.txt`).

**Kurallar tek tek çıkarıldı** (`spike/measures/without_a_rule.py`): tarihin yalnız ileri götürmesi olmadan 4, yoldaki nesnelerin koşulları olmadan 19 küme bozuluyor. "İlk belge" kuralı ise ilk koşuda hiçbir sayıyı değiştirmedi: A1.0'ın verisi ilk ile son belgeyi ayırmıyordu. Tedarik dünyasına okuma anından sonraya düşen bir teslim eklendi (`OUT27`); elle çıkarılmış sayılar değişmedi (162 test geçti), kural artık 5 kümeyi taşıyor.

**Denenmedi:** öteki lehçeler, parametreler, izinli liste, aynı ana düşen iki giriş, yüzde 90, büyük veri. Hepsi `ANALIZ.md` §5.4'ün sonunda.

## 2026-12-22 — A1.1'in bulduklarından sonra: denemenin deliği ve üç kural

Model yazılırken görülenler üzerine (aşağıdaki girdi), ürün koduna dokunmadan:

- **Denemenin denetiminde delik vardı.** `spike/format/check.py`'de "nothing reaches it" hiç tetiklenemiyordu: bir nesnenin kendi yolunu da sayıyordu. Düzeltildi (kendi yolu sayılmaz; ölçünün ya da `late.after`'ın okuduğu nesne işe yarar sayılır). Üç tanım yine geçti, `evidence/format-check.txt` aynı çıktı; fazladan bir nesne eklenince denetim artık `exit 1` ile onu adıyla söylüyor.
- **§5.3'e üç kural eklendi** (sahibin onayına açık): `snapshots` aşamaları başka türlerle aynı akışta olmaz; `late`, `snapshots` aşamasına yazılamaz; bir ölçünün ya da `late.after`'ın okuduğu nesne reddedilmez. Örnek düzeltildi (geçerli bir tanım olmadığı yazıldı; onay alanının adı `definition`).
- `main` bu dala alındı (PR #16 ve #17 `main`'de).

## 2026-12-22 — A1.1: akış tanımı modeli (`feat/a1.1-flow-model`)

`ANALIZ.md` §5.3'ün biçimi model oldu (`domain/flows/flow.py`), YAML okuyup yazan adaptörüyle (`adapters/outbound/flows/flow_files.py`). Dayandığı deneme `spike/format/`, çıktısı `evidence/format-check.txt`. Tanımı henüz hiçbir şey okumuyor.

**Onay** profildeki gibi tanımın özetine (sha256) bağlı, durum hesaplanıyor. Boşluk kuralı profilin kendi fonksiyonu: tırnak dışındaki boşluk farkı değişiklik sayılmaz, tırnak içindeki sayılır.

**Sıra:** testler önce yazıldı; önce modül olmadığı için, sonra kuralsız ve özeti sabit bir iskeletle çalıştırılıp düştükleri görüldü (retler ve taslağa dönüş), sonra kurallar yazıldı.

**Dünyalar:** her dünyada `flows/<ad>.yaml`; tedarikte `supply-chain` ve `work-orders`, müşteride `lead-to-payment`. `expected.yaml`'da sayılar aynı; iş emri aşamalarının adı (`work_waiting` → `waiting` gibi) hem anahtarlarda hem o adları üreten hakem sorgusunun metninde değişti, yoksa sorgu eski adı döndürürdü.

**YAML tuzağı:** biçimin kendi anahtarlarının hiçbiri başka şey okunmuyor (testli). Kişinin yazdığı adlar okunabilir: tırnaksız `no` adlı bir kolon ya da `becomes: Yes` mantıksal değer olur. Model bunu yeriyle söyleyip reddeder, tahmin etmez; yazıcı tırnak koyar.

**Seçilen varsayılanlar** (§5.3'te yazmıyor):

- Bir yol aynı nesneye geri dönemez; izlenen nesneye yazılan `via` da bu yüzden reddedilir.
- Türüne ait olmayan alan reddedilir, yok sayılmaz (`chain` aşamasında `where` gibi).
- Nesne, bağ, günlük, aşama ve ölçü adları profildeki takma adlar gibi küçük harf, rakam ve `_`. Akışın adı serbest.
- Özette olmayanlar: akışın adı, koşulların kendi aralarındaki sırası, bir nesnenin yollarının kendi aralarındaki sırası.
- `layout` ve `drill` var olmayan bir aşamayı adlandırabilir: anlatımdır, aşama silinince tanım okunamaz olmasın.

### §5.3'te belirsiz ya da yanlış çıkanlar

1. **Denemenin "hiçbir şey uğramıyor" denetimi hiç düşemezdi:** `check.py` nesnenin kendi yolunu da "uğrayan yol" sayıyor, yolu olmayan nesne ise zaten reddediliyor. Model yalnız başka nesnelerin yollarını sayar. Üç tanım bu hâliyle de geçiyor.
2. Aynı kural, yalnız bir ölçünün ya da `late.after`'ın okuduğu nesneyi de reddeder (aşaması ve ondan geçen yol yoksa). Metne uyuldu; ama aşaması olmayan bir belgenin vade tarihi böyle yazılamaz.
3. Örnekte onayın alanı `digest`; profilde ve burada `definition`. Örnek bir arada geçerli de değil: `workorder`, `receipt`, `invoice` nesneleri yok, `snapshots` izlenmeyen nesnede.
4. Aynı akışta `snapshots` ile öbür türlerin birlikte olması yasak değil. İkisi de izlenen nesneyi sayarsa bir nesne iki aşamada görünür; A1.2'den önce karar ister.
5. Giriş anı olmayan bir `snapshots` aşamasına `late` yazılabiliyor; hesaplanacak bir şey yok. Bu da A1.2'den önce.
6. Hiçbir yolun kullanmadığı bağ ve hiçbir aşamanın kullanmadığı günlük kabul ediliyor, ama özete giriyor.
7. Aynı anahtar bir YAML dosyasında iki kez yazılırsa okuyucu sonuncuyu alır, öncekini söylemeden bırakır. Profil dosyalarında da böyle.

**Sonradan (aynı gün, §5.3'e eklenen üç kural üzerine):** model artık 2, 4 ve 5'i de kurala göre tutuyor: `snapshots` aşaması başka türle aynı akışta reddedilir, `snapshots` aşamasına `late` reddedilir, bir ölçünün ya da `late.after`'ın okuduğu nesne kabul edilir (yolu yine gerekir). Her biri testli; üç dünya tanımı yine yükleniyor.
Boşluk kuralı profilden artık açık adıyla alınıyor (`even_spacing`, eskiden `_normal`); davranış ve özetler aynı.

**Sıradaki:** A1.2.

## 2026-12-22 — A1.1 öncesi: taslak biçimin beş açığı kapatıldı (deneme)

A1.0'ın bıraktığı beş soru (izlenen nesne, aşama sırası, günlüğün kolonları, satır tablosundan geçen bağ, `late.after`) kural 11'e göre önce denendi: iki dünyanın üç akışı düzeltilmiş biçimde yazıldı (`spike/format/`) ve ürün kodu olmayan bir denetimden geçti. Çıktı `evidence/format-check.txt`: üçünde de "nothing left to guess".

**Denemenin gösterdiği:** bir nesnenin izlenen nesneye yolu tahmin edilemiyor. Tedarikte üretimden siparişe en kısa yol sevkiyat üzerinden (2 bağ), doğrusu hammadde hareketi ve mal kabul üzerinden (3 bağ); sevkiyatın ise iki yolu da geçerli. Bu yüzden yol tanımda yazılır (`via`).

**Kararlar** `ANALIZ.md` §5.3'teki tabloda; sahibin onayına açık. Yollar hakem sorgularının join'leriyle elle karşılaştırıldı, aynı.

**Denenmedi:** biçim henüz hiçbir sayı üretmedi (A1.2). A1.0'ın veride olmayan durumları burada da yok.

PR #15 `main`'e değil `feat/a0.3-flows-plan`'a birleşti (PR #14'ten 13 saniye sonra); A1.0'ı `main`'e PR #16 taşıyor. Konsoldan dashboard işini PR #17. Bu dal `main`'i hedefler.

## 2026-12-22 — A3.0: Superset Truejoin üzerinden okuyor (deneme)

Sahibin sorusu: Superset proje içine alınabilir mi, ve geçiş nasıl pürüzsüz olur. Kural 11 gereği önce denendi; ürün kodu değişmedi.

**Koşan:** Apache Superset 6.1.0 (kendi sanal ortamı, Python 3.11), Truejoin kaynaktan (`main` @ `d84e1a0`), PostgreSQL 16, `docker/smoke/init.sql`. Sürücü ve yapılandırma `spike/superset/`.

**Görülen** (kanıt `evidence/`, anlatım `ANALIZ.md` §3b): aynı kayıtlı grafik `ayse`'ye 350,00, `burak`'a 999,00 verdi; `tc_kimlik` maskeli geldi; anahtarı olmayan kullanıcı 401 aldı; Truejoin'in denetim kaydında her okuma soranın adıyla.

**Bulunan açık:** Superset'in sonuç önbelleği açıkken varsayılan ayarla `burak`, `ayse`'nin 350'sini önbellekten aldı. Yalnız `CACHE_IMPERSONATION` yetmedi; bağlantıda `impersonate_user` ile birlikte açılınca 999 geldi.

**Tek süreç olmaz:** Superset `sqlglot<29`, `pyarrow<19`; Truejoin `sqlglot>=30`, `pyarrow>=25`.

**Denenmedi:** kimliğin anahtar tablosu olmadan taşınması, gömülü panel, zaman dilimi ve tarih filtreleri, SQL Lab, raporlar, yük.

**Sonuç:** A3 bu yola göre yeniden yazıldı (A3.1–A3.8); G24–G27 eklendi; ADR taslağının 9. maddesi değişti. Platform yönü (Superset kurulumun parçası, her okuma Truejoin'den) sahibin kararı: `ANALIZ.md` §8.
## 2026-12-22 — A1.0: zincirli iki dünya (`feat/a1.0-flow-worlds`)

Yalnız test ve plan belgesi; `truejoin/` değişmedi.

**Yapılan:** `tests/flows/fixtures/{tedarik,musteri}/` (şema, veri, akış tanımı, beklenen sayılar), yükleyici ve testler. Sayılar satırlardan elle çıkarıldı, sonra sorgular çalıştırıldı: hakem sorguları ve tuzaklar ilk çalıştırmada elle hesaplananla aynı çıktı, düzeltilen sayı olmadı. Testler ilk seferde geçtiği için ters yönden de denendi: veride, beklenen sayıda ve tanımda birer değişiklik (dört deneme) her seferinde ilgili testleri düşürdü.

**Gerçek motor:** tedarikin bütün sorguları geçici bir PostgreSQL 16'da aynı sayıları verdi. MySQL/MariaDB bu ortamda yok; müşteri dünyası yalnız DuckDB'ye çevrilerek çalıştı.

**Yasak kelime testi:** akış kodunun dokuz yolu eklendi (henüz yoklar, test geçiyor). `truejoin/domain/flows/flow.py` ve `truejoin/ports/flow_sql.py` içine birer ürün kelimesi konunca test ikisini de adıyla söyleyip düştü; silinince geçti. `res_partner` listeye alınmadı: `application/dashboards/drafting.py`'nin bir açıklamasında örnek olarak geçiyor.

**Seçilen varsayılanlar** (sahibin onayına açık):

- **Akış tek bir nesneyi izler ve onu sayar:** tedarikte satınalma siparişi, müşteride aday. Başka belgedeki aşama, o belge sayıldığında izlenen nesnenin durduğu yerdir. "Stokların toplamı = sayılan nesne" ancak böyle tutuyor; her aşama kendi belgesini saysaydı kısmi sevkiyat iki, toplu fatura bir sayılırdı.
- Aşamaya giriş, orada sayılan **ilk** belgenin anıdır (kısmi sevkiyatta ilk sevkiyat).
- Zincir ve tarih aşamaları yalnız ileri götürür: daha ileri bir aşamadan sonraya düşen tarih o aşamaya giriş sayılmaz. Geri yalnız günlük (`history`) götürür.
- İade ayrı bir son aşama. Tedarikte iptal edilen sipariş hiç sayılmaz (iptalin anı veride yok); müşteride günlük anı verdiği için `cancelled` bir aşama.
- Ay, yerel aydır; pencere sınırları veritabanının tuttuğu saatle (UTC) yazılır. Böylece sorguda saat çevirisi yok, sınırı veren taraf çevirir.
- Geç payının paydası aşamaya girmiş nesnelerdir; henüz girmemiş ama günü geçmiş olan sayılmaz.

**Planda belirsiz ya da eksik çıkanlar** (§5.2–5.4; A1.1'den önce karar):

1. Biçimde izlenen nesneyi söyleyen alan yok; §5.3'ün örneği `shipped` için `object: delivery` diyor ve neyin sayıldığı iki türlü okunuyor.
2. Aşamaların sırası yazılı bir anlam taşımıyor; burada dosyadaki sıra kullanıldı.
3. `history` için kolon alanı yok. Günlük bir nesne olarak yazıldı (`object`, `at`, `where`); eski değer tanımda hiç geçmiyor.
4. Satır tablosundan geçen bağ (sipariş–fatura) ancak satır tablosu da nesne olunca yazılabiliyor; A1.1 ise aşamasız nesneyi reddedecek. İkisi birlikte olmaz.
5. `late.after` kolonunun hangi nesneye ait olduğu belli değil: tedarikte siparişin, müşteride faturanın.
6. `clock_shift` §5.9'da "kaynaklar arası saat farkı"; gün kayması tek kaynakta da oluyor. A1.3'ün listesinde bu kontrol yok (A0.4'e bağlı).
7. `conserved` ve `stages_cover` satır koşulunun yanlışını göremez: nesne bütünüyle yanlış aşamaya geçince toplamlar yine tutuyor (iki tuzak).

**Denenmeyen durumlar:** aynı gün iki aşama (yalnız gün tutan bir tarih, aynı günün saatli kaydından önce görünür), kısmi iade, parça parça ödeme, yeniden açılan fırsata ikinci teklif, bir adaydan iki fırsat.

**Sıradaki:** A1.1, yukarıdaki 1–5 kararlaştırıldıktan sonra.

## 2026-12-22 — A0.3: plan ve deneme (`feat/a0.3-flows-plan`)

Yalnız belge ve `spike/`; ürün kodu değişmedi.

**Ölçülen** (ayrıntı `ANALIZ.md` §3, ham sonuç `spike/results.jsonl`): konsolun CSP'si kopyalanmış bir sayfada beş kütüphane, SVG ve Canvas'ta hareket eden jeton, `fetch` ile olay akışı, başka kökenden iframe; ayrıca düz bir katmanlı yerleşimin ELK ile karşılaştırması. Ortam: headless Chrome 159, iki çekirdek, GPU yok.

**Karar önerileri** (ADR 18 taslağında, kabul edilmedi): ekran konsolda, Superset derinleşme için; yerleşim sunucuda ve tanımla saklanır; canlı değer süreç içi yayın ve `fetch` ile okunan olay akışı; jeton bir satır değil, bir sayı.

**Yolda bulunan:** PR #13 (`claude/nice-brown-ona86s`) `main`'e değil `feat/f5.7-unseen-result`'a birleşmiş, o dal PR #12 ile `main`'e girdikten dört dakika sonra. Konsoldan dashboard işi (sekiz commit, `86d39dc`) `main`'de yok. Bu dal `main`'den açıldı ve o işe dokunmuyor.

**Sahibin kararı (2026-12-22):** yalnız izin verici açık kaynak lisanslı bileşen. ELK (EPL-2.0 OR GPL-3.0-or-later) ürüne girmez; yerleşim kendi kodumuz, yedek dagre (MIT). `TODO.md` kural 8, `ANALIZ.md` G18, ADR taslağı madde 8.

**Denenmedi:** akış tanımı herhangi bir veride (geliştirme dünyalarında zincir yok: A1.0), Superset'te gömme (A3.0), kaynağa yük (A4.6).

**Sıradaki:** A1.0, zincirli iki dünya ve elle hesaplanmış sayılar.
