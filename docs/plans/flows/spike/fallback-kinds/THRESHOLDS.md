# Düşüşün neyi hatırlanır: yalnız beklenmiş olan — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Sahibi "yalnız zaman aşımı hatırlansın" önerisini aynı gün onayladı; öneri denenmemişti.

## Sorun

PR #51'de servis, tek ifade **neden** yanıt vermediyse versin düşüşü on dakika hatırlıyor. Bir kez ve hemen hata veren bir kaynak (kısa bir kopukluk) yüzünden o akışın okumaları on dakika boyunca tek tek, yani yavaş yoldan yapılır; oysa hemen gelen hatayı yeniden denemenin bedeli yok denecek kadar azdır. Hatırlamanın kazandırdığı, **beklenmiş** bir düşüşü bir daha beklememektir.

## Denenen kurallar

| | Hatırlanan düşüş |
|---|---|
| Bugün | her düşüş |
| A (sahibin onayladığı) | yalnız servisin kendi bekleme süresinin dolması (`TimeoutError`) |
| B | A, ve ayrıca nedeni ne olursa olsun en az 1 saniye beklendikten sonra gelen hata |

B'deki 1 saniye bir seçimdir, ölçülmedi; değeri bu denemenin konusu değil.

## Kaynağın dört hâli (gerçek PostgreSQL 16, büyütülmüş durum 6.000 kayıt)

| | Tek ifadenin yerine konan |
|---|---|
| a | hiç bitmeyen ifade (`pg_sleep`): servisin bekleme süresi dolar (denemede 2 sn) |
| b | hemen hata veren ifade (sıfıra bölme) |
| c | sunucunun kendisinin 1,2 sn sonra kestiği ifade: yan bir bağlantı `pg_cancel_backend` çağırır, sunucunun `statement_timeout`'unun yaptığını yapar (aynı hata, 57014). `statement_timeout`'un kendisi kurulmaz: havuzdaki bağlantıların hepsini etkilerdi |
| d | 0,3 sn sonra bağlantısı koparılan ifade (`pg_terminate_backend`) |

Paketin kodu değişmez: kural, servisin tek ifadeyi sorduğu yerin (`Flows._asked`) etrafına betikte yazılır.

## Eşikler

| | Eşik |
|---|---|
| K1 | Düşüşe karar verilen yerde dört hâl ayırt edilebilir: (a) `TimeoutError` olarak ve bekleme süresinden sonra gelir; (b), (c), (d) başka bir hata olarak. Her birinin hataya kadar geçen süresi yazılır |
| K2 | **Geçici hata kaynağa yazılmaz.** (b) bir kez olur, kaynak düzelir: kuralın altında sonraki okuma tek ifadeyle okunur. Bugünkü kuralda sonraki okuma tek tek okunur (sorunun kendisi) |
| K3 | **Beklenmiş düşüş hatırlanır.** Hataya kadar en az 1 sn geçen her hâlde (beklenen: a ve c), hâl sürerken art arda üç okumanın ikincisi ve üçüncüsü tek ifadeyi denemez ve düz bir tek tek okumanın en çok 1,25 katı sürer |
| K4 | **Süren ama ucuz hata az tutar.** (b) sürerken, kuralın altında her okuma tek ifadeyi dener ve düz bir tek tek okumanın en çok 1,25 katı sürer |
| K5 | (d)'den sonra okuma yine sayılarını verir (tek tek okuma kopan bağlantının ardından çalışır) ve kaynak düzelince sonraki okuma tek ifadeyle okunur |
| K6 | Her okumada, her kuralda sayılar aynıdır |

## Hangisi yapılır (ölçümden önce yazıldı)

- A, K1–K6'yı tutarsa: A yapılır (onaylanan).
- A, K3'ü bir hâlde tutmaz ve B hepsini tutarsa: A'nın yerine B yapılır ve sahibe bu sözlerle söylenir; PR onaylananın neresinden ayrıldığını yazar.
- İkisi de tutmazsa: hiçbiri yapılmaz, bulgu sahibe gider.

## Denenmeyecek

1 saniyenin değeri; sunucunun gerçek `statement_timeout` ayarı (yerine aynı hatayı veren iptal); ağın sessizce kopması (hiç yanıt gelmemesi, (a) ile aynı yoldan geçer); aynı anda gelen okumalar; PostgreSQL dışındaki motorlar; daha büyük durum.
