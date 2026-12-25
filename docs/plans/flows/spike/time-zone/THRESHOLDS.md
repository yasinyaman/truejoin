# Akışın günü hangi saatte başlar — eşikler

Yazıldı: 2026-12-25, `e2fef5a` üstünde, **ölçümden önce**. Sahibin onayı: 2026-12-25 (ayrı iş).

## Sorun

Bugün gün ve ay veritabanının saatinindir. Saati UTC tutan bir veritabanında İstanbul'un günü 03.00'te başlar. Bu yalnız pencereyi değil sayma kurallarını da etkiler: "gece yarısı yalnız günü söyler", takvim gününe göre süre.

## Doğrusu nereden bilinir

Elle hesaplanmış iki dünyanın tarihleri işin saatiyle yazılmıştır ve sayıları bellidir. Aynı kayıtlar UTC'ye çevrilip ayrı bir PostgreSQL 16 veritabanına konur. Doğru yol, çevrilmiş kayıtlardan **özgün dünyanın sayılarını** çıkarır.

| Kaynak | Tarihler nasıl duruyor |
|---|---|
| **U1** | `timestamp`; her değer UTC'ye çevrilmiş (gece yarısı yazılmış günler de: 21.00 olurlar) |
| **U2** | `timestamp`; saatli değerler UTC, tam gece yarısı olanlar (yalnız gün bilinenler) olduğu gibi |
| **Z** | `timestamptz`; aynı anlar, veritabanının saati UTC |

`DATE` kolonları üçünde de olduğu gibidir. İki saat dilimi: `Europe/Istanbul` (yaz saati yok), `Europe/Berlin` (dünyalar yaz saati geçişi içlerinde kalacak biçimde kaydırılır; özgünü de).

**Ek (ölçümden önce):** dünyaların saatleri çoğunlukla 08.00 ve 10.00'dur; üç saat onlarda günü değiştirmez ve deneme bir şey görmezdi. Bu yüzden her dünya dört kez koşulur: bütün saatli değerler 0, −8, −7 ve +15 saat kaydırılmış (gece yarısı; 01.00; 23.00). Kaydırılmış özgünün sayılarını elle değil ürünün kendisi verir (işin saatiyle duran kayıtlardan; kuralları elle hesaplanmış sayılara bağlıdır).

## Yollar

| | Yol |
|---|---|
| **S** | Bağlantının saat dilimi işin dilimine alınır; SQL değişmez |
| **W** | Pencerenin uçları UTC'ye çevrilip bağlanır; SQL değişmez |
| **M** | Her an okunurken işin saatine çevrilir (`_moment`); `DATE` çevrilmez |
| **N** | M gibi, ama tam gece yarısı olan değer çevrilmez |

## Eşikler

| | Ölçü | Eşik |
|---|---|---|
| T1 | Yol başına ve kaynak başına, özgün dünyadan farklı satır: bütün akışlar, aşama ve yer görünümü, sekiz günlük pencere ve sekiz haftalık geçmiş | 0 |
| T2 | Ayar yokken yazılan SQL | harfi harfine bugünkü |
| T3 | 50.000 kayıtta okuma süresi, bugünkünün (beş koşunun ortancası) | ≤ 1,25 katı |

"Bugün" de aynı ölçüye girer: fark 0 çıkarsa sorun yoktur ve hiçbir şey yapılmaz.

## Ne yapılır (ölçümden önce yazıldı)

- Bir kaynakta T1'i tutan yol o kaynak için doğrudur. Tek yol üçünü birden tutarsa o önerilir; tutmazsa hangi kaynağın hangi yolu istediği sahibe götürülür.
- Hiçbir yol yapılmadan önce sonuç sahibe gider: ayar yeni sayılar demektir.

## Denenmeyecek

- MySQL, Oracle, SQL Server (burada sunucuları yok): çevirme ifadeleri yalnız yazılabilir. MySQL'in `CONVERT_TZ`'si dilim tabloları yüklü değilse sessizce boş döner; bu bilinen bir tuzaktır, denenmedi.
- Yaz saati bitişinde iki kez yaşanan saat: naif bir kolonda hangisi olduğu bilinemez.

## Ek, ilk ölçümden sonra (2026-12-25)

İlk koşuda W yalnız Berlin'in yaz saati geçişinde ayrıldı (16 / 7.164 satır). Bakınca denemenin kör olduğu görüldü: iki dünyada saatli bir an ile yalnız günü bilinen bir tarih aynı güne düşmüyor, yani gün kurallarının farkı görülemiyor. Üçüncü bir dünya eklenir: `spike/sameday/measure.py`'nin büyütülmüş akışı, 3.000 kayıtla (saatli oluşturma ve günlük, yanında üç `DATE` kolonu, çoğu aynı günde). Eşik aynıdır (0); ilk koşunun çıktısı da saklanır.
