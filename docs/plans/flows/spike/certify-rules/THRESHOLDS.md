# Onaylayan, hangi kurallarla onayladığını görmeli: eşikler

Yazıldığı an: 2026-12-23, ölçümden önce. Faz A1T'nin sonu kontrolünde güvenlik denetimi buldu;
kendi ön ayarım ve değerlerimle yeniden üretildi.

## Bugün (`main`, `e5bdc6e`)

- `flow check` kuralları ve kaynaklarını yazar; `flow certify` yazmaz. Firma ön ayarı kontrol
  ile onay arasında değişirse (benim örneğim: `grace_days` 2 → 45, `entry: last`,
  `backdated: kept`) onay yalnız "Certified by …" ve başka bir özet (`86ff783833c5` →
  `dd10ce62ec2a`) söyler.
- `backdated: kept` iken `order_holds` hiçbir payda durdurmaz. Aşamaları yanlış sırada bir tanım
  (teslim, kabulden önce) `kept` yokken "Not certified: order_holds" ile reddedildi; ön ayar
  `backdated: kept` deyince aynı tanım `--accept` olmadan onaylandı. Yani ön ayar klasörüne
  yazabilen biri, onaylayanın adıyla kabul etmesi gereken tek durdurmayı kaldırabiliyor.
- Onayın denetim olayı ve saklanan dosya, hangi kurallarla ve hangi paylarla onaylandığını
  söylemez (paylar: `settings.flows.checks.*`; 1 / 1 yapılınca 11'de 7'si geri giden tanım
  durdurulmadan onaylandı).

## Adaylar

| Aday | Ne yapar |
|---|---|
| **M0** | Bugünkü |
| **M1** | `certify` da, bir şey saklanmadan önce, altı kuralı kaynaklarıyla ve aynı addaki onaylı akıştan farkını yazar; varsayılan olmayan kurallar, ön ayarın adı ve varsayılan olmayan paylar onayın kaydına ve akışın yanına yazılır |
| **M2** | M1, ve `kept` iken de `order_holds` paya göre derecelenir (`warn_share`'den `WARN`, `stop_share`'den `STOP`): çoğu geri giden bir tanım `--accept order_holds` ister; yalnız cümlesi değişir ("sayılır") |

## Eşikler

- **N1.** Yanlış sıralı tanım, `kept` ön ayardan ya da tanımdan gelsin: `--accept` olmadan
  onaylanmaz; `--accept order_holds` ile onaylanır ve kabul kaydedilir.
- **N2.** İki dünyanın akışları, paketteki üç ön ayarın her biriyle ve `backdated: kept` ile,
  bugün olduğu gibi `--accept` gerekmeden onaylanır (yeni bir durdurma çıkmaz). Çıkan yeni
  `WARN` varsa hangi aşamada ve kaçta kaç olduğu yazılır.
- **N3.** Hiçbir sayı ve hiçbir özet değişmez: değişen yalnız kontrolün dediğidir.
- **N4.** `order_holds`'un `kept` iken bugün `info` dediği ama payı `stop_share`'in altında
  kalan durumlar `info` ya da `WARN` kalır; hiçbiri `STOP` olmaz.

## Karar kuralı (ölçümden önce)

M1 her durumda yapılır: onaylayanın görmediği bir kural onaylanmış sayılamaz. M2, N1–N4'ü
tutarsa yapılır; N2 tutmazsa (paketteki bir ön ayar örnek dünyada yeni bir durdurma çıkarırsa)
M2 yapılmaz, sahibine sorulur.

## Sonuç (2026-12-23, `trial.py`, çıktı `evidence/certify-rules-trial.txt`)

M2 pakete dokunmadan, derecelendirme işlevi deneme dosyasında değiştirilerek koşuldu.

