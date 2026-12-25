# Saklanan akış dosyalarını her istekte yeniden çözümlememek — eşikler

Yazıldı: 2026-12-25, `7efd776` üstünde, **ölçümden önce**. Sahibin onayı: 2026-12-25 (faz A2 raporu, 6. bölüm).

## Sorun

Her istek (liste, bakış, sayılar, geçmiş) klasördeki bütün akış dosyalarını okuyup çözümlüyor ve doğruluyor: güvenlik denetimi bir akışta 17 ms, ellide 1,2 sn, elli aşamalı elli akışta 1,6 sn okudu; 100 bakış birden `/health`'i 4,7 sn bekletti.

Bugünkü davranışın sözü şu ve **bozulamaz**: başka bir süreç (komut) onaylar, siler ya da biri dosyayı elle değiştirirse, bir sonraki okuma onu görür.

## Yollar

| | Yol |
|---|---|
| **A** (damga) | Çözümlenen akış, dosyanın `stat`'ı (inode, boyut, `mtime_ns`, `ctime_ns`) aynı kaldıkça tutulur; dosya hiç okunmaz |
| **B** (baytlar) | Dosya her seferinde okunur; baytları son çözümlenenle aynıysa çözümleme atlanır. Damgaya güvenmez, eski bir içeriği gösteremez |

İkisinde de tutulan yalnız `<ad>.yaml`'ın çözümlenmişidir; yanındaki konum dosyası her seferinde okunur. Okunamayan dosya tutulmaz. Klasörden giden dosyanınki bırakılır. Paketin kodu değişmez: iki yol da betikte `FileFlowStore`'un üstüne yazılır (`trial.py`).

## Eşikler

| | Ölçü | Eşik |
|---|---|---|
| K1 | Doğruluk: her değişiklikten sonra (yeniden onay, konum saklama, geri alma, silme, elle değiştirme, aynı boyda elle değiştirip `mtime`'ı geri koyma, bozup düzeltme, başka bir **süreçten** onay ve silme) tutan deponun `all`, `altered` ve `get`'i, o anda yeni açılmış bugünkü deponunkinden farklı | 0 |
| K2 | `all`, elli aşamalı elli akış, 20 okumanın ortancası | ≤ 50 ms |
| K3 | `all`, tek akış, 20 okumanın ortancası | ≤ 2 ms |
| K4 | Sunucuda 100 bakış birden (elli aşamalı akış): `/health`'in en uzun beklemesi | ≤ 1 sn |
| K5 | Aynı koşuda toplam süre, aynı oturumda ölçülen bugünkünün | ≤ yarısı |
| K6 | Paylaşılan nesne: bütün okuma rotaları sorulduktan sonra tutulan akış, dosyadan yeni okunandan farklı | 0 |
| K7 | Elli aşamalı elli akış için tutulanın belleği | ≤ 20 MB |

## Hangisi yapılır (ölçümden önce yazıldı)

- B hepsini tutarsa B yapılır, A daha hızlı olsa da: B'nin gösterebileceği eski içerik yoktur.
- B yalnız K2 ya da K3'ü tutmaz ve A hepsini tutarsa bulgu sahibe gider.
- Hiçbiri tutmazsa hiçbiri yapılmaz.
- K4 ya da K5'i ikisi de tutmaz, ötekiler tutarsa: beklemenin nedeni okumak değildir; öyle yazılır ve neden aranır, yapım sahibe sorulur.

## Denenmeyecek

- Ağ dosya sistemleri; Windows; gerçek yükte birden çok anahtar.

## Sonuç (2026-12-25; `evidence/kept-files-trial.txt`, iki tam koşu)

| | Bugün | A (damga) | B (baytlar) |
|---|---|---|---|
| K1 fark | – | 0 / 213 | 0 / 213 |
| K2 elli akış (≤ 50 ms) | 1.500–1.521 ms | 2,3 ms | 2,5–4,4 ms |
| K3 bir akış (≤ 2 ms) | 29 ms | 0,07 ms | 0,08 ms |
| K4 `/health` en çok (≤ 1 sn) | 4,2–4,7 sn | 0,51–0,58 sn | 0,38–0,65 sn |
| K5 100 bakış | 9,2–9,7 sn | 1,7–1,9 sn | 1,7–1,8 sn |
| K6 değişen paylaşılan nesne | – | 0 / 4 | 0 / 4 |
| K7 bellek (≤ 20 MB) | – | 6,4 MB | 6,7 MB |

İkisi de hepsini tuttu; önceden yazılan kurala göre **B yapıldı**. Bugün 100 bakışın 22–32'si "meşgul" (429) alıyordu; ikisinde de 100'ü yanıtlandı.

- **Denemenin kendi hataları.** İlk koşuda istenen yol sunucu sürecine hiç ulaşmamıştı: üç sunucu da bugünkü depoyla koştu, K4 ve K5 "tutmadı" göründü. İkincisinde istemci, sunucunun kapattığı bağlantıyı yeniden kullandı. Şimdi sunucu hangi depoyla koştuğunu söylüyor, betik başkasını kabul etmiyor.
- K6'da istenen 24 yanıtın bir kısmı 422'dir (boş gövdeyle konum saklamak, yeri olmayan akışı yerlerle okumak); konum saklamanın kendisi K1'dedir.
- **Yapımdan sonra** (`evidence/kept-files-build.txt`): elli akış 2,3 ms, 100 bakış 1,5–1,7 sn, `/health` en çok 0,51 sn, fark 0 / 213.

Kalan: okunamayan bir dosya tutulmaz, her istekte yeniden çözümlenip günlüğe yazılır (bugünkü gibi). Sunucunun ilk isteği yine bir kez hepsini çözümler. İlk kez, aynı anda gelen istekler dosyayı ayrı ayrı çözümler.
