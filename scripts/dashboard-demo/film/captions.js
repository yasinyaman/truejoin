// What the film says, part by part: English on screen, Turkish beside it for
// demo-out/dashboard-film.tr.md (tr_md.js). record.js shows a line by its key
// and writes down when, so the Markdown file gives each line its time.
"use strict";

const PARTS = [
  {
    slug: "setup",
    title: { en: "Setup", tr: "Kurulum" },
    about: {
      en: "A PostgreSQL with a made-up wholesaler's sales, Superset 6.1, and Truejoin's console, started on this machine.",
      tr: "Uydurma bir toptancının satışlarını tutan bir PostgreSQL, Superset 6.1 ve Truejoin konsolu, bu makinede başlatılıyor.",
    },
    lines: {
      down: { en: "A clean start: whatever an earlier run kept is removed", tr: "Temiz başlangıç: önceki çalıştırmanın tuttuğu her şey siliniyor" },
      up: {
        en: "make dashboard-demo-up builds the images and runs this; here they are built already (shown 5× faster)",
        tr: "make dashboard-demo-up imajları kurar ve bunu çalıştırır; burada imajlar zaten kurulu (5 kat hızlı gösteriliyor)",
      },
      started: { en: "The sales database, Superset, and the console: each waited for until healthy", tr: "Satış veritabanı, Superset ve konsol: her biri sağlıklı olana kadar beklendi" },
      ps: { en: "The console shares Superset's network: 8088 is Superset, 8000 the console, both bound to this machine", tr: "Konsol Superset'in ağını paylaşıyor: 8088 Superset, 8000 konsol; ikisi de yalnızca bu makineye bağlı" },
      config: { en: "The console's file: no database in it. It is added from the console", tr: "Konsolun dosyası: içinde veritabanı yok. Konsoldan eklenecek" },
      superset: {
        en: "Which Superset, and as whom: file only. A browser can never change it",
        tr: "Hangi Superset ve hangi hesapla: yalnızca dosyada. Tarayıcıdan asla değiştirilemez",
      },
      connections: {
        en: "satis, as the console will name it, is Superset's connection \"Satış (demo)\"",
        tr: "Konsolun satis diye adlandıracağı veritabanı, Superset'teki \"Satış (demo)\" bağlantısıdır",
      },
    },
  },
  {
    slug: "database",
    title: { en: "Defining the database", tr: "Veritabanı tanımı" },
    about: {
      en: "Sign in with the sample key, add the sales database on the Databases page, and see its tables served at once.",
      tr: "Örnek anahtarla giriş, satış veritabanını Veritabanları sayfasından ekleme ve tablolarının hemen sunulduğunu görme.",
    },
    lines: {
      signin: { en: "The console at localhost:8000/ui: sign in with the sample admin key", tr: "localhost:8000/ui'daki konsol: örnek yönetici anahtarıyla giriş" },
      empty: { en: "Administration › Databases: nothing is served yet", tr: "Yönetim › Veritabanları: henüz hiçbir şey sunulmuyor" },
      form: { en: "Add a database: the sales PostgreSQL, with an account that may only read it", tr: "Veritabanı ekle: satış PostgreSQL'i, yalnızca okuyabilen bir hesapla" },
      wrong: { en: "A wrong password first: the test fails, and nothing is kept", tr: "Önce yanlış parola: deneme başarısız olur ve hiçbir şey saklanmaz" },
      test: { en: "The right one: Test connection", tr: "Doğrusu: Bağlantıyı dene" },
      add: { en: "Add: it is connected first and kept only if that works", tr: "Ekle: önce bağlanılır, ancak bu başarılı olursa saklanır" },
      added: { en: "Connected. The password is kept encrypted and never shown again", tr: "Bağlandı. Parola şifreli saklanır ve bir daha gösterilmez" },
      query: { en: "Query: its eight tables are served at once, without a restart", tr: "Sorgu: sekiz tablosu yeniden başlatmadan hemen sunuluyor" },
      count: { en: "One question to the data: orders by status", tr: "Veriye bir soru: duruma göre siparişler" },
    },
  },
  {
    slug: "catalog",
    title: { en: "The approved catalog", tr: "Onaylı katalog" },
    about: {
      en: "What Truejoin's catalog says about the sales tables: names, descriptions, and a link the database itself does not declare.",
      tr: "Truejoin kataloğunun satış tabloları hakkında söyledikleri: adlar, açıklamalar ve veritabanının kendisinin bildirmediği bir bağ.",
    },
    lines: {
      screen: {
        en: "Catalog: satis is approved. Written for the demo where a model's analysis and a review would be",
        tr: "Katalog: satis onaylı. Demo için, bir modelin analizi ve bir incelemenin yerine yazıldı",
      },
      tables: { en: "Every table approved: what it is called and what it holds", tr: "Her tablo onaylı: adı ve ne tuttuğu" },
      name: { en: "personel, for people: \"Sales rep\"", tr: "personel, insanlar için: \"Sales rep\"" },
      tr: { en: "The same in Turkish: \"Satış temsilcisi\"", tr: "Aynısı Türkçe: \"Satış temsilcisi\"" },
      rel: { en: "siparis.personel_id: the database declares no foreign key for it", tr: "siparis.personel_id: veritabanı bunun için yabancı anahtar bildirmiyor" },
      verified: { en: "The catalog says it points at personel.id, verified by the data", tr: "Katalog personel.id'yi gösterdiğini söylüyor; veriyle doğrulanmış" },
      read: {
        en: "Discovery reads an approved catalog, never a draft: these names and this link go into the dashboard",
        tr: "Keşif yalnızca onaylı kataloğu okur, taslağı asla: bu adlar ve bu bağ panoya girer",
      },
    },
  },
  {
    slug: "superset",
    title: { en: "Superset configuration and connection", tr: "Superset yapılandırması ve bağlantısı" },
    about: {
      en: "Where the console reads Superset's settings from, and the connection Superset itself reads the sales database with.",
      tr: "Konsolun Superset ayarlarını nereden okuduğu ve Superset'in satış veritabanını okuduğu kendi bağlantısı.",
    },
    lines: {
      settings: { en: "Administration › Settings: what the file holds is locked here", tr: "Yönetim › Ayarlar: dosyanın tuttukları burada kilitli" },
      startup: { en: "Startup (file only): read before anything else", tr: "Başlangıç (yalnızca dosya): her şeyden önce okunur" },
      superset: {
        en: "Superset's address, account and connections: shown, never changed from here. The password is not shown",
        tr: "Superset'in adresi, hesabı ve bağlantıları: gösterilir, buradan değiştirilmez. Parola gösterilmez",
      },
      login: { en: "Superset at localhost:8088 (admin / admin, a sample)", tr: "localhost:8088'deki Superset (admin / admin, örnek)" },
      list: { en: "Settings › Database Connections: \"Satış (demo)\"", tr: "Settings › Database Connections: \"Satış (demo)\"" },
      uri: {
        en: "It reads as satis_ss, an account of its own that may only read the sales tables",
        tr: "satis_ss olarak okur: yalnızca satış tablolarını okuyabilen kendi hesabı",
      },
      test: { en: "Test connection", tr: "Bağlantıyı dene (Test connection)" },
      own: {
        en: "Superset reads with its own account, not through Truejoin: Truejoin's row rules and masks do not apply there",
        tr: "Superset Truejoin üzerinden değil, kendi hesabıyla okur: Truejoin'in satır kuralları ve maskeleri orada geçerli değil",
      },
    },
  },
  {
    slug: "discovery",
    title: { en: "Discovery and certification", tr: "Keşif ve onay" },
    about: {
      en: "Truejoin reads the database's own catalog and its approved one, asks for counts and sums, asks what the data cannot say, and a person certifies the profile.",
      tr: "Truejoin veritabanının kendi kataloğunu ve onaylı kataloğu okur, sayı ve toplam sorar, verinin söyleyemediğini sorar; profili bir kişi onaylar.",
    },
    lines: {
      page: { en: "Administration › Dashboards: no profile is certified yet", tr: "Yönetim › Dashboard'lar: henüz onaylı profil yok" },
      start: { en: "Find a dashboard in satis: no rows are copied, only counts and sums are asked", tr: "satis içinde dashboard bul: satır kopyalanmaz, yalnızca sayı ve toplam sorulur" },
      survey: { en: "What a dashboard could be made from, and why", tr: "Neyden dashboard yapılabileceği ve neden" },
      catalog: {
        en: "The approved catalog was read: one link the database does not declare, eight table names",
        tr: "Onaylı katalog okundu: veritabanının bildirmediği bir bağ, sekiz tablo adı",
      },
      rows: { en: "Which orders count? Each status with how many rows and how much money", tr: "Hangi siparişler sayılsın? Her durum, kaç satır ve ne kadar tutar olduğuyla" },
      date: { en: "Which date is the sale's: the order's, or when the record was made?", tr: "Satışın tarihi hangisi: siparişin mi, kaydın oluşturulduğu an mı?" },
      change: { en: "An answer can be changed: Change goes back to that question", tr: "Bir cevap değiştirilebilir: Değiştir o soruya geri döner" },
      again: { en: "Answered again: the order date", tr: "Yeniden cevaplandı: sipariş tarihi" },
      currency: { en: "No column says which money it is: asked once, shown beside the amounts", tr: "Hangi para birimi olduğunu söyleyen sütun yok: bir kez sorulur, tutarların yanında gösterilir" },
      dims: { en: "What the dashboard should answer: totals, over time, and by each breakdown the data has", tr: "Dashboard neyi yanıtlasın: toplamlar, zaman içinde ve verideki her kırılıma göre" },
      names: {
        en: "Named as the catalog names them. The sales rep is offered only because the catalog links it",
        tr: "Kataloğun verdiği adlarla. Satış temsilcisi yalnızca katalog bağladığı için sunuluyor",
      },
      picked: { en: "Product group, customer segment, city, sales rep", tr: "Ürün grubu, müşteri segmenti, il, satış temsilcisi" },
      preview: { en: "What the dashboard will show, with the database's own figures, before anything is approved", tr: "Hiçbir şey onaylanmadan önce dashboard'un göstereceği, veritabanının kendi rakamlarıyla" },
      profile: { en: "The profile: every part with what it rests on (the schema, a check, or a person)", tr: "Profil: her parça neye dayandığıyla (şema, bir kontrol ya da bir kişi)" },
      joined: { en: "The sales rep's join rests on the catalog, and says so", tr: "Satış temsilcisinin birleşimi kataloğa dayanıyor ve bunu söylüyor" },
      checks: { en: "The checks: the lines add up to each order's total. Nothing says stop", tr: "Kontroller: satırlar her siparişin toplamını tutuyor. Durdurması gereken bir şey yok" },
      certify: { en: "Certify and keep: only a certified profile is published", tr: "Onayla ve sakla: yalnızca onaylı profil yayımlanır" },
      kept: { en: "Kept, with who certified it and how many questions it took", tr: "Saklandı; kimin onayladığı ve kaç soru sorulduğuyla" },
    },
  },
  {
    slug: "publishing",
    title: { en: "Publishing", tr: "Yayımlama" },
    about: {
      en: "Before publishing: what Superset holds and the grants its account needs. Then the dashboard is sent and its totals compared with the source's.",
      tr: "Yayımlamadan önce: Superset'te ne olduğu ve hesabının hangi yetkilere ihtiyacı olduğu. Sonra pano gönderilir ve toplamları kaynakla karşılaştırılır.",
    },
    lines: {
      open: { en: "Publish: Superset is asked what it holds first", tr: "Yayımla: önce Superset'e elinde ne olduğu sorulur" },
      state: { en: "Not published yet", tr: "Henüz yayımlanmadı" },
      grants: {
        en: "What Superset's account must be granted to read these tables, as SQL to hand to the DBA",
        tr: "Superset hesabına bu tabloları okuması için verilmesi gerekenler: DBA'ya verilecek SQL olarak",
      },
      title: { en: "A title of our own", tr: "Kendi başlığımız" },
      publish: { en: "Publish: the dashboard is tried first, its totals compared with the source's", tr: "Yayımla: pano önce denenir, toplamları kaynağınkilerle karşılaştırılır" },
      done: { en: "Published: ten charts", tr: "Yayımlandı: on grafik" },
      totals: {
        en: "The totals worked out at the source: 35.5 million over 11,939 lines of 3,996 orders",
        tr: "Kaynakta hesaplanan toplamlar: 3.996 siparişin 11.939 satırında 35,5 milyon",
      },
    },
  },
  {
    slug: "dashboard",
    title: { en: "The dashboard in Superset", tr: "Superset'te pano" },
    about: {
      en: "The published dashboard: the same totals, the four breakdowns as filters, one filter applied.",
      tr: "Yayımlanan pano: aynı toplamlar, dört kırılım filtre olarak, bir filtre uygulanıyor.",
    },
    lines: {
      open: { en: "Open in Superset: the dashboard as published", tr: "Superset'te aç: yayımlandığı haliyle pano" },
      kpis: { en: "35.5M, 3,996 orders, 11,939 lines: the same as the console's totals", tr: "35,5M, 3.996 sipariş, 11.939 satır: konsolun toplamlarıyla aynı" },
      filters: { en: "The filters are the breakdowns chosen: sales rep, product group, segment, city", tr: "Filtreler seçilen kırılımlar: temsilci, ürün grubu, segment, il" },
      pick: { en: "Customer segment = Horeca", tr: "Müşteri segmenti = Horeca" },
      applied: { en: "Applied: every chart reads only Horeca's orders", tr: "Uygulandı: her grafik yalnızca Horeca'nın siparişlerini okuyor" },
      charts: { en: "Amount over time, and by each breakdown", tr: "Zaman içinde tutar ve her kırılıma göre" },
      locked: {
        en: "Superset keeps it as managed elsewhere: its screens offer no editing",
        tr: "Superset onu dışarıdan yönetilen olarak tutar: ekranları düzenleme sunmaz",
      },
    },
  },
  {
    slug: "updates",
    title: { en: "Updates, audit and removal", tr: "Güncelleme, denetim ve kaldırma" },
    about: {
      en: "A chart changed in Superset by hand is found before it is written over; the audit trail; removing the dashboard and forgetting the profile.",
      tr: "Superset'te elle değiştirilmiş bir grafik, üzerine yazılmadan önce fark edilir; denetim kaydı; panonun kaldırılması ve profilin unutulması.",
    },
    lines: {
      open: { en: "In the console: the published dashboard, Open in Superset", tr: "Konsolda: yayımlanan pano, Superset'te aç" },
      edit: { en: "Someone changes a chart by hand: its title, in the chart's own screen", tr: "Biri bir grafiği elle değiştiriyor: başlığını, grafiğin kendi ekranında" },
      typed: { en: "A new title: \"Ürün grubuna göre ciro\"", tr: "Yeni başlık: \"Ürün grubuna göre ciro\"" },
      nosave: {
        en: "Superset will not overwrite it: the chart is managed elsewhere. Only Save as…, a new chart",
        tr: "Superset üzerine yazmıyor: grafik dışarıdan yönetiliyor. Yalnızca Farklı kaydet…, yeni bir grafik",
      },
      api: { en: "Its API still takes the change: a script, run as Superset's admin", tr: "API'si değişikliği yine de kabul ediyor: Superset'in admin'i olarak çalışan bir betik" },
      renamed: { en: "On the dashboard: \"Ürün grubuna göre ciro\"", tr: "Panoda: \"Ürün grubuna göre ciro\"" },
      again: { en: "Back in the console: Publish again", tr: "Konsola dönüş: yeniden Yayımla" },
      drift: { en: "Superset says what was changed there since: the chart, by its new name", tr: "Superset'te o zamandan beri neyin değiştiği: grafik, yeni adıyla" },
      refused: { en: "Publishing does not write over it unasked", tr: "Yayımlama sormadan üzerine yazmaz" },
      over: { en: "Write over it: the dashboard goes back to what was certified", tr: "Üzerine yaz: pano onaylanan haline döner" },
      updated: { en: "Updated, and the totals checked again", tr: "Güncellendi ve toplamlar yeniden kontrol edildi" },
      restored: { en: "In Superset: the chart's own title is back", tr: "Superset'te: grafiğin kendi başlığı geri geldi" },
      audit: { en: "Administration › Audit: who certified and published what. Names only, no value and no SQL", tr: "Yönetim › Denetim: kim neyi onayladı ve yayımladı. Yalnızca adlar; değer ve SQL yok" },
      remove: { en: "Remove from Superset: the dashboard, its charts and its dataset", tr: "Superset'ten kaldır: pano, grafikleri ve veri kümesi" },
      removed: { en: "Removed. The profile is kept", tr: "Kaldırıldı. Profil saklanıyor" },
      gone: { en: "Superset's list of dashboards: it is gone", tr: "Superset'in pano listesi: pano artık yok" },
      forget: { en: "Forget: the profile is no longer kept here", tr: "Unut: profil artık burada saklanmıyor" },
      end: { en: "From a database to a certified dashboard, all from the console", tr: "Bir veritabanından onaylı bir panoya, hepsi konsoldan" },
    },
  },
];

module.exports = { PARTS };
