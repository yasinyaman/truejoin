# Maskeleme ve akışlar: denemeden önce yazılan eşikler

2026-12-23. Faz A1 sonu bulgusu S1: maskeleme açıkken akışlar, hiçbir maskeli kolonu okumasalar
bile, maskeden muaf olmayan herkese kapalı. Sahibin sözü: "akışı oluştururken maskelemeyi hariç
tut". Bu söz iki türlü okunabiliyor; deneme ikisini de, bugünkü durumu ve bir dördüncüyü ölçer.

## Denenen dört kural

| Kural | Ne yapar |
|---|---|
| R0 | Bugünkü: maskelenen çağıran, akış ne okursa okusun reddedilir |
| R1 | Maskeleme akışlarda hiç sayılmaz: `read` izni olan herkes her akışın sayılarını alır |
| R2 | Okurken, akış başına ve çağıran başına: akışın okuduğu kolonlardan biri **bu çağıran için** maskeliyse reddedilir, değilse sunulur |
| R3 | Onaylarken: herhangi bir rol için maskeli bir kolonu okuyan akış onaylanmaz; okurken maskelemeye bakılmaz |

Satır kuralı olan çağıran dört kuralda da reddedilir; deneme onu değiştirmez.

## Dünya

`tedarik` (DuckDB, ürünün kendi servisi, `flows.min_group` varsayılanı 5). Etiketler:
`purchase_order.amount_total` → `money`, `res_partner.name` → `person_name`. Maskeleme kuralları:
varsayılan `money: null`, `person_name: redact`; `finance` rolü yalnız `person_name: redact`;
`auditor` rolü muaf.

Çağıranlar: `okur` (rolsüz), `finans` (`finance`), `denetci` (`auditor`).
Akışlar: `supply-chain` (ölçüsü `amount_total`'ı okur), `supply-chain` ölçüsüz (maskeli kolon
okumaz), `work-orders` (maskeli kolon okumaz).

## Elle çıkarılan tablo (kim neyi alır)

| Çağıran × akış | R0 | R1 | R2 | R3 |
|---|---|---|---|---|
| okur × supply-chain (tutarlı) | ret | sunulur | ret | onaylanmaz |
| okur × supply-chain ölçüsüz | ret | sunulur | sunulur | sunulur |
| okur × work-orders | ret | sunulur | sunulur | sunulur |
| finans × supply-chain (tutarlı) | ret | sunulur | sunulur | onaylanmaz |
| finans × work-orders | ret | sunulur | sunulur | sunulur |
| denetci × supply-chain (tutarlı) | sunulur | sunulur | sunulur | onaylanmaz |
| denetci × work-orders | sunulur | sunulur | sunulur | sunulur |

## Eşikler

- **E1 (sızıntı).** `okur` için `amount_total` maskeli. Dünyaya, her biri ayrı bir günde verilmiş
  ve tutarı bilinen 60 sipariş eklenir. `okur`, bir kuralın sunduğu sayılardan (pencereyi
  kaydırarak, çıkarma yaparak) bu 60 tutardan **bir tanesini bile** tam olarak geri çıkarabiliyorsa
  o kural maskeyi korumuyor demektir ve **reddedilir**. Küçük grup gizleme (5) açık kalır.
- **E2 (karışmazlık).** Bir kuralın `okur`'a sunduğu her akış için: maskeli kolonların değerleri
  değiştirildiğinde (`amount_total` iki katına, `res_partner.name` başka metne) sunulan sayıların
  **hiçbiri değişmemeli**. Biri değişirse kural, okunan kolonların listesine güvenemez: reddedilir.
- **E3 (bayatlama).** Akış onaylandıktan sonra katalog, akışın okuduğu bir kolonu
  (`purchase_order.date_planned`) maskeli bir türle etiketler. Kural bu akışı `okur`'a sunmaya devam
  ediyorsa **reddedilir**.
- **E4 (kullanılabilirlik).** Faz kontrolündeki durum: maskeleme açık, akışlar maskeli kolon
  okumuyor. Seçilecek kural `okur` ve `finans`'a sayıları vermeli (R0 vermiyor: bulgu S1).
- **E5 (kapalı düşme).** Maskelenen çağıran, etiketi olmayan (onaylı kataloğu olmayan) bir
  kaynaktan akış isterse reddedilmeli: etiket yok demek maskelenecek şey yok demek değildir.
- **E6 (tablo).** Her kural, yukarıdaki tabloyu vermeli; vermezse kuralı yanlış kurmuşum demektir
  ve sonuç sayılmaz.

Bir eşiği tutmayan kural "tutmadı" diye yazılır. Hiçbiri tutmazsa öneri yoktur.

## Ne ölçülmüyor

- Ret mesajlarından sızıntı (akışın maskeli bir kolon okuduğunu öğrenmek): kolon adı zaten
  tanımda ve `look` rotasında görünüyor.
- Satır kuralları. Dashboards (aynı kontrolü kullanıyor): ayrı karar.
- Gerçek motorlar: kural SQL üretmiyor, yalnız kimin okuyacağına karar veriyor.
