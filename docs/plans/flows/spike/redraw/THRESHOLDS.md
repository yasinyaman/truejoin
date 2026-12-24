# Konumu saklamak (A2.3) — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Plan: sürükle ve "konumu sakla", `PUT {api_prefix}/flows/{ad}/layout` (`admin`); onayı düşürmez; denetim kaydına yazılır. Bu, ekranın ve akış rotalarının **ilk yazan işlemi**dir.

## Sorun

Saklanan konum nereye yazılır? İki yol var ve ikisi de `FlowStore`'a tek bir işlem ekler ("bu akışın çizimini değiştir"); fark dosyadadır.

| | Yol |
|---|---|
| **R** (yeniden yaz) | Onaylı akışın dosyası, yalnız `layout` bölümü değişmiş olarak yeniden yazılır (`store.save`, `saved_at` ve öbür her şey olduğu gibi). Portun bugünkü sözü buna izin veriyor: "konumu değişen ve başka hiçbir şeyi değişmeyen akış, saklananın yerini alır" |
| **S** (yan dosya) | Onaylı dosyaya dokunulmaz. Saklanan konumlar onun yanında, deponun kendi adıyla ayrı bir dosyada durur (`<ad>.layout.json`); depo okurken onaylı dosyadaki konumların üstüne koyar |

Denemede paketin kodu değişmez: iki yol da betikte, `FileFlowStore`'un üstüne yazılır (`trial.py`). Akış: tedarik dünyasının `supply-chain` akışı, yerleriyle, testlerin sorduğu gibi (DuckDB).

## Eşikler

| | Eşik |
|---|---|
| D1 | **Onay düşmez.** Bir konum saklandıktan sonra akışın özeti, onayı (kim, ne zaman, kabul edilenler, tanım), parmak izi, `saved_at`, kuralların kaynağı ve geçtiği paylar ne idiyse odur; `/metrics` yanıtı (haziran) harfi harfine aynıdır; bakış (`GET …/flows/{ad}`) yeni konumu gösterir |
| D2 | **Onaylanan dosya.** S'de onaylı dosyanın baytları değişmez. R'de dosya değişir; değişen satırların hepsi `layout:` bölümünün içindedir. R başka bir satırı değiştiriyorsa R yol olarak reddedilir |
| D3 | **Yeniden onayla yarış.** Sıra: saklama akışı okur → bu arada komut aynı adla başka bir tanımı onaylar (yenisini yazar, eskisini siler) → saklama yazar. Sonunda o adın **tek** onaylı tanımı kalmalı ve o yeni tanım olmalı; `/flows` listesinde ad bir kez görünmeli |
| D4 | **Geri alınabilir.** Saklanan konum silinince bakış, onaylandığı andaki konumları harfi harfine verir |
| D5 | **Yeniden onay taşır.** Konum saklandıktan sonra aynı adla değişmiş bir tanım onaylanınca, adı süren aşamalar ve yerler saklanan konumlarında kalır |
| D6 | **Bozuk kayıt akışı düşürmez (yalnız S).** Yan dosya okunamıyorsa, sayı olmayan bir konum, akışta olmayan bir ad ya da 64 kB'tan büyük bir içerik taşıyorsa bakış onaylı konumları (ya da geçerli olanları) verir ve akış onaylı kalır; elle değiştirilmiş yan dosya akışı "elle değiştirilmiş" yapmaz |
| D7 | **Ucuz.** Elli aşamalı akışta bir saklama, yirmi denemenin ortancasında 50 ms'yi geçmez |

## Hangisi yapılır (ölçümden önce yazıldı)

- R hepsini tutarsa R yapılır: yeni bir dosya türü gerekmez.
- R, D2'yi ya da D3'ü tutmaz ve S hepsini tutarsa S yapılır.
- İkisi de tutmazsa hiçbiri yapılmaz; bulgu sahibe gider.

## Denenmeyecek (yapımda testle tutulacak ya da sahibin kararı)

- Kimin saklayabileceği: plan `admin` diyor; rotaların komşuları (anahtarlar, ayarlar) da öyle. Satır kuralı olan çağıran her akış rotasında olduğu gibi reddedilir; maskeli bir sütunu okuyan akışı okuyamayan, çizimini de değiştiremez.
- İsteğin denetimi (akışta olmayan ad, sayı olmayan konum, aynı hücrede iki kutu, yeri olmayan akışa yer konumu): yapımda, önce başarısız testlerle.
- Denetim kaydının biçimi; iki yöneticinin aynı anda sürüklemesi (son yazan kalır); sürüklemenin kendisi ve klavyeyle taşıma (ekran işi).
- Windows; ağ dosya sistemleri; aynı anda iki sunucu süreci.

