# Ön ayar dosyaları: bozuk, büyük, bağ ya da iki kez yazılmış: eşikler

Yazıldığı an: 2026-12-23, ölçümden önce. Faz A1T'nin sonu kontrolünde kod incelemesi ve
güvenlik denetimi buldu; her biri kendi girdimle yeniden üretildi.

## Bugün (`main`, `e5bdc6e`)

| | Girdi | Olan |
|---|---|---|
| P1 | Firma klasöründe 5000 basamaklı onaltılık sayı içeren tek dosya | `flow presets` dökümle biter; paketteki `retail`'i adlandıran tanım da kontrol edilemez ("One bad file … takes nothing else down" tutmuyor) |
| P2 | İç içe birleştirme anahtarlı (`<<`) 549 baytlık dosya | listeleme 11,8 sn (487 bayt 1,35 sn; düzey başına 8 kat); boyut sınırı yok |
| P3 | Klasörde dışarıya giden iki bağ: hedefi olan ve olmayan | iki ayrı cümle: klasöre yazabilen, bir yolun var olup olmadığını öğrenir. Yol önce çözülüp sonra adıyla yeniden açılıyor (denetçi, dosya ile bağı değiştirerek 8528 listelemenin 151'inde dışarıdaki dosyanın metnini okuttu; bunu yeniden üretmedim) |
| P4 | `rules` altında aynı anahtar iki kez (`grace_days: 3`, `grace_days: 200`) | sessizce sonuncusu: 200 |
| P5 | Paketin ön ayar klasörü okunamıyor, firma klasöründe `production.yaml` var | firma dosyası paket adını alır (inceleyici gösterdi; bozuk kurulum ister) |
| P6 | `flow show` çıktısı (altı kuralın hepsi yazılı, `preset: acme`), `acme.yaml` silinmiş | yeniden kontrol ve onay "there is no preset called 'acme'" ile reddedilir; komutun yardımı "the file it can be certified from again" der |
| P7 | 12 karakterlik özeti aynı iki tanım (denetçi 2^26 özetle buldu; yeniden üretmedim) | derlenmiş cümleler önbelleği ve saklanan dosyanın adı bu 12 karaktere bakıyor: ikincisi birincinin cümleleriyle yargılandı, tek tablolu durumda biri ötekinin dosyasının yerine geçti |

## Önerilen

- Ön ayar dosyası en çok 64 kB okunur; fazlası "çok büyük" diye reddedilir.
- Ön ayar dosyasını okuyan yükleyici takma adı (`&`, `*`), birleştirme anahtarını (`<<`) ve iki
  kez yazılmış anahtarı reddeder. İki kez yazılmış anahtar akış tanımında da reddedilir.
- Dosya bir kez açılır (çözülen yol, bağ izlenmeden), açılan şeyin düz dosya olduğuna bakılır,
  ondan okunur. Klasörde bitmeyen her bağ aynı cümleyi alır.
- Bir dosyanın getirdiği her şey (çok uzun sayı dahil) o dosyanın reddi olur.
- Paketin klasörü okunamıyorsa hiçbir ön ayar çözülmez.
- Tanım altı kuralın hepsini kendi yazıyorsa, adlandırdığı ön ayar yerinde olmasa da kontrol ve
  onay yapılır; olmadığı söylenir, her kuralın kaynağı `definition` olur.
- Önbellek tanımın tam özetiyle anahtarlanır; saklanan bir dosya, tam tanımı başka olan bir
  akışın yerine yazılmaz.

## Eşikler (yükleyici ve sınır denemesi için)

- **R1.** Paketteki üç ön ayar ve denemelerin firma ön ayarları (`spike/presets/firm`,
  `spike/presets/packaged`, `spike/tuning/presets`) sıkı yükleyiciyle bugünküyle aynı okunur.
- **R2.** P2'nin dosyaları (4, 6, 7, 8 düzey) ve 300 MB'lık bir dosya 0,5 saniyenin altında
  reddedilir; reddin metni dosyanın içinden bir şey taşımaz.
- **R3.** P4 reddedilir ve hangi anahtarın iki kez yazıldığını söyler.
- **R4.** Depodaki bütün akış tanımları (`tests/flows/fixtures`, `docker/smoke/flows`,
  `scripts/demo`, `docs/plans/flows/spike`) iki kez yazılmış anahtarı reddeden yükleyiciyle
  bugünküyle aynı tanımı verir: hiçbiri reddedilmez.
- **R5.** En büyük gerçek ön ayar dosyası 64 kB'ın yirmide birinden küçüktür (sınır kimseyi
  sıkmaz).

## Karar kuralı (ölçümden önce)

R1 ya da R4 tutmazsa o kısım (takma ad reddi ya da tanımda iki kez yazılmış anahtar reddi)
yapılmaz, raporda bırakıldı diye yazılır. Kalanı yapılır.

## Sonuç (2026-12-23, `trial.py`, çıktı `evidence/preset-files-trial.txt`)

Bugünkü davranışın çıktısı: `evidence/preset-files-today.txt` (P2, P3, P4; kendi girdilerim).

| Eşik | Sonuç |
|---|---|
| R1 | **tuttu**: depodaki 20 ön ayar dosyasının 20'si aynı okundu |
| R2 | **tuttu**: 4–12 düzeyli dosyalar ve 300 MB'lık dosya 0,001 saniyenin altında reddedildi; ret metni dosyadan bir şey taşımıyor |
| R3 | **tuttu**: "writes the key 'grace_days' twice" |
| R4 | **tuttu**: depodaki 9 akış tanımının 9'u aynı okundu, hiçbiri reddedilmedi |
| R5 | **tuttu**: en büyük ön ayar 434 bayt; sınırın yirmide biri 3276 bayt |

