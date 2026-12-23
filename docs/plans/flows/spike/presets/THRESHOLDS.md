# Ön ayarlar, denetim eşikleri, görünürlük (A1T.2): denemeden önce yazılan eşikler

2026-12-23. A1T.1 tanıma `rules` ve `preset` getirdi; ön ayarların nereden geleceği, firmanın kendi ön
ayarı, denetim eşiklerinin ayar olması ve "hangi kural nereden geldi" bu işin konusu. Beklenenler
(`hand.yaml`) ve uydurma ön ayar dosyaları (`packaged/`, `firm/`) denemeden **önce** işlendi.

## Önerilen biçim

- **Ön ayar dosyası**: `preset` (dosya adıyla aynı, `[a-z0-9_-]`, en çok 64), `title`, `extends`
  (isteğe bağlı, tek bir başka ön ayarın adı), `rules` (A1T.1'in kapalı kümeleri). Başka anahtar yok.
- **İki kaynak**: paketle gelenler ve firmanın klasörü (`settings.flows.presets_path`). Firma dosyası
  paketteki bir adı **alamaz** (reddedilir): bir ad tek bir şeyi söylemeli. Firma, paketteki bir ön
  ayarı `extends` ile temel alır.
- **Çözüm sırası**: varsayılanlar → `extends` zincirinin en altı → … → adı verilen ön ayar → tanımın
  `rules`'u. Her ayar için **kaynak** tutulur: `default`, `preset <ad>` (zincirde o değeri söyleyen son
  ön ayar) ya da `definition`.
- **Ad asla yola çevrilmez**: ön ayarlar klasör listelenerek bulunur; tanımdaki ad bulunanların adlarıyla
  karşılaştırılır. Alt klasörlere bakılmaz.
- **Bir dosyanın bozuk olması ötekileri düşürmez**: bozuk dosya, nedeniyle listelenir; adını veren tanım
  reddedilir.
- **Denetim eşikleri**: `settings.flows.checks.warn_share` (0,2) ve `stop_share` (0,5);
  `0 < warn_share ≤ stop_share ≤ 1`.

## Eşikler

- **P1 (çözüm).** `hand.yaml`'daki on tanımın her biri, elle yazılan çözülmüş kuralları ve her ayarın
  kaynağını vermeli; reddedilmesi gerekenler, elle yazılan nedenle reddedilmeli.
- **P2 (liste).** Klasörler listelenince kullanılabilen ön ayarlar ve reddedilen dosyalar (her biri
  nedeniyle) elle yazılanla aynı olmalı; bir dosyanın reddi başka hiçbir ön ayarı etkilememeli.
- **P3 (özet).** Ön ayardan gelen kurallarla aynı kuralları elle yazan tanım aynı özeti vermeli; ön ayar
  adı ve kaynaklar özete girmemeli; kural yazmayan tanımın özeti bugünkü kalmalı.
- **P4 (yol).** `../acme`, `acme.yaml`, `alt/gizli`, boş ad, 65 harfli ad: hiçbiri bir dosya açtırmamalı
  ve ad olarak reddedilmeli.
- **P5 (eşikler, saf).** `hand.yaml`'daki tablo: verilen pay ve eşiklerle her denetimin dediği
  (pass, info, warn, stop) elle yazılanla aynı olmalı; eşiğe **eşit** pay eşiği geçmiş sayılır (bugünkü
  davranış). Geçersiz eşik çiftleri reddedilmeli.
- **P6 (eşikler, dünyada).** Tedarik dünyasında `approved` aşamasının `order_holds` denetimi: 8 girişin
  1'i düşüyor (P008). 0,2'de `info`, 0,1'de `warn`, `stop_share` 0,125'e inince `stop` demeli; öteki
  denetimlerin dedikleri değişmemeli.

Tutmayan "tutmadı" diye yazılır.

## Ne ölçülmüyor

Sektör ön ayarlarının **içeriği** (hangi sektör hangi değeri ister): bu bir alan bilgisi iddiasıdır ve
bir denemeyle kanıtlanamaz; pakete konacak ön ayarlar "başlangıç noktası" diye sunulur ve değerleri
sahibindedir. Konsol ekranı (A2). Gerçek motorlar (bu iş SQL üretmiyor).
