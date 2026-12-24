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
