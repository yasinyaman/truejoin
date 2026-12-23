# Komutlar konsolun ayarlarıyla çalışmalı: eşikler

Yazıldığı an: 2026-12-23, yapımdan önce. "Konsolun ayarları bağdaşmayınca açılmama" onarımını
yapan geliştirici buldu; kapsam düzeyinde yeniden ürettim (`evidence/commands-settings-today.txt`).
Bu fazdan eski.

## Bugün

Sunucu (HTTP) konsolun ayarlarını dosyanın üstüne koyup onlarla çalışır. Komutlar ise
(`truejoin serve --transport stdio`, `truejoin pilot`, ve okunarak görülen başkaları) kabı
kurduktan sonra bile **dosyanın** ayarlarını okuyor: maskeleme yalnız konsoldan açılmışsa
`analyst` anahtarı için kapsam "nothing masked" çıkıyor; birleşik ayarlarla "columns masked".
Okunarak: stdio `mcp.tools` ve `olap.terms`'i de dosyadan alıyor; `config show` "effective"
dediği halde dosyayı basıyor; `config validate --production` üretim kurallarını yalnız dosyaya
uyguluyor.

## Burada denenecek bir seçenek yok

Doğru davranış tek: bir komut, sunucunun çalışacağı ayarlarla (dosya + konsol) çalışır. Bu
yüzden aday karşılaştırması yapılmadı; yapımın eşikleri aşağıda, yapımdan önce yazıldı.

## Yapımın eşikleri

- **Y1.** Önce başarısız olan test: maskeleme yalnız konsoldan açıkken stdio üzerinden gerçek
  bir araç çağrısı maskeli kolonu maskeli verir; `pilot`'un kapsamı "columns masked" der.
  Bugün ikisi de maskesizdir.
- **Y2.** Komutların taraması: konsolun tutabildiği bir ayarı (`BOOTSTRAP` dışındaki her yol)
  okuyan her komut onu birleşik ayarlardan okur. Tarama, bulunan her yeri dosya ve satırıyla
  sayar; özellikle katalog komutlarının model ve örnek ayarları
  (`analysis.share_samples_with_cloud_llm`, `analysis.mask_pii_samples`, `llm.*`), `mcp.tools`,
  `olap.terms`, `flows.*`, `masking.*`.
- **Y3.** Bunu tutan bir test vardır: konsolda değiştirilmiş bir ayarın, onu okuyan her komutta
  görüldüğünü sınar (ya da komutların dosya ayarlarına kap kurulduktan sonra dokunmadığını).
- **Y4.** `config show` sunucunun çalışacağı ayarları basar (gizliler maskeli), neyin dosyadan
  neyin konsoldan geldiğini söyler; anahtar yoksa bugünkü gibi dosyayı basar ve bunu söyler.
  `config validate --production` üretim kurallarını birleşik ayarlara uygular.
- **Y5.** Deposu olmayan kurulumlarda hiçbir komutun çıktısı değişmez.
- **Y6.** Bütün takım, ruff, biçim, mypy, belge derlemesi yeşil; CHANGELOG ve belgeler yapılanı söyler.