Karar kuralına göre önerilenin hepsi yapılır. Denenmeyen: dosya ile bağın okuma sırasında
değiştirilmesi (P3'ün yarışı) ve 12 karakterlik özet çakışması (P7); ikisi de yapımın
testlerine bırakıldı.

## Yapımın eşikleri (yapımdan önce, 2026-12-23)

- **Y1.** Önce başarısız olan testler: P1 (çok uzun sayı, `preset:` ve `extends:` altında da),
  P2, P3'ün iki cümlesi, P4, P5, P6. Her birinde öteki ön ayarlar kullanılır kalır.
- **Y2.** P1–P2'nin dosyaları varken `flow presets` 0 ile çıkar, bozuk dosyayı nedeniyle sayar;
  paketteki bir ön ayarı adlandıran tanım kontrol edilir. Her ret 1 saniyenin altındadır.
- **Y3.** P3: klasörde bitmeyen her bağ (hedefi olsun olmasın, döngü olsun) aynı cümleyi alır.
  Dosya bir kez açılır; okuma sırasında dosya ile bağı değiştiren bir test 2000 listelemede
  dışarıdaki dosyadan tek karakter okutamaz.
- **Y4.** P5: paketin klasörü okunamıyorken hiçbir ön ayar çözülmez; neden söylenir.
- **Y5.** P6: altı kuralın hepsini yazan tanım, ön ayarı yokken kontrol edilir ve onaylanır;
  özet aynıdır, kaynakların hepsi `definition`, ön ayarın olmadığı söylenir. Bir kuralı eksik
  olan tanım bugünkü gibi reddedilir.
- **Y6.** P7: aynı 12 karakterli iki tanım (testte özet işlevi kısaltılarak kurulur) birbirinin
  cümleleriyle yargılanmaz; biri ötekinin dosyasının yerine yazılmaz, neden söylenir.
- **Y7.** Depodaki bütün ön ayarlar ve tanımlar bugünküyle aynı okunur; hiçbir sayı, cümle ve
  özet değişmez. Bütün takım, ruff, biçim, mypy, belge derlemesi yeşil.

## Yapım (2026-12-23, dal `fix/preset-files-hardening`)

Ölçülenler ve Y1–Y7'nin sonucu: `evidence/preset-files-build.txt`. Önerilenin hepsi yapıldı.
Yapımda denemeden ayrılan ya da ona eklenen yerler:

- **İki kez yazılmış anahtar okunurken aranıyor, değer kurulurken değil.** Denemenin yükleyicisi
  değer kurulurken bakıyordu; birleştirme anahtarı, birleştirdiği eşlemeyi yerinde değiştirdiği
  için, başka yere birleştirilmiş bir eşleme sonradan "iki kez yazılmış" sanılabilirdi. Depodaki
  dokuz tanımın hiçbiri birleştirme anahtarı kullanmadığından R4 bunu göstermezdi.
- **Bağlar klasörün içinden adım adım izleniyor, dışarıya hiç bakılmıyor.** Yalnız "nerede bitiyor"
  diye bakmak yetmiyordu: `../yol/../klasör/dosya.yaml` diye yazılmış bir bağ, `yol` varsa
  izleniyor, yoksa reddediliyordu; P3'ün sızdırdığı bilgi buradan da çıkıyordu.
- **Dosya klasörden başlayarak, her adımda bağ izlenmeden açılıyor.** Yalnız son adıma bakmak,
  aradaki bir klasörün bağ ile değiştirilmesini kaçırırdı.
- **Paketin klasörü listelenemeyince `importlib` "böyle paket yok" diyor** (`OSError` değil);
  o da "klasör okunamadı" sayılıyor.
- **Aynı 12 karakterli ikinci tanım, akışın adı aynı olsa da reddediliyor.** Elle değiştirilmiş ya
  da okunamayan dosyanın yerine, kendi tanımı bugünkü gibi yeniden yazılır.
- **Altı kuralı yazan tanım, ön ayarı yalnız yokken değil, bozukken de** onaylanır: ondan bir şey
  alınmıyor.
- **Açma iki yolla.** Dikkatli açma `O_NOFOLLOW`, `O_DIRECTORY`, `O_NONBLOCK` ve `dir_fd` ister;
  Windows'ta yoklar ve ilk hali orada firmanın her dosyasını reddederdi. Hangisinin kullanılacağına
  modül yüklenirken bir kez bakılıyor; çağrılar yoksa düz açma: aynı yargı, düz dosya mı diye
  açmadan önce ve sonra bakma, aynı 64 kB. Eksik kalan yalnız, yargı ile açma arasında dosyanın bağ
  ile değiştirilmesi. İki yol, değişime bağlı olmayan 14 bozuk dosyada aynı sözü veriyor. Paketin
  kendi ön ayarları ikisinden de geçmiyor (`importlib.resources` ile açılıyor), ikisinde de
  kullanılıyor. Windows'un kendisinde koşulmadı.
- **Paketin klasörü okunuyor ama içinde hiç ön ayar yoksa** o da okunamamış sayılıyor (P5). Üçünden
  biri ya da ikisi eksikse bu görülmez.
- **Saklanan akış dosyasında iki kez yazılmış anahtar** da reddediliyor: dosya okunamayan dosyadır.
