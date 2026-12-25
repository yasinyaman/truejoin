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

## Sonuç (2026-12-24; `evidence/fallback-kinds-trial-1.txt`, `-2.txt`)

Büyütülmüş durum 6.000 kayıt; bekleme süresi 2 sn. İki kez koşuldu.

Düşüşe karar verilen yere gelen:

| | Hata | Hataya kadar |
|---|---|---|
| a hiç bitmiyor | `TimeoutError` | 2,00 sn |
| b hemen hata | `DivisionByZeroError` | 0,00 sn |
| c sunucu kesiyor | `QueryCanceledError` | 1,21 sn |
| d bağlantı kopuyor | `ConnectionDoesNotExistError` | 0,31 sn |

| | A (yalnız `TimeoutError`) | B (ayrıca ≥ 1 sn beklenmiş hata) |
|---|---|---|
| K1 | tuttu | tuttu |
| K2 | tuttu: bir kez hemen gelen hatadan sonra okuma tek ifadeyle (0,18 sn; bugünkü kuralda tek tek, 0,89 sn) | tuttu (0,22 sn) |
| K3 | **tutmadı**, iki koşuda da: sunucunun kestiği ifadede (c) her okuma yeniden deniyor ve 2 sn sürüyor (2,13 / 2,01 / 1,99 sn) | birinci koşuda **tutmadı** (yol doğru: denemedi; ama 0,90 ve 0,98 sn, sınır 0,73), ikincide tuttu |
| K4 | birinci koşuda **tutmadı** (1,05 / 0,88 / 1,14 sn, sınır 0,73), ikincide de tutmadı (0,94 / 0,83) | birinci koşuda **tutmadı** (0,92 / 0,80 / 0,81), ikincide tuttu |
| K5 | tuttu | tuttu |
| K6 | tuttu | tuttu |

**Yazılan sınırın kusuru.** K3 ve K4'ün süre sınırı (düz bir tek tek okumanın 1,25 katı), çok okuma yapmış bir servisin ortancasına (0,58 sn) dayanıyordu; karşılaştırılan okumalar ise yeni kurulmuş servislerin ikinci ve üçüncü okumalarıydı ve bunlar kural ne olursa olsun daha uzun ve dağınık sürüyor (bugünkü kuralın satırlarında da 0,54–0,97 sn). Tek tek okumaların süresi sınırın içinde kalacak kadar durağan değil.

**İkinci sayım (birinci koşudan sonra eklendi, önceden yazılmış bir eşik değildir).** Benzer benzerle: her durumdan dört yeni servis, ikinci ve üçüncü okumaların ortancası.

| | Yol | Ortanca | Sınır 0,76 sn |
|---|---|---|---|
| düz tek tek okuma | | 0,61 sn (0,53–0,92) | |
| A, a | denemedi | 0,62 sn | içinde |
| A, c | **her seferinde denedi** | **1,93 sn** | **dışında** |
| A, b | denedi | 0,59 sn | içinde |
| B, a | denemedi | 0,71 sn | içinde |
| B, c | denemedi | 0,54 sn | içinde |
| B, b | denedi | 0,55 sn | içinde |

Hemen gelen hatayı her okumada yeniden denemenin ölçülebilir bir bedeli yok (0,55–0,59 sn, düz okuma 0,61 sn).

**Karar (ölçümden önce yazılan kurala göre).** A, sunucunun kendisinin kestiği ifadeyi hatırlamıyor: böyle bir kaynakta her okuma sunucunun süresi kadar bekler. B bunu da hatırlıyor ve geçici hatayı kaynağa yazmıyor. B yazılan eşiklerin hepsini ikinci koşuda tuttu; birinci koşuda K3 ve K4'ü yukarıdaki sınır yüzünden tutmadı, yolu ise iki koşuda da doğruydu. **A'nın yerine B yapılır**; sahibin onayladığından ayrıldığı yer: zaman aşımına ek olarak, en az 1 saniye beklendikten sonra gelen hata da hatırlanır.

## Denenmeyenler

- Yukarıda yazılanlar: 1 saniyenin değeri, sunucunun gerçek `statement_timeout` ayarı, sessizce kopan ağ, aynı anda gelen okumalar, öbür motorlar, daha büyük durum.
- 1 saniyeden kısa sürede kesen bir sunucu sınırı: hatırlanmaz, her okuma o kadar bekler.
