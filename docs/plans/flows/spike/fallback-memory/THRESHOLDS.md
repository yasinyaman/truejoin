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
