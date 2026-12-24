# Düşüşü hatırlamak: tek ifade yanıt vermeyince — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Sahibi denenmesini onayladı (aynı gün).

## Sorun

PostgreSQL'de bir okuma önce bütün sayıları tek ifadede ister (PR #47); ifade hata verir ya da süresi dolarsa sayılar tek tek okunur. Servis bunu hatırlamaz: tek ifadeyi hiç bitirmeyen bir kaynakta **her** okuma, tek tek okumaya düşmeden önce bekleme süresi kadar (30 sn'ye kadar) fazla sürer.

## Önerilen

Bir okuma tek tek okumaya düştüğünde servis bunu, o **veritabanı, tanım ve görünüm** için bir süre hatırlar (`10 dakika`; serviste bir sabit, ayar değil). O süre içinde aynı okumalar tek ifadeyi denemeden tek tek okunur. Süre dolunca ilk okuma tek ifadeyi yeniden dener: başarırsa hatırlanan silinir, başaramazsa süre yeniden başlar. Hatırlanan, servisle birlikte yaşar (ayarlar değişince yeni servis hiçbir şey hatırlamaz) ve sayısı sınırlıdır. Sayılar, yanıt, denetim kaydı değişmez; günlüğe düşüş bugünkü gibi yazılır, hatırlandığı için atlanan deneme yazılmaz.

Denemede paketin kodu değişmez: hatırlama, servisin tek ifadeyi sorduğu yerin etrafına betikte sarılır (`trial.py`). Gerçek PostgreSQL 16; tek ifadenin yerine hiç bitmeyen bir ifade (`pg_sleep`) konur; bekleme süresi deneme için 2 sn'ye, hatırlama süresi 4 sn'ye indirilir.

## Eşikler

| | Eşik |
|---|---|
| M1 | Tek ifade bitmiyorken art arda üç okuma. Bugün: üçü de bekleme süresi + tek tek okuma sürer. Hatırlayınca: ilki öyle sürer; ikinci ve üçüncü, tek ifadesi hiç denenmeyen düz bir tek tek okumanın en çok 1,25 katı sürer |
| M2 | Hatırlama süresi dolunca ilk okuma tek ifadeyi yeniden dener (yine bekleme süresi kadar fazla sürer). Kaynak düzelince (tek ifade yeniden çalışınca) süre dolduktan sonraki ilk okuma tek ifadeyle okunur ve ondan sonraki okuma da öyle (hatırlanan silinmiştir) |
| M3 | Her durumda sayılar aynıdır. Bir akış için hatırlanan düşüş, aynı veritabanındaki başka bir akışın (ya da aynı akışın öbür görünümünün) okumasını tek tek okumaya düşürmez |
| M4 | Yeni bir servis (ayarlar değişince kurulan) hiçbir şey hatırlamaz: ilk okuması tek ifadeyi dener |

## Denenmeyecek

Aynı anda gelen iki okumanın ikisinin de tek ifadeyi denemesi (hatırlanan henüz yokken; ikisi de düşer, zararı bir bekleme süresi); sürenin değeri (10 dakika bir seçimdir, ölçülmedi); PostgreSQL dışındaki motorlar (tek ifadeyi okumuyorlar).

## Sonuç (2026-12-24; `evidence/fallback-memory-trial.txt`)

Büyütülmüş durum 6.000 kayıt ve 18.000 günlük satırıyla: düz bir tek tek okuma (tek ifadesi hiç denenmeyen; beş okumanın ortancası) 0,71 sn, tek ifadeyle okuma 0,2 sn kadar. Bekleme süresi 2 sn, hatırlama 4 sn (düşüşün anından sayılır). Bir kez koşuldu.

| Tek ifade hiç bitmiyorken | 1. okuma | 2. okuma | 3. okuma |
|---|---|---|---|
| Bugün | 2,86 sn | 3,05 sn | 2,72 sn |
| Hatırlayınca | 2,86 sn | **0,62 sn** | **0,56 sn** |

| | Sonuç |
|---|---|
| M1 | **tuttu**: bugün üçü de bekleme süresini ödüyor; hatırlayınca yalnız ilki. Sonraki ikinin yavaşı düz okumanın 0,87 katı (eşik 1,25) |
| M2 | **tuttu**: süre dolunca ilk okuma yeniden denedi (2,87 sn). Kaynak düzeldikten sonra, süre içindeki okuma hâlâ tek tek (0,66 sn); süre dolunca ilk okuma ve ondan sonraki tek ifadeyle (0,17 ve 0,16 sn), hatırlanan silinmiş |
| M3 | **tuttu**: 29 okumanın hepsinde, üç okuma biçiminde de (tek ifade, tek tek, düşerek) sayılar aynı. Akışın bir görünümü düşmüşken öbür görünümü ve aynı veritabanındaki başka bir akış tek ifadeyle okundu |
| M4 | **tuttu**: eskisi hatırlarken yeni servisin ilk okuması tek ifadeyi denedi (3,12 sn) |

Bedeli M2'de görünüyor: kaynak düzelse de süre dolana kadar okumalar tek tek sürer.

## Denenmeyenler

- Yukarıda yazılanlar: aynı anda gelen iki okuma, 10 dakikanın değeri, PostgreSQL dışındaki motorlar.
- Tek ifadenin süresi dolmadan **hata vermesi** (kaynak kısa süre erişilemezken de olur): denemede tek ifade yalnız hiç bitmedi. Önerilen ikisini ayırmaz.
- Hatırlananın sayısının sınırı ve vazgeçen çağıran: yapımda birim testleriyle tutulur.
- Daha büyük durum ve yük altındaki bir kaynak.
