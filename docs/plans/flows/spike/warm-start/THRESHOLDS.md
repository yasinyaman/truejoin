# Akışların SQL'i sunucu açılırken yazılsın mı — eşikler

Yazıldı: 2026-12-25, `e2fef5a` üstünde, **ölçümden önce**.

## Sorun

Sunucu yeniden başlayınca Flows ekranı ilk kez yavaş açılıyor. Sahibin makinesinde (2026-12-25): yeniden başlatılmış sunucuda ilk açılış 2,19 sn (bir başka koşuda 1,38), aynı sunucu açık bırakılınca 0,63. Bu çalışma alanında farkın çoğu, onaylı akışların SQL'inin ilk istekte yazılmasıdır.

## Denenen yol

Yeni kuşak kurulunca arka planda bir iş: kalan akışları okur, her birinin aşama ve yer görünümünü sırayla, istek yolunun kullandığı aynı `Statements`'a yazdırır. Kaynağa hiçbir şey sorulmaz. Biri yazılamazsa geçilir. Beklenmez: sunucu hazır olduğunu bu bitmeden söyler.

## Eşikler (iki çekirdek, serve.py'nin dört akışı; "çok": elli aşamalı elli ayrı akış)

| | Ölçü | Eşik |
|---|---|---|
| S1 | Isınma bittikten sonra üç veritabanının ilk listesi, birlikte (üç başlatmanın en yavaşı) | ≤ 0,3 sn |
| S2 | Sunucu hazır der demez sorulan aynı liste (üç başlatmanın ortancası) | bugünkünün ≤ 1,25 katı |
| S3 | Başlatmadan `/health`'in ilk cevabına (üçün ortancası) | bugünkünün ≤ 1,1 katı |
| S4 | "Çok"ta ısınma sürerken `/health`'in en uzun beklemesi | ≤ 0,25 sn |
| S5 | "Çok"ta ısınma sürerken bir akışın ilk bakışı | bugünkünün ≤ 1,5 katı |
| S6 | Dört akışın iki görünümünün sayıları, bugünkünden farklı cevap | 0 |
| S7 | Bozuk bir akış dosyası varken: sunucu açılır, öteki dördü ısınır | evet |
| S8 | "Çok"ta ısınma sürerken durdurulan sunucunun kapanması | bugünkünden ≤ 1 sn uzun |
| S9 | Yeniden başlatılan sunucuda, ısınmadan sonra, `owner.py --headless` ilk açılışı | ≤ 1,0 sn |

Hepsi tutarsa yapılması önerilir. Biri tutmazsa o söylenir ve yol ona göre değiştirilip yeniden ölçülür; ilk ölçüm de saklanır.