## Sonuç (2026-12-24; `evidence/redraw-trial-1.txt`, `-2.txt`)

Tedarik dünyası, DuckDB, rotalar testlerin sorduğu gibi; paketin kodu değişmedi. İki kez koşuldu.

| | R (dosyayı yeniden yaz) | S (yan dosya) |
|---|---|---|
| D1 onay düşmez | tuttu | tuttu |
| D2 onaylanan dosya | tuttu: 4 satır değişti, `layout` dışındaki her şey aynı | tuttu: dosya baytı baytına aynı |
| D3 yeniden onayla yarış | **tutmadı**: adın **iki** onaylı tanımı kalıyor (komutun sildiği eski tanım geri yazılıyor). Ad yeni tanımı okuyor, çünkü eski dosya eski `saved_at`'iyle yazıldı; saklama anının saatiyle yazılsaydı ad **silinen eski tanımı** okurdu | tuttu: onaylı dosya gitmişse saklama reddediliyor; tek tanım kalıyor |
| D4 geri alınabilir | tuttu (bu dünyada: konumlar boşaltılınca tanımın sırasından çıkan yerleşim, onaydaki yerleşimle aynı çıktı; genelde aynı olmak zorunda değil, onaydaki yerleşim verinin geçişlerine de bakar) | tuttu: yan dosya silinir, onaylı dosyadaki konumlar olduğu gibi durur |
| D5 yeniden onay taşır | tuttu | tuttu |
| D6 bozuk kayıt | — | tuttu: altı kullanılamaz kayıtta bakış onaylı konumları verdi, akış onaylı kaldı; yarısı geçerli kayıtta geçerli olan kullanıldı |
| D7 ucuz (≤ 50 ms) | **tutmadı**: 177 ve 174 ms | **tutmadı**: 100 ve 77 ms |

**D7'nin ölçümü.** Yazdığım ölçüm saklamayı, saklanan akışı geri okumakla birlikte saydı; eşik yalnız saklamayı söylüyordu. Ayrıştırılmış ölçüm birinci koşudan sonra eklendi (önceden yazılmış bir eşik değildir): elli aşamalı akışın saklanan dosyasını okumak 34–46 ms sürüyor ve bunu her istek zaten yapıyor; yazmanın kendisi R'de 84 ms (akış yeniden yazılıyor ve yazmadan önce bir kez daha okunuyor), S'de 0,5 ms. Bir saklama isteği = bir okuma + yazma sayılırsa S 35 ms, R 130 ms eder. Yazıldığı gibi ölçülen D7'yi ikisi de tutmadı; bunu değiştirmiyorum.

**Yan bulgu (bu işin dışında).** Her istek saklanan bütün akış dosyalarını yeniden okuyup doğruluyor (`Flows.kept` → `store.all`); elli aşamalı tek akışta 34–46 ms. Akış sayısıyla doğru orantılı büyür. Faz sonu denetimine not.

**Karar kuralına göre.** R, D3'ü tutmadı. S, D7 dışında hepsini tuttu; D7 yazıldığı gibi ölçüldüğünde S'de de tutmadı. Kural "ikisi de tutmazsa bulgu sahibe gider" diyor: yapılmadı, sahibe götürüldü. Öneri S'dir: onaylanmış dosyaya hiç dokunmaz, yarışta yanlış bir durum bırakmaz, geri alması tamdır ve yazması yarım milisaniyedir.

## Denenmeyenler

- Yukarıda yazılanlar (kimin saklayabileceği, isteğin denetimi, denetim kaydı, iki yöneticinin aynı anda sürüklemesi, sürüklemenin kendisi, Windows, ağ dosya sistemleri, iki sunucu süreci).
- S'de daha dar yarış (onaylı dosya, saklamanın bakışı ile yazması arasında gider): yanında akışı olmayan bir kayıt kalır. Denemede böyle bir kayıt elle bırakıldı: hiçbir şey onu okumuyor, ad yeni tanımı okuyor. Kalan dosyayı kimin sileceği yapımda belirlenecek.
- Yan dosyanın yedeklenmesi ve taşınması: onaylı dosyayla birlikte kopyalanmazsa saklanan konumlar gider, akış onaylandığı gibi çizilir.
