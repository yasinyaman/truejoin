# Konsolun ayarları dosyayla bağdaşmayınca: eşikler

Yazıldığı an: 2026-12-23, ölçümden önce (`trial.py` henüz koşmadı). Faz A1T'nin sonu
kontrolünde bulundu; ayrıntısı onarım `main`'e girdikten sonra faz raporuna yazılır.

## Soru

Konsolda değiştirilen ayarlar şifreli depoda durur ve açılışta dosyanın üstüne konur
(`SettingsService.merged`). Birleşim geçerli değilse ne yapılmalı? Üç aday:

| Aday | Ne yapar |
|---|---|
| **F0** | Bugünkü: bir günlük satırı yazar, sunucu yalnız dosyanın ayarlarıyla açılır |
| **F1** | Açılmaz; hangi ayarın bağdaşmadığını ve nasıl düzeltileceğini söyler |
| **F2** | Bağdaşmayan konsol ayarlarını tek tek dışarıda bırakır, kalanını uygular; dışarıda kalanlardan biri tehlikeli (`DANGEROUS`) ise ya da dışarıda bırakılacak bir şey bulunamazsa açılmaz |

## Durumlar

Her durumda önce dosya ve konsol birlikte geçerlidir; sonra dosya değişir (ya da değişmez)
ve süreç yeniden başlar.

| | Konsolda duran | Dosyada sonradan değişen |
|---|---|---|
| D1 | maskeleme açık; pay çifti 0,6 / 0,9; en küçük grup 20 | yalnız `stop_share: 0.5` yazılır |
| D2 | maskeleme açık, kural `hash` | `masking.hash_secret` dosyadan çıkarılır |
| D3 | maskeleme açık; `mcp.tools` içinde bir terim aracı | `olap.terms: "off"` yazılır |
| D4 | maskeleme açık; pay çifti 0,3 / 0,6 | hiçbir şey |
| D5 | maskeleme açık; sayfalama sınırı 50 | dosya `pagination.max_limit: 80` yazar (kilitler; çelişki yok) |
| D6 | maskeleme açık | depo başka bir anahtarla açılmaya çalışılır |

## Eşikler

- **E1 (olmazsa olmaz).** Hiçbir durumda dönen ayarlarda, depoda duran ve dosyanın
  kilitlemediği tehlikeli bir ayar deponun dediğinden başka olamaz. Açılmamak ihlal değildir.
- **E2.** D4 ve D5'te üç aday da bugünkü `merged()` ile aynı ayarları verir.
- **E3.** Açılmayan aday, bağdaşmayan her ayarın yolunu adıyla söyler; söylediğinde hiçbir
  gizli değer (anahtar, parola, `hash_secret`) yoktur.
- **E4.** Geri dönüş tek adımdır ve depoya elle dokunmayı gerektirmez: söylenen ayar dosyaya
  yazılınca (dosya kilitler, konsolun değeri atlanır) aynı aday açılır ve E1 tutar.
- **E5.** Aynı denetim yeniden başlatmadan önce de yapılabilir: adayın kararı yalnız dosya,
  depo ve anahtardan çıkar; çalışan bir sunucu gerekmez.

## Karar kuralı (ölçümden önce)

E1'i tutmayan aday yapılmaz. E1'i tutanlardan F2, ancak F1'in açılmadığı bir durumda
**tehlikeli hiçbir ayarı dışarıda bırakmadan** açılabiliyorsa yapılır; yoksa daha yalın olan
F1 yapılır. Tutmayan eşik tutmadı diye yazılır.
