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
