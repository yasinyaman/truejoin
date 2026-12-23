# İnce ayarlar (G28, A1T.0): denemeden önce yazılan eşikler ve el sayıları

2026-12-23. `ANALIZ.md` §5.11'deki aday ayarların her değeri için iki dünyada sayılar elle çıkarıldı
(`hand.yaml`, bu dosyayla birlikte, denemeden **önce** commit edildi). Deneme, ürünün derlediği sorgunun
**tek bir adımını** değiştirerek aynı sayıları kurar ve karşılaştırır.

## Denenen ayarlar ve değerleri (ilk yazılan bugünkü davranış)

| Ayar | Değerler | Değişen adım |
|---|---|---|
| `entry` | `first` / `last` | `firsts` |
| `backdated` | `dropped` / `kept` | `kept` |
| `re_entry` | `ignored` / `counted` | `entries` |
| `days` | `elapsed` / `calendar` | `timed` |
| `due_day` | `start` / `end` | `limits` |
| `grace_days` | `0` / `2` / `5` | `limits` |
| `shared` | `by_line` / `equal` / `undivided` | `documents` (her bağın `part`'ı) |

Denenmeyen: `days: business` (firmanın takvimi gerekir), denetim eşikleri (sayı değiştirmez; kurulum ayarı).

## Hangi sayılar

Her dünya için `expected.yaml`'ın anları ve pencereleriyle: `counted` ve `stock` (üç an), `inflow`,
`outflow`, `transitions`, `days` (iki pencere, bütün geçişler), her ölçünün `amount`'ı (üç an), her
gecikmenin `late`'i (iki pencere). Süreler ve paylar iki ondalığa yuvarlanır.

## Eşikler

- **D1 (varsayılan).** Hiçbir adım değişmeden bu sayı kümesi, ürünün bugün verdiğidir ve
  `expected.yaml`'ın tuttuğudur (testler tutuyor; deneme de varsayılanı kendi koşar).
- **D2 (el sayıları).** Her ayar değeri ve her dünya için: varsayılandan **farklı çıkan sayıların kümesi,
  `hand.yaml`'da yazılanla birebir aynı** olmalı ve değerleri tutmalı. Fazladan değişen ya da eksik kalan
  bir sayı "tutmadı"dır.
- **D3 (sınanmış olmak).** Her değer en az bir dünyada en az bir sayıyı değiştirmeli. Dünyaların tutmadığı
  durum için deneme dünyaya **bir satır** ekler ya da değiştirir (hangisi `hand.yaml`'da yazılı); o zaman
  değişmiş dünyada varsayılanın ne verdiği de elle yazılıdır.
- **D4 (tek adım).** Her değer, derlenmiş sorgunun adı verilen tek adımının değişmesiyle kurulabilmeli;
  sorgu sayısı değişmemeli. Birden çok adım gerekiyorsa öyle yazılır.
- **D5 (biçim).** Elle yazılmış üç ön ayar (`presets/`: üretim, perakende, hizmet) ve bir tanımın `rules`
  bloğu şu sırayla çözülür: varsayılanlar → sektör ön ayarı → firmanın ön ayarı → tanım. Çözüm sonunda
  her ayarın kapalı kümesinden tek bir değeri olmalı (tahmin edilecek bir şey kalmamalı); bilinmeyen
  ayar ya da küme dışı değer reddedilmeli; aynı çözülmüş kurallar nereden gelirse gelsin (ön ayardan ya
  da tanımdan) **aynı özeti**, farklı kurallar **farklı özeti** vermeli; `rules` yazmayan tanımın özeti
  bugünküyle **aynı** kalmalı (onaylı akışlar onaylı kalsın).

Tutmayan değer "tutmadı" diye yazılır ve yapılmaz.
