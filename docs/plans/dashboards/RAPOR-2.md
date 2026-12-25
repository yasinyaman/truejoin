# Ara rapor 2 — 2026-12-20

Dashboard keşfinin bugünkü durumu. Bütün rakamlar ölçülmüştür; nerede, nasıl ölçüldüğü yanında yazıyor.

## Tek cümleyle

Anahtar bildiren ya da metin anahtarlı şemalarda keşif 1–5 soruyla doğru profili çıkarıyor; anahtar bildirmeyen, sayı anahtarlı şemalarda kanıtlayamadığını soruyor ve 5–8 soruyla doğruya varıyor, ama bu ikinci sonuç görülmüş şemalarda ölçüldü.

## Ne ölçüldü

| Şema | Türü | Olgu | Tarih+ölçü | Kırılım (ilk 12'de) | Yanlış | Soru |
|---|---|---|---|---|---|---|
| Odoo dünyası | anahtar bildiriyor | 1. | 3/3 | 3/3 | yok | 2 |
| ERPNext dünyası | metin anahtar | 1. | 3/3 | 3/3 | yok | 3 |
| Gerçek Odoo 19 | anahtar bildiriyor | 2. | 3/3 | 2/3 | yok | 1 |
| Gerçek ERPNext | metin anahtar | 3. | 3/3 | 1/3 | yok | 5 |
| northwind | sayı anahtar, bildirim yok | 1. | 3/3 | 3/3 | yok | 5 |
| dolibarr | sayı anahtar, bildirim yok | 1. | 3/3 | 3/3 | yok | 7 |
| logo | sayı anahtar, bildirim yok | 1. | 2/3 | 3/3 | yok | 8 |

Soruları doğru profili bilen biri (ölçüm düzeneği) cevaplıyor; gerçek bir kullanıcıyla ölçülmedi.

## Bu rakamların sınırı

- Son üç şema **ayrılmış** şemalardı ve 2026-12-20'de bir kez, dondurulmuş keşifle çalıştırıldı: eşiklerin hiçbiri tutmadı (join %33, rol %44, kırılım %0, üçünde de işaretsiz yanlış). Yukarıdaki satırları o sonuçtan **sonra**, o şemalara bakarak yapılan değişikliklerle elde ettim. Yani "görülmemiş şemada tutuyor" diyemem.
- Görülmemiş şema için elimde ölçüm yok. Yeni şemalar gerekiyor.
- Gerçek ERPNext ve Odoo demo verisi küçük; kırılım eksiklerinin ikisi veriden kaynaklanıyor (tek değerli ürün grubu, hiç dolu olmayan bölge).

## Eşiklere göre (görülmüş yedi şema birlikte)

| Eşik | Durum |
|---|---|
| Olgu tablosu ilk 5'te | tutuyor |
| Tarih ve ölçü ≥ %80 | tutuyor (20/21) |
| Kırılım ilk 12'de ≥ %80 | tutuyor (18/21, %86) |
| İşaretsiz yanlış = 0 | tutuyor |
| Soru ≤ 3 (anahtar bildiren) | tutuyor |
| Soru ≤ 6 (bildirmeyen) | iki şemada tutmuyor (7 ve 8) |

## Ayrılmış şemaların öğrettiği

1. Keşif bildirilmiş anahtara, iki geliştirme şemasının gösterdiğinden çok daha fazla yaslanıyormuş.
2. Sayı anahtarında veri kısa liste çıkarabiliyor, seçemiyor (10 bağın 8'inde doğru tablo listede, 6'sında başta).
3. Ad kuralı bir adlandırma alışkanlığında %97 isabetliydi, başka ikisinde hiçbir şey bulmadı.
4. Karar: kanıtlanamayan sorulur (ADR 17).

## Bugün ne soruluyor

Anahtar bildirmeyen şemada, sırayla: satırlar hangi belgenin; kolonlar neye işaret ediyor (tek liste); hangi kolonlar satırın sayılıp sayılmadığını söylüyor, her biri için hangi değerler; tutar kolon değilse neyden oluşuyor; para birimi ve tarih; en sonda, sayılan değerlerden toplamdan düşen var mı.

## Açık işler

- **Yeni, görülmemiş şemalar** ve onlarda tek çalıştırma.
- **Yerel model:** listeden seçimi modele yaptırıp soru sayısını düşürmek; kazancı ölçmek için model erişimi ve yeni şemalar gerekiyor.
- Soru sayısı: iki şemada sınırın üstünde.
- Bağ listesi uzun: anahtar bildirmeyen şemada 20'den fazla satır olabiliyor, çoğu tesadüf. Olgu ve belgeden iki adım ötesi hâlâ ad kuralıyla varsayılıyor ve işaretleniyor.
- Başlıklar yalnız İngilizce ve kolon adından.
- SQL Server ve Oracle'da keşif ölçülmedi; büyük hacim ölçülmedi.
- Görünümlerden ve sorgu geçmişinden filtre; ölçüleri kataloğa taslak yazma; tarih kaydırma kontrolü.
- Docker compose kurulumu bu ortamda denenemedi.

## Dallar

29 dal gönderildi; `feat/f5.5-model-chooser`'a kadar hepsi PR #10, `feat/f5.6-model-results` PR #11 ile main'de. PR #12 (`feat/f5.7-unseen-result`) de main'de. PR #13 (`claude/nice-brown-ona86s`) main'e değil `feat/f5.7-unseen-result` dalına birleşti; main'e girmesi için o daldan yeni bir PR gerekiyor. Sıra ve içerik `GUNLUK.md` başındaki tabloda (durum 2026-12-21).
