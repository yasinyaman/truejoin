"""What the server says while a dashboard is found and checked, and why it refuses, in Turkish.

The server's sentences stay English (the command line prints them and an answer
names them); the console recognises each by its template here and shows the
Turkish. ``{0}`` stands for a name or a figure of the database, put back as it
came. Earlier templates win. ``tests/dashboards/test_said.py`` fails when a
sentence is reworded and this is not.
"""

_SHOWN = {
    "declared": "veritabanında tanımlı",
    "every value found there": "her değeri orada bulundu",
    "every value found there, and the lines add up to its total": (
        "her değeri orada bulundu ve satırlar toplamını tutuyor"
    ),
}
_GRAINS = {
    "day": ("gün", "günlük"),
    "week": ("hafta", "haftalık"),
    "month": ("ay", "aylık"),
    "quarter": ("çeyrek", "üç aylık"),
    "year": ("yıl", "yıllık"),
}

#: Questions, what a choice comes to, notes, checks and refusals.
SAID = {
    # -- questions
    "Which table is the dashboard made from?": "Dashboard hangi tablodan yapılsın?",
    "Are the rows of {0} lines of a document?": "{0} tablosunun satırları bir belgenin kalemleri mi?",
    "{0} declares no foreign key. Every value of these columns is a key of the table beside it, which may be chance. Which are right?": "{0} yabancı anahtar tanımlamıyor. Bu sütunların her değeri yanındaki tablonun bir anahtarı; bu rastlantı da olabilir. Hangileri doğru?",
    "{0} declare no foreign key. Every value of these columns is a key of the table beside it, which may be chance. Which are right?": "{0} yabancı anahtar tanımlamıyor. Bu sütunların her değeri yanındaki tablonun bir anahtarı; bu rastlantı da olabilir. Hangileri doğru?",
    "Which date is when it happened?": "İşlemin olduğu tarih hangisi?",
    "Which values of {0} count?": "{0} sütununun hangi değerleri sayılsın?",
    "Which of these columns say whether a row counts?": "Bir satırın sayılıp sayılmayacağını bu sütunlardan hangileri söylüyor?",
    "No column of {0} is shown to be the amount of a row. What is it?": "{0} tablosunda satırın tutarı olduğu anlaşılan bir sütun yok. Tutar hangisi?",
    "Which of these amounts is the one to show?": "Bu tutarlardan hangisi gösterilsin?",
    "{0} and {1} are the same amount in two currencies ({2} is {3} times {4}). Which is the company's?": "{0} ile {1} aynı tutarın iki para birimindeki hali ({2} = {3} × {4}). Şirketin para birimindeki hangisi?",
    "{0} and {1} are the same amount in two currencies ({2} is {3} divided by {4}). Which is the company's?": "{0} ile {1} aynı tutarın iki para birimindeki hali ({2} = {3} ÷ {4}). Şirketin para birimindeki hangisi?",
    "Amounts are in several currencies and {0} is 1 for some of them. How is an amount brought to the company's currency?": "Tutarlar birden çok para biriminde ve {0} bazılarında 1. Bir tutar şirketin para birimine nasıl çevrilir?",
    "Do rows with any of these take away from the total (returns, credit notes)?": "Bunlardan birini taşıyan satırlar toplamdan düşülmeli mi (iade, alacak dekontu)?",
    "What should the dashboard answer (at most {0} charts and {1} breakdowns)?": "Dashboard neyi cevaplasın (en çok {0} grafik, {1} kırılım)?",
    # -- what a choice comes to
    "no rows": "satır yok",
    "{0} rows, comes to {1}": "{0} satır, toplamı {1}",
    "{0} of {1} rows": "{1} satırın {0} tanesi",
    "{0} rows": "{0} satır",
    "comes to {0}": "toplamı {0}",
    "from {0} to {1}": "{0} ile {1} arası",
    "values: {0}": "değerleri: {0}",
    "reaches {0} of its rows, and is named after its key": "satırlarının {0} kadarını buluyor ve adını anahtarından alıyor",
    "reaches {0} of its rows": "satırlarının {0} kadarını buluyor",
    # -- why a table could be the one
    "{0} amounts": "{0} tutar sütunu",
    **{
        f"lines of {{0}} ({{1}} rows) through {{2}} ({shown})": (
            f"{{0}} tablosunun ({{1}} satır) kalemleri, {{2}} üzerinden ({turkish})"
        )
        for shown, turkish in _SHOWN.items()
    },
    "dated by its document: {0}": "tarihi belgesinden: {0}",
    "dated by {0}": "tarihi: {0}",
    "may be lines of {0}: nothing shows it, you will be asked": "{0} kalemleri olabilir: bunu gösteren bir şey yok, size sorulacak",
    # -- notes
    "Truejoin's approved catalog was read: {0} link(s) the database does not declare (none needed), {1} table name(s).": "Truejoin'in onaylı kataloğu okundu: veritabanının tanımlamadığı {0} bağ (gerek olmadı), {1} tablo adı.",
    "Truejoin's approved catalog was read: {0} link(s) the database does not declare ({1}), {2} table name(s).": "Truejoin'in onaylı kataloğu okundu: veritabanının tanımlamadığı {0} bağ ({1}), {2} tablo adı.",
    "The catalog's link {0} is not borne out by the data here: not used.": "Katalogdaki {0} bağını buradaki veri doğrulamıyor: kullanılmadı.",
    "Truejoin's catalog of this database is a draft: not read until it is approved.": "Bu veritabanının Truejoin kataloğu taslak: onaylanana kadar okunmaz.",
    "{0} of {1} tables were not looked at (the {2} with most rows were)": "{1} tablonun {0} tanesine bakılmadı (en çok satırı olan {2} tabloya bakıldı)",
    "{0} tables could not be read and were left out": "{0} tablo okunamadı ve dışarıda bırakıldı",
    "dates that run into the future were taken for plans, not events": "geleceğe uzanan tarihler olay değil, plan sayıldı",
    "breakdowns were ranked without looking at how they split the rows": "kırılımlar, satırları nasıl böldüklerine bakılmadan sıralandı",
    "{0}: reached through a link the database does not declare (the column is named after that table's key and every value is a key there); it is right about 97 times in 100, so look at these breakdowns": "{0}: veritabanının tanımlamadığı bir bağ üzerinden bulundu (sütun adını o tablonun anahtarından alıyor ve her değeri orada bir anahtar); bu 100 seferin yaklaşık 97'sinde doğrudur, o yüzden bu kırılımlara bakın",
    "every row is in one currency": "bütün satırlar tek para biriminde",
    "amounts are in several currencies and no rate was found": "tutarlar birden çok para biriminde ve kur bulunamadı",
    "no line amount adds up to a total of its document": "hiçbir satır tutarı belgesinin bir toplamını tutmuyor",
    "lines could not be compared with their documents: {0}": "satırlar belgeleriyle karşılaştırılamadı: {0}",
    "worked-out amounts could not be compared: {0}": "hesaplanan tutarlar karşılaştırılamadı: {0}",
    # -- checks
    "The profile selects no rows": "Profil hiçbir satır seçmiyor",
    "One row per row_id": "Her row_id için tek satır",
    "{0} rows but {1} distinct row_id: a join repeats rows (joins not shown to reach one row: {2})": "{0} satır ama {1} farklı row_id: bir birleştirme satırları çoğaltıyor (tek satıra ulaştığı gösterilemeyen birleştirmeler: {2})",
    "{0} adds up {1} different units": "{0} birbirinden farklı {1} birimi topluyor",
    "{0} is in one unit": "{0} tek birimde",
    "The lines add up to their documents": "Satırlar belgelerinin toplamını tutuyor",
    "The lines add up to {0} but their documents say {1} (more than {2} apart): a rate, a sign or a condition is off": "Satırların toplamı {0}, belgelerinin söylediği {1} (fark {2} sınırını aşıyor): bir kur, bir işaret ya da bir koşul yanlış",
    "'{0}' leaves out {1} of {2} rows and {3} of {4} of measure_1": "'{0}' {2} satırın {1} tanesini ve measure_1 toplamı {4} içinden {3} kadarını dışarıda bırakıyor",
    "'{0}' leaves out {1} of {2} rows": "'{0}' {2} satırın {1} tanesini dışarıda bırakıyor",
    "No row has a date": "Hiçbir satırın tarihi yok",
    "{0} of {1} rows have no date and will be on no chart over time": "{1} satırın {0} tanesinin tarihi yok; zaman grafiklerinde görünmeyecek",
    "From {0} to {1}": "{0} ile {1} arası",
    "{0} names every row": "{0} her satıra ad veriyor",
    "{0} of {1} rows have no {2}": "{1} satırın {0} tanesinde {2} yok",
    # -- refusals
    "Pick at least one.": "En az birini seçin.",
    "At most {0} charts.": "En çok {0} grafik.",
    "At most {0} breakdowns.": "En çok {0} kırılım.",
    "No table with an amount and a date was found: nothing to draft from.": "Tutarı ve tarihi olan bir tablo bulunamadı: taslak çıkarılacak bir şey yok.",
    "The database answered differently from the last step (its data or tables changed). Start again.": "Veritabanı bir önceki adımdan farklı cevap verdi (verisi ya da tabloları değişti). Baştan başlayın.",
    "'{0}' has no primary key: its rows cannot be told apart": "'{0}' tablosunun birincil anahtarı yok: satırları birbirinden ayırt edilemez",
    "Which currency is {0} in?": "{0} hangi para biriminde?",
    "'{0}' has no date, on itself or on its document": "'{0}' tablosunda da belgesinde de tarih yok",
}

