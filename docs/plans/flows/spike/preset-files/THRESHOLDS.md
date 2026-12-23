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
