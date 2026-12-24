# Akışın hedefi (`goal`) — eşikler

Yazıldı: 2026-12-24, ölçümden önce. Sahibi tanıma bir hedef eklenmesini aynı gün onayladı ("eklensin"); nasıl sayılacağı denenmemişti.

## Sorun

Onaylanan panoda (2026-12-23) üstteki iki kutu tedarike özeldi: "müşteriye teslim" ve "teslim bekleyen tutar". Bir tanım akışın neye vardığını söylemediği için ekran (PR #52) bunların yerine "ilk yere yeni giren" ve "akıştaki toplam tutar"ı gösteriyor.

## Önerilen

Bir tanım, isterse, aşamalarından birini hedef olarak söyler:

```yaml
goal: delivered
```

Bundan iki sayı çıkar; ikisi de **aşama görünümünün** yanıtındadır ve iki görünümde de aynıdır:

- **varan** (`reached`): pencerede hedef aşamaya girişler. Bu, o aşamanın `inflow` sayısının kendisidir (iki kez giren iki sayılır).
- **bekleyen** (`waiting`), her ölçü için: pencerenin sonunda, tanımın sırasında **hedeften önce yazılmış** aşamalarda duranların tutarı. Tek bir sayı olarak, arkasındaki nesnelerin toplamına göre verilir ya da tutulur (bir yerin sayısının, aşamalarınınkine bakılmadan kendi sayısına göre verilmesi gibi).

"Önce" tanımın sırasıdır: hedeften sonra yazılan aşamalar (iade, kayıp, iptal) beklemez. Hedef, söylendiğinde özetin (digest) içindedir; söylemeyen bir tanım harfi harfine neyse odur. Yeni bir SQL ifadesi yoktur: iki sayı da aşama okumasının zaten getirdiği satırlardan çıkar.

Denemede paketin kodu değişmez: iki sayı, rotaların bugünkü yanıtlarından betikte hesaplanır (`trial.py`).

## El sayıları (`hand.yaml`, bu dosyayla birlikte, ölçümden önce)

İki dünyanın `expected.yaml` dosyalarındaki elle tutulmuş aşama sayılarından, elle toplanarak.

## Eşikler

| | Eşik |
|---|---|
| G1 | İki dünyada, `hand.yaml`'daki her pencere için varan ve bekleyen, rotaların aşama görünümü yanıtından hesaplananla aynıdır (en küçük grup 1) |
| G2 | **Onaylanan tasarımın kutuları geri gelir.** Tedarikte hedef `delivered` iken, tasarımın dokuz penceresinin (sekiz hafta ve otuz gün) her birinde varan = tasarımdaki "müşteriye teslim", bekleyen = tasarımdaki "teslim bekleyen tutar" (`spike/design/buckets.json`, tasarımın çizildiği veri) |
| G3 | **Hedef bir aşamadır, yer değil.** Müşteri dünyasında hedef `paid`, yeri `cash` (`invoiced` ile birlikte): en az bir pencerede yerin girişi (`by=place`, `cash`) hedefe varandan farklıdır. Farklı değilse hedef yer görünümünün yanıtından da okunabilir demektir ve öneri sadeleşir |
| G4 | **Bekleyen tek sayı olarak sunucuda verilir.** En küçük grup 3 (tedarik) ve 5 (müşteri) iken, en az bir pencerede ekranın yapabileceği tek şey (aşamaların verilen tutarlarını toplamak) hedeften önceki tutarın altında kalır; oysa arkasındaki nesneler en küçük grubun altında değildir. Hiçbir pencerede böyle değilse yeni bir sunucu sayısı gerekmez, toplamı ekran yapar |
| G5 | Yalnız bugünü tutan akışta (`work-orders`) aşama okumasında giriş de tutar da yoktur: hedefin vereceği bir şey olmaz. Öyleyse tanım böyle bir akışta hedefi reddeder |
| G6 | Yer görünümünde bekleyen, yerlerin tutarlarından hesaplanamaz: müşteri dünyasında hedefin yeri (`cash`) hem hedeften önceki (`invoiced`) hem hedefin kendisi olan aşamayı tutar; yerin tutarı ikisinin toplamıdır. En az bir pencerede "hedefin yerinden önceki yerlerin tutarı" bekleyenden farklıdır |

## Yapılacak olan (ölçümden önce yazıldı)

- G1 ve G2 tutmazsa: sayım kuralı yanlıştır, hiçbir şey yapılmaz.
- G3 ve G6 tutarsa: hedefin sayıları yalnız aşama görünümünün yanıtında verilir; ekran yer görünümündeyken aşama görünümünü de okur.
- G4 tutarsa bekleyen sunucuda tek sayı olarak verilir; tutmazsa ekran toplar ve yanıta yeni sayı eklenmez.
- G5 tutarsa bugünü tutan akışta hedef reddedilir.

## Denenmeyecek

"Önce"nin tanımın sırası yerine gözlenen geçişlerden çıkarılması; hedefin birden çok aşama olması; tutarın geçmişi (rotada yok: bekleyenin sekiz haftalık çizgisi olmaz); Oracle, MySQL, SQL Server (yeni ifade yok; sayılar aşama okumasının satırlarından çıkar, o okuma dört lehçede tutuluyor).

## Sonuç (2026-12-24; `evidence/goal-trial.txt`)

İki dünya, DuckDB, rotalar testlerin sorduğu gibi soruldu; paketin kodu değişmedi. İki kez koşuldu, sonuç aynı.

| | Sonuç |
|---|---|
| G1 | **tuttu**: tedarikte haziran: varan 4, bekleyen 3.500; mayıs: varan 1. Müşteride haziran: varan 1, bekleyen tutar 3.200, faturalanan 900; mayıs: varan 2, faturalanan 1.500. Hepsi elle yazılanla aynı |
| G2 | **tuttu**: dokuz pencerenin dokuzunda varan ve bekleyen, onaylanan tasarımın iki kutusundaki sayılarla aynı (otuz gün: 4 ve 3.500; haftalar: 1/4.800, 0/6.900, 0/7.500, 0/8.000, 2/5.200, 2/3.500, 0/3.500, 0/3.500) |
| G3 | **tuttu**: müşteride dokuz pencerenin dördünde `cash` yerine giriş, `paid` aşamasına varandan farklı (ör. 13 Mayıs haftası: yere 2 giriş, ödenen 0; 27 Mayıs haftası: yere 1, ödenen 2) |
| G4 | **tuttu**: 14 durumda ekranın toplayabildiği, tutarın altında kaldı; oysa arkasındaki nesneler en küçük grubun altında değildi (ör. tedarik, otuz gün, en küçük grup 3: aşamaların verilen tutarları 0 ediyor, dördü tutulmuş; tutar 3.500, 6 nesne hakkında) |
| G5 | **tuttu**: `work-orders` aşama okumasında giriş de ölçü de yok |
| G6 | **tuttu**: müşteride 18 karşılaştırmanın 14'ünde hedefin yerinden önceki yerlerin tutarı bekleyenden farklı (otuz gün: 2.300'e karşı 3.200; faturalanan 0'a karşı 900) |

Öyleyse, ölçümden önce yazıldığı gibi: hedef bir aşamadır; iki sayısı yalnız aşama görünümünün yanıtında verilir ve ekran yer görünümündeyken aşama görünümünü de okur; bekleyen sunucuda tek sayı olarak, arkasındaki nesnelerin toplamına göre verilir; yalnız bugünü tutan akışta hedef reddedilir.

## Denenmeyenler

- Yukarıda yazılanlar: "önce"nin gözlenen geçişlerden çıkarılması, birden çok hedef, tutarın geçmişi, öbür üç motor.
- Hedefi tanımın sırasında son yan aşamalardan sonra yazılmış bir tanım (ör. `lost` hedeften önce yazılmışsa bekleyene girer): sıranın anlamı kılavuzda söylenecek, denetlenmiyor.
- Hedefe iki kez giren bir nesne iki dünyada yok; varan, girişin kendisi olduğu için iki sayılır (girişin kuralı).
- G4'teki "arkasındaki nesne sayısı" bugün hiçbir yanıtta yok; denemede okumanın satırlarından dinlendi. Küçük grup kuralı gösterimdir, koruma değil: tek sayı olarak verilen bekleyen ile aşamaların verilen tutarlarından, tutulan aşamaların toplamı çıkarılabilir.
