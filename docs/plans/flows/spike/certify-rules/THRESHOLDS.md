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
