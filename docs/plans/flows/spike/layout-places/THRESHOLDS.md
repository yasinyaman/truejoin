# Yerleşim: gerçek akışlarda sunucunun yerleşimi, dagre ve yerlerin konumu — eşikler

Yazıldı: 2026-12-24, ölçümden önce (TODO A2.1).

## Sorular

1. Panoda aşamaları bugün `domain/flows/layout.py` yerleştiriyor (`laid_out`: tanımın sırası ve görülen geçişler). dagre (MIT; bu makinede `dagre-d3-es` olarak var, yeni bir şey kurulmaz) belirgin biçimde daha okunur bir çizim veriyor mu? Veriyorsa onu konsola almak sahibin kararıdır; vermiyorsa sunucunun yerleşimi kalır.
2. Yer görünümünde yerler nereye çizilir? İki aday: **Y1** aynı işlev, yerlerin sırası ve yerler arası geçişlerle (`laid_out(yerler, geçişler)`); **Y2** yerin aşamalarının konumlarının ortalaması.

## Ölçü

İki dünyanın izlenen akışında (tedarik `supply-chain`, müşteri `lead-to-payment`), görülen bütün geçişlerle (geniş pencereli `/metrics`):

- **kesişme:** ucu ortak olmayan iki geçişin, hücre merkezleri arasındaki doğru parçalarının kesişmesi;
- **üstünden geçme:** bir geçişin doğru parçasının, uçlarından biri olmayan bir kutunun (172 × 124) içinden geçmesi;
- **çakışma:** iki kutunun üst üste gelmesi;
- **geri giden:** ileri (tanımın sırasına göre) olduğu halde sola çizilen geçiş.

"Okunmazlık" = kesişme + üstünden geçme. Sayılar düz çizgiyle hesaplanır; panonun yayları ve köşeli yolları bunları azaltabilir, artırmaz.

## Eşikler

| | Eşik |
|---|---|
| L1 | dagre sahibine ancak şu olursa götürülür: aşama görünümünde okunmazlığı en az bir dünyada sunucununkinin en çok 2/3'ü (1,5 kat az) **ve** öbür dünyada daha fazla değil. Sunucununki 0 olan dünyada dagre de 0 olmalı. Aksi halde sunucunun yerleşimi kalır |
| L2 | Y1, iki dünyada: çakışma 0; geri giden 0; okunmazlık, aynı dünyanın aşama görünümününkinden fazla değil. Tutarsa yerler aynı işlevle yerleştirilir ve aşamaların konumu gibi saklanır (yeni algoritma yok) |
| L3 | Y1'in okunmazlığı Y2'ninkinden fazla değil; fazlaysa ikisi sahibine gösterilir |
| L4 | Müşteri dünyası yer görünümünde, panonun diliyle çizilir (kayıp yeri ve kayıptan geri dönen geçişle): ekran görüntüsü. Göz kararıdır ve öyle yazılır: geri dönen şerit ileri gidenlerden ayırt edilir; hiçbir etiket bir kutunun üstüne binmez |

## Denenmeyecek

50 aşamalı akış (A1.4'ün denemesi yerleşimin tanınmasını ölçtü); sürükleme ve saklanan konumla yeni yerin eklenmesi (aşamalar için var, yerler için yapımda); dagre'nin konsola alınması (L1 tutarsa ayrı karar).

## Sonuç (2026-12-24; `evidence/layout-places-trial-first-run.txt`, `evidence/layout-places-trial.txt`)

Okunmazlık (kesişme + üstünden geçme), düz çizgiyle. Kesişme hiçbir yerleşimde yok; sayıların hepsi üstünden geçmedir.

| | Yazıldığı gibi (kutu 172 × 124) | Şeride sığan kutuyla (172 × 100) |
|---|---|---|
| tedarik, aşama: sunucu / dagre | 4 / 3 | 4 / 2 |
| müşteri, aşama: sunucu / dagre | 2 / 0 | 2 / 0 |
| tedarik, yer: Y1 / Y2 / dagre | 2 / 2 / 2 | 2 / 2 / 2 |
| müşteri, yer: Y1 / Y2 / dagre | 3 / 3 / 0 | 3 / 2 / 0 |

| | Sonuç |
|---|---|
| L1 | **dagre sahibine gidiyor**: müşteride 2'ye karşı 0, tedarikte daha fazla değil |
| L2 | **tutmadı**: müşteri dünyasında Y1'in okunmazlığı 3, aşama görünümününki 2. İlk koşuda bir de çakışma sayıldı: kutu (124) şeritten (120) yüksekti |
| L3 | yazıldığı gibi tuttu (3'e 3); şeride sığan kutuyla **tutmadı** (3'e 2) |
| L4 | çizildi: `evidence/layout-places/musteri-place-server.png`, `musteri-place-dagre.png` |

İkinci koşu ilk sonucu gördükten sonra eklendi ve öyle okunmalı: ilk koşunun kutusu sunucunun şeridine sığmıyordu, dagre'ye ise kutuya göre yer verilmişti.

## Ne anlama geliyor

- **Ölçü, panonun çizmediği bir şeyi sayıyor.** Sayılan "üstünden geçme"lerin hepsi, bir aşamayı atlayan ya da yan şeride inen geçişin düz çizgisidir. Onaylanan pano bunları düz çizmez: atlayan geçiş üstten yay, yan şeride inen geçiş o şeridin içinden, geri dönen alttan kesikli gider. Böyle çizilince (L4, sunucunun yerleşimi) hiçbir şerit bir kutunun üstünden geçmiyor: göz kararıdır.
- **dagre düz çizgide daha iyi, çünkü sırayı bozuyor:** kutuları çapraz dizerek araya yer açıyor. Bedeli: panonun satırı ve şeritleri gider (kalın şeritler eğik durur); bir geçiş eklendiğinde bütün kutular yer değiştirir, oysa sunucunun yerleşimi bilinen aşamayı yerinden oynatmaz (`placed`); konsola bir bağımlılık girer.
- **Y1 ile Y2:** Y2 yerleri aşamalarının ortasına koyduğu için aralıklar eşit olmuyor (0, 480, 720, 1080); Y1 ızgarada kalıyor. Düz çizgi sayısında Y2 bir eksik; yönlendirilmiş çizimde fark yok.
- **Ekran için bulgu:** panonun kutusu (150 yüksek) sunucunun şeridinden (120) yüksek. Ekran konumları hücre olarak okuyup kendi ölçüsüne çevirmeli; yoksa alt alta iki şeritteki kutular üst üste biner.

## Öneri (sahibin kararı)

Sunucunun yerleşimi kalsın, yerler aynı işlevle (Y1) yerleşsin ve aşamalarınki gibi saklansın; pano geçişleri yukarıdaki üç kuralla yönlendirsin. dagre alınmasın. L1 yazıldığı gibi dagre'yi sahibine götürdüğü için iki çizim yan yana sunuluyor.
