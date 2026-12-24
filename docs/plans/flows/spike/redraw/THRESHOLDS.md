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