| Eşik | M0 (bugün) | M2 |
|---|---|---|
| N1 yanlış sıra `kept` iken durur | tutmadı: iki dünyada da %100'ü geri giden tanım durdurulmadı | **tuttu**: `order_holds` durduruyor |
| N2 dünyaların akışları yeni durdurma almaz | – | **tuttu**: tedarik 8'de 1 (`info`), müşteri hiç; yeni `WARN` de çıkmadı |
| N3 sayı ve özet değişmez | – | koşulmadı, okunarak: değişen yalnız derecelendirme işlevi |
| N4 payın altındakiler `STOP` olmaz | – | **tuttu** |

İşlevin kendisi, `kept` iken (bugün / M2): 8'de 8 `info` / `stop`; 11'de 7 `info` / `stop`;
8'de 4 `info` / `stop`; 10'da 2 `info` / `warn`; 8'de 1 `info` / `info`.

Karar kuralına göre **M1 ve M2 yapılır**. Sahibinin görmesi gereken: bu, A1T.1'de yapılanı
sıkılaştırır. `backdated: kept` diyen ve girişlerinin yarısı ya da fazlası daha ileri bir
aşamadan sonra gelen bir tanım artık `--accept order_holds` ister.

N2'de paketteki üç ön ayardan `production` (`kept`, `entry: last`) koşuldu; `retail` ve
`services` `dropped` der, M2 onlara dokunmaz (okunarak). `work-orders` akışının yanlış sırası
yazılamadı (tek tarihli zincir aşaması var). İlk koşu
(`evidence/certify-rules-trial-first-run.txt`) denemenin kendi hatasıyla durdu: `blocking`'e
rapor yerine sonuç listesi verilmişti; işlevin tek başına sonuçları iki koşuda aynı.

## Yapımın eşikleri (yapımdan önce, 2026-12-23)

- **Y1.** Önce başarısız olan test: ön ayar kontrol ile onay arasında değişince `flow certify`,
  bir şey saklamadan önce altı kuralı kaynaklarıyla ve onaylı olandan farkını yazar; yanlış
  sıralı tanım, `kept` ön ayardan gelse de `--accept` olmadan onaylanmaz.
- **Y2.** `--accept order_holds` ile onaylanır; kabul, varsayılan olmayan kurallar, ön ayarın
  adı ve varsayılan olmayan paylar akışın yanında ve onayın denetim olayında durur; olayda SQL,
  sayı, yol ya da kaynak hatası yoktur. `flow show` bunları gösterir.
- **Y3.** İki dünyanın akışları, paketteki üç ön ayarın her biriyle `--accept` gerekmeden onaylanır.
- **Y4.** Hiçbir sayı, cümle ve özet değişmez (varsayılan yolun bayt testleri değişmeden geçer).
- **Y5.** Pay olarak `true` / `false` dosyada da konsolda da reddedilir; sayılar bugünkü gibi.
- **Y6.** Kılavuz, CHANGELOG ve CLAUDE.md yapılanı söyler; belge derlemesi yeşil.
- **Y7.** Bütün takım, ruff, biçim, mypy yeşil.

## Yapım (2026-12-23, kanıt `evidence/certify-rules-build.txt`)

M1 ve M2 yapıldı (`199321e`; önce düşen test `967d005`). Yedi eşiğin sonucu kanıt dosyasında,
ölçülenle birlikte.

- `flow certify` ön ayarları **bir kez** okur: yazdığı çözülmüş akışı onaya kendisi verir. İki
  kez okusaydı, yazdığı kural ile onaylanan kural arasında yine bir aralık kalırdı.
- Onayın neyle geçtiği akışın yanında, `passed_by` altında: ön ayarın adı, varsayılan olmayan
  kurallar, iki pay. Paylar varsayılan olsa da yazılır; yoksa "varsayılandı" ile "tutulmamış"
  ayrılamazdı. Denetim olayı yalnız varsayılan olmayanı söyler.
- Paylar varsayılan değilse `flow check` ve `flow certify` bunu da baştan yazar.
- `trial.py` artık M0'ı göstermez: değiştirdiği işlev M2'nin kendisi oldu. Çıktısı `61ec847`'ye
  ait ve duruyor.
