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

## Yapım (2026-12-23, çıktı `evidence/commands-settings-build.txt`)

Önce testler: değişmemiş kodda 16 düştü, 31 geçti (geçenler kabın ayarlarının zaten birleşik
olduğunu gösterir, yapım hakkında bir şey kanıtlamaz).

| Eşik | Ölçülen | Sonuç |
|---|---|---|
| Y1 | stdio kendi sürecinde, gerçek giriş çıkışından: `a***@example.com`; `pilot`: "columns masked" | tuttu |
| Y2 | Dosyadan okuyan on yer, hepsi `cli/main.py`'de; katalog, akış ve dashboard komutları zaten birleşikten okuyordu | tuttu |
| Y3 | Dosyayı kimin yüklediği kaynaktan sayılıyor; konsolda değişen 13 ayar 29 komutta görülüyor | tuttu |
| Y4 | `config show` birleşiği basar, neyin nereden geldiğini yorumda söyler; `validate --production` birleşiğe bakar | tuttu |
| Y5 | Deposuz üç dosya, iki ortam, 228 koşu: çıktıda fark yok | tuttu |
| Y6 | 6889 geçti, 11 atlandı; kapsam %95,34; ruff, biçim, mypy ve belge derlemesi yeşil | tuttu |

- Açık bir stdio oturumu başladığı ayarlarla sürer; konsoldaki değişikliği görmesi için yeniden
  başlatılır. Belgede yazıyor.