#: What a choice is called, by what its question is about. A column's own values are
#: never looked up: they are the database's.
CHOICES = {
    # The badges: what a part of the profile rests on, and how a check came out.
    "badge": {
        "schema": "şema",
        "data": "veri",
        "reconciliation": "toplamlar",
        "human": "bir kişi",
        "catalog": "katalog",
        "model": "model",
        "history": "sorgu geçmişi",
        "unstated": "belirtilmemiş",
        "pass": "geçti",
        "info": "bilgi",
        "warn": "dikkat",
        "stop": "durdur",
    },
    "document": {
        "of {0}, through {1}": "{0} tablosunun, {1} üzerinden",
        "no: each row stands by itself": "hayır: her satır tek başına",
    },
    "links": {"{0} of {1} is a {2}": "{1} tablosunun {0} sütunu: {2}"},
    "rows": {"{0} of {1}": "{1} tablosunun {0} sütunu"},
    "measure": {
        "leave it as it is": "olduğu gibi bırak",
        "divide by {0}": "{0} değerine böl",
        "multiply by {0}": "{0} ile çarp",
        "{0} (adds up to its document's total)": "{0} (belgesinin toplamını tutuyor)",
        "{0} (adds up to its document's total over the lines where {1} is {2})": "{0} ({1} değeri {2} olan satırlarda belgesinin toplamını tutuyor)",
    },
    "currency": {
        "none, or leave it unsaid": "yok ya da belirtme",
        "The database does not say it. It is shown beside the amounts.": "Veritabanı bunu söylemiyor. Tutarların yanında gösterilir.",
    },
    # Why the server did not do it: api() in console.js looks here, for every screen. A
    # query's own errors are not in it, since one may hold a value of a database.
    "refusal": {
        # -- matching a person's words to a dashboard's menu
        "Matching a text to the menu is off (settings.dashboards.match_text).": "Metni menüyle eşleştirme kapalı (settings.dashboards.match_text).",
        "The model did not answer ({0}).": "Model yanıt vermedi ({0}).",
        "The model's answer could not be read.": "Modelin yanıtı okunamadı.",
        "The model could not be opened ({0}).": "Modele erişilemedi ({0}).",
        # -- signing in, and what a caller may do
        "API key required": "API anahtarı gerekli",
        "An API key ({0}) or a bearer token is required": "API anahtarı ({0}) ya da bearer token gerekli",
        "Invalid API key": "API anahtarı geçersiz",
        "Permission denied: '{0}' required": "İzin yok: '{0}' izni gerekli",
        "Permission denied: one of {0} required": "İzin yok: şunlardan biri gerekli: {0}",
        "Signed in, but refused: {0}": "Giriş yapıldı ama kabul edilmedi: {0}",
        "The sign-in has expired; sign in again": "Oturumun süresi doldu; yeniden giriş yapın",
        "The token has expired": "Token'ın süresi doldu",
        "The token is not valid": "Token geçerli değil",
        "The token was not issued for this server": "Token bu sunucu için verilmemiş",
        "The token was issued by another provider": "Token'ı başka bir sağlayıcı vermiş",
        "Wrong username or password": "Kullanıcı adı ya da şifre yanlış",
        "Too many failed sign-ins; try again in {0} seconds": "Çok fazla başarısız giriş; {0} saniye sonra yeniden deneyin",
        "Too many sign-ins at once; try again in a moment": "Aynı anda çok fazla giriş var; birazdan yeniden deneyin",
        "This account may not sign in here": "Bu hesap burada giriş yapamaz",
        "The directory cannot be reached": "Dizine ulaşılamıyor",
        "The directory could not check the sign-in": "Dizin girişi denetleyemedi",
        "The directory refused to start an encrypted session": "Dizin şifreli oturum başlatmayı reddetti",
        "The identity provider cannot be reached": "Kimlik sağlayıcıya ulaşılamıyor",
        "No password sign-in is configured": "Şifreyle giriş ayarlanmamış",
        "No identity provider is configured": "Kimlik sağlayıcı ayarlanmamış",
        "Nobody is signed in": "Giriş yapmış kimse yok",
        # -- keys
        "Keys cannot be handed out here: set auth.key_store to a file for them.": "Burada anahtar verilemez: önce auth.key_store ayarına anahtarların saklanacağı dosyayı yazın.",
        "Authentication is off, so a key would not be checked: turn it on first": "Kimlik doğrulama kapalı, bu yüzden anahtar denetlenmez: önce onu açın",
        "Previewing row rules needs the analytics engine (olap): it counts rows": "Satır kurallarını önizlemek için analitik motoru (olap) gerekir: satırları o sayar",
        "Unknown permission(s): {0}": "Bilinmeyen izin: {0}",
        "A key needs at least one permission": "Bir anahtara en az bir izin gerekir",
        "You are held to row rules, so you cannot hand out keys: one without them would see what you cannot": "Satır kurallarına bağlısınız, bu yüzden anahtar veremezsiniz: kuralsız bir anahtar sizin göremediğinizi görürdü",
        "You cannot give what you do not hold: {0}": "Sizde olmayan bir izni veremezsiniz: {0}",
        "A key carries the roles of whoever hands it out (yours: {0}): a role can lift masks and row rules, and leaving one off can loosen them": "Bir anahtar, onu verenin rollerini taşır (sizinkiler: {0}): bir rol maskeleri ve satır kurallarını kaldırabilir, birini eksik bırakmak da gevşetebilir",
        "A key's name is 1 to 64 letters, digits and . _ @ -, starting with a letter or digit": "Anahtar adı 1 ile 64 karakter arasında olur: harf, rakam ve . _ @ -; harf ya da rakamla başlar",
        "A key lasts 1 to {0} days, or until it is revoked": "Bir anahtar 1 ile {0} gün arasında ya da iptal edilene kadar geçerlidir",
        "Row rules: {0}": "Satır kuralları: {0}",
        "A key called {0} already exists or did": "{0} adında bir anahtar zaten var ya da eskiden vardı",
        "No key {0}": "{0} anahtarı yok",
        "{0} was revoked already": "{0} zaten iptal edilmiş",
        # -- users
        "Users cannot be made here: set auth.users.store to a file for them.": "Burada kullanıcı oluşturulamaz: önce auth.users.store ayarına kullanıcıların saklanacağı dosyayı yazın.",
        "Authentication is off, so a user would not be checked: turn it on first": "Kimlik doğrulama kapalı, bu yüzden kullanıcı denetlenmez: önce onu açın",
        "A user needs at least one permission": "Bir kullanıcıya en az bir izin gerekir",
        "You are held to row rules, so you cannot make users: one without them would see what you cannot": "Satır kurallarına bağlısınız, bu yüzden kullanıcı oluşturamazsınız: kuralsız bir kullanıcı sizin göremediğinizi görürdü",
        "A user carries the roles of whoever makes it (yours: {0}): a role can lift masks and row rules, and leaving one off can loosen them": "Bir kullanıcı, onu oluşturanın rollerini taşır (sizinkiler: {0}): bir rol maskeleri ve satır kurallarını kaldırabilir, birini eksik bırakmak da gevşetebilir",
        "You are held to row rules, so you cannot manage users": "Satır kurallarına bağlısınız, bu yüzden kullanıcıları yönetemezsiniz",
        "{0} holds more than you do: it is not yours to change": "{0} sizden fazla yetkiye sahip: bu hesabı siz değiştiremezsiniz",
        "{0} holds more than you do ({1})": "{0} sizden fazla yetkiye sahip ({1})",
        "{0} carries other roles than yours: it is not yours to change": "{0} sizinkilerden farklı roller taşıyor: bu hesabı siz değiştiremezsiniz",
        "A name is 1 to 64 letters, digits and . _ @ -, starting with a letter or digit": "Ad 1 ile 64 karakter arasında olur: harf, rakam ve . _ @ -; harf ya da rakamla başlar",
        "{0} is reserved: choose another name": "{0} ayrılmış bir ad: başka bir ad seçin",
        "A user or key called {0} already exists": "{0} adında bir kullanıcı ya da anahtar zaten var",
        "No user {0}": "{0} adında bir kullanıcı yok",
        "A password is at least {0} characters": "Şifre en az {0} karakter olmalı",
        "A password is at most {0} characters": "Şifre en çok {0} karakter olabilir",
        "A password cannot start or end with a space": "Şifre boşlukla başlayamaz ya da bitemez",
        "A password cannot be the username": "Şifre kullanıcı adıyla aynı olamaz",
        "A password cannot be made of a few repeated characters": "Şifre birkaç karakterin tekrarından oluşamaz",
        "You cannot change your own permissions or sign yourself out": "Kendi izinlerinizi değiştiremez, kendi hesabınızı kapatamazsınız",
        "Change your own password with your current one": "Kendi şifrenizi şimdiki şifrenizle değiştirin",
        "The current password is wrong": "Şimdiki şifre yanlış",
        "The new password must differ from the current one": "Yeni şifre şimdikinden farklı olmalı",
        "You cannot remove the account you are using": "Kullandığınız hesabı kaldıramazsınız",
        # -- databases
        "Databases cannot be added here: set database_store.path to a file for them.": "Burada veritabanı eklenemez: önce database_store.path ayarına veritabanlarının saklanacağı dosyayı yazın.",
        "Authentication is off, so anyone could add a database: turn it on first": "Kimlik doğrulama kapalı, bu yüzden herkes veritabanı ekleyebilirdi: önce onu açın",
        "{0} is in the configuration file: remove it there": "{0} ayar dosyasında: oradan kaldırın",
        "No database called '{0}' was added from the console": "Konsoldan '{0}' adında bir veritabanı eklenmemiş",
        "'{0}' cannot be a database name: letters, digits and underscores, starting with a letter or underscore, at most 63": "'{0}' veritabanı adı olamaz: harf, rakam ve alt çizgi, harf ya da alt çizgiyle başlar, en çok 63 karakter",
        "'{0}' is the name of one of the server's own routes": "'{0}' sunucunun kendi adreslerinden birinin adı",
        "a database called '{0}' already exists": "'{0}' adında bir veritabanı zaten var",
        "a database cannot be renamed: remove it and add it again": "bir veritabanının adı değiştirilemez: kaldırıp yeniden ekleyin",
        "cannot change {0}": "{0} değiştirilemez",
        "unknown field(s): {0}": "bilinmeyen alan: {0}",
        "missing: {0}": "eksik: {0}",
        "'{0}' is not a supported type: {1}": "'{0}' desteklenen bir tür değil: {1}",
        "the port is 1 to 65535": "port 1 ile 65535 arasında olmalı",
        "a database and a user name are needed": "bir veritabanı ve bir kullanıcı adı gerekli",
        "a read-only password needs a read-only user": "salt okunur şifre için salt okunur kullanıcı da gerekli",
        # -- settings
        "Settings cannot be changed here: set settings_store.path to a file for them.": "Burada ayar değiştirilemez: önce settings_store.path ayarına ayarların saklanacağı dosyayı yazın.",
        "Authentication is off, so anyone could change settings: turn it on first": "Kimlik doğrulama kapalı, bu yüzden herkes ayar değiştirebilirdi: önce onu açın",
        "nothing to change": "değişecek bir şey yok",
        "the server could not start with these settings: {0}": "sunucu bu ayarlarla başlayamadı: {0}",
        "{0} is not a setting the console can change": "{0} konsoldan değiştirilebilen bir ayar değil",
        "{0} is read from the configuration file only": "{0} yalnızca ayar dosyasından okunur",
        "{0} is set in the configuration file, which locks it": "{0} ayar dosyasında yazılı, bu yüzden kilitli",
        "{0} can expose data or weaken a check: confirm it by its name": "{0} verileri açığa çıkarabilir ya da bir denetimi zayıflatabilir: adını yazarak onaylayın",
        # -- the audit trail
        "Nothing to read: set audit.enabled and audit.file to keep a trail.": "Okunacak bir şey yok: iz tutmak için audit.enabled ve audit.file ayarlarını yapın.",
    },
    # Here a name the server gave a figure is looked up too ("Rows, in total").
    # The loosest templates last: "{0} by {1}" would take a whole note.
    "menu": {
        "Nothing over time is offered: the dates could not be read.": "Zaman içinde bir şey sunulmuyor: tarihler okunamadı.",
        "The rows run from {0} to {1}: fewer than {2} periods by {3}, so that is not offered.": "Satırlar {0} ile {1} arasında. Şunlara göre {2} dönemden az olduğu için sunulmuyor: {3}.",
        "Not offered, one value at most among the rows that count: {0}.": "Sunulmayanlar, sayılan satırlarda en çok bir değeri var: {0}.",
        "Shares are offered for up to {0} values: not for {1}.": "Paylar en çok {0} değer için sunulur; şunlar için sunulmuyor: {1}.",
        "Totals": "Toplamlar",
        "Over time": "Zaman içinde",
        "Rows": "Satır",
        "Documents": "Belge",
        "Average per document": "Belge başına ortalama",
        **{grain: noun for grain, (noun, _) in _GRAINS.items()},
        "No month is compared with an earlier one: the rows do not hold the whole of last month and the month before it.": "Aylar karşılaştırılmıyor: satırlar geçen ayın ve ondan önceki ayın tamamını içermiyor.",
        "{0} by {1}, last month against the same month a year before": "{1} kırılımında {0}: geçen ay ve geçen yılın aynı ayı",
        "{0} by {1}, last month against the month before": "{1} kırılımında {0}: geçen ay ve önceki ay",
        "{0}, last month against the same month a year before": "{0}: geçen ay ve geçen yılın aynı ayı",
        "{0}, last month against the month before": "{0}: geçen ay ve önceki ay",
        "{0}, in total": "{0}, toplam",
        **{f"{{0}} per {grain}": f"{{0}}, {adj}" for grain, (_, adj) in _GRAINS.items()},
        "By {0}: {1} ({2} values)": "{0} kırılımı: {1} ({2} değer)",
        "Filter by {0} (no chart)": "{0} süzgeci (grafik değil)",
        "Share of {0} by {1}": "{1} kırılımında {0} payları",
        "All figures side by side by {0}": "{0} kırılımında bütün rakamlar yan yana",
        "{0} by {1}": "{1} kırılımında {0}",
        "Number of {0}": "{0} sayısı",
    },
}
