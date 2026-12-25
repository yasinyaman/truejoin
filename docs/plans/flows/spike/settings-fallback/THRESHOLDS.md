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

## Sonuç (2026-12-23, `trial.py`, çıktı `evidence/settings-fallback-trial.txt`)

| | E1 | E2 | E3 | E4 | Açıldığı durumlar |
|---|---|---|---|---|---|
| F0 | **tutmadı** (D1, D2, D3'te maskeleme kapalı açıldı) | tuttu | hiç reddetmediği için sınanmadı | sınanmadı | D1–D5 |
| F1 | tuttu | tuttu | tuttu | tuttu | D4, D5 |
| F2 | tuttu | tuttu | tuttu | tuttu | D4, D5 |

- D2 ve D3 bu fazdan eski tetikleyicilerdir: açık yalnız pay çiftiyle gelmedi, çift ona
  sıradan bir yol ekledi.
- F2, F1'in açılmadığı hiçbir durumda açılmadı: üçünde de dışarıda kalacak ayar tehlikeliydi.
  Karar kuralına göre **F1 yapılır**.
- D6: depoda gizli bir değer varken başka anahtarla üç aday da `DatabaseStoreKeyError` ile
  durdu; bugün de açılmıyor. Depoda gizli değer yokken yanlış anahtarın fark edilmediği
  denenmedi.
- E5 koşulmadı, okunarak görüldü: adaylar yalnız dosyayı, depoyu ve anahtarı okuyor.
- İlk koşu (`evidence/settings-fallback-trial-first-run.txt`) D6'da denemenin kendi hatasıyla
  durdu: konsolun değiştiremediği bir yol (`settings.llm.api_key`) yazılmıştı. D1–D5'in
  sonuçları iki koşuda aynı.

## Yapımın eşikleri (yapımdan önce, 2026-12-23)

- **Y1.** D1, D2, D3 gerçek uygulamayla (`build_app` ve yaşam döngüsü): sunucu açılmaz, hiçbir
  istek yanıtlanmaz. Önce başarısız olan test budur.
- **Y2.** Dosya düzeltilince açılır; maskeli kolon maskeli okunur; konsolun öteki ayarları yerinde.
- **Y3.** `truejoin config validate`, deposu ve anahtarı olan bir kurulumda D1–D3'te 1 ile çıkar
  ve ayarları adıyla söyler; D4–D5'te 0.
- **Y4.** Ayarları yükleyen her komut aynı durumu tek satırla söyler, 1 ile çıkar, döküm basmaz.
- **Y5.** Çalışırken yeniden kurulum (bir ayar ya da veritabanı değişikliği) bağdaşmazlığa
  düşerse eski kuşak eski ayarlarıyla hizmete devam eder; istek nedenini alır.
- **Y6.** Reddin metninde, günlükte ve denetim izinde hiçbir gizli değer yoktur.
- **Y7.** Bütün takım, ruff, biçim, mypy, belge derlemesi yeşil; kapsam eşiğin altına düşmez.

## Yapım (2026-12-23, çıktı `evidence/settings-fallback-build.txt`)

F1 yapıldı. Önce testler: değişmemiş kodda 148 düştü, 35 geçti (geçenler yerinde kalması
gerekenlerdir, yapım hakkında bir şey kanıtlamaz).

| Eşik | Ölçülen | Sonuç |
|---|---|---|
| Y1 | D1, D2, D3: yaşam döngüsü `ConfigurationError` ile durur; `truejoin serve` tek satır yazar, 1 ile çıkar | tuttu |
| Y2 | Dosya düzeltilince üçü de açılır, kolon maskeli, konsolun öteki ayarı yerinde, depo bayt bayt aynı | tuttu |
| Y3 | `config validate`: D1–D3'te 1 ve ayarların adı, D4–D5'te 0 | tuttu |
| Y4 | 37 komut × 3 durum: tek satır, 1, döküm yok | tuttu |
| Y5 | Ayar değişikliği ve yoklama: eski kuşak sürer, maskeli; istek 422 ile nedenini alır | tuttu |
| Y6 | Metinde, dökümünde, günlükte, denetim izinde gizli değer yok | tuttu |
| Y7 | 6842 geçti, 11 atlandı; kapsam %95,28; ruff, biçim, mypy ve belge derlemesi yeşil | tuttu |

- Açılış dışında da aynı kusur vardı: çalışan sunucu yeniden kurulurken dosyanın ayarlarına
  geçiyor, maskeleme çalışırken kapanıyordu.
- `users` ve `config show` anahtar istemez; anahtar yoksa depoyu göremezler ve eskisi gibi yanıt verirler.
