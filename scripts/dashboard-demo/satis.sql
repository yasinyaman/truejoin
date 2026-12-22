-- A made-up wholesaler's sales, for the dashboard demo: no real company,
-- customer or figure. Written by setseed() and generate_series, so every
-- load gives the same rows.
--
-- What discovery has to find on its own: the lines are the rows (not the
-- orders); an order's status says which count (drafts and cancelled ones do
-- not); the line amount is the one the order's total is made of; the
-- breakdowns are three tables away at most.

SELECT setseed(0.42);

CREATE TABLE bolge (
    id INTEGER PRIMARY KEY,
    ad VARCHAR(30) NOT NULL
);
INSERT INTO bolge VALUES
    (1, 'Marmara'), (2, 'Ege'), (3, 'İç Anadolu'), (4, 'Akdeniz'), (5, 'Karadeniz');

CREATE TABLE il (
    id INTEGER PRIMARY KEY,
    ad VARCHAR(30) NOT NULL,
    bolge_id INTEGER NOT NULL REFERENCES bolge (id)
);
INSERT INTO il VALUES
    (1, 'İstanbul', 1), (2, 'Bursa', 1), (3, 'Kocaeli', 1), (4, 'Tekirdağ', 1),
    (5, 'İzmir', 2), (6, 'Manisa', 2), (7, 'Aydın', 2), (8, 'Denizli', 2),
    (9, 'Ankara', 3), (10, 'Konya', 3), (11, 'Kayseri', 3), (12, 'Eskişehir', 3),
    (13, 'Antalya', 4), (14, 'Adana', 4), (15, 'Mersin', 4),
    (16, 'Samsun', 5), (17, 'Trabzon', 5), (18, 'Ordu', 5);

CREATE TABLE personel (
    id INTEGER PRIMARY KEY,
    ad_soyad VARCHAR(60) NOT NULL,
    bolge_id INTEGER NOT NULL REFERENCES bolge (id)
);
INSERT INTO personel VALUES
    (1, 'Ayşe Demir', 1), (2, 'Mehmet Kaya', 1), (3, 'Elif Şahin', 1),
    (4, 'Burak Yıldız', 2), (5, 'Zeynep Arslan', 2), (6, 'Emre Koç', 3),
    (7, 'Selin Aydın', 3), (8, 'Can Öztürk', 4), (9, 'Deniz Polat', 4),
    (10, 'Hakan Çelik', 5);

CREATE TABLE musteri (
    id INTEGER PRIMARY KEY,
    kod VARCHAR(12) NOT NULL UNIQUE,
    unvan VARCHAR(80) NOT NULL,
    segment VARCHAR(20) NOT NULL,
    il_id INTEGER NOT NULL REFERENCES il (id),
    kayit_tarihi DATE NOT NULL
);
INSERT INTO musteri
SELECT g,
       'C' || LPAD(g::text, 5, '0'),
       (ARRAY['Yıldız', 'Anadolu', 'Ege', 'Karadeniz', 'Toros', 'Marmara', 'Bereket', 'Güven',
              'Doğa', 'Merkez', 'Kuzey', 'Güney'])[1 + floor(random() * 12)::int]
         || ' ' ||
       (ARRAY['Market', 'Gıda', 'Ticaret', 'Toptan', 'Şarküteri', 'Bakkaliye', 'Restoran',
              'Otel'])[1 + floor(random() * 8)::int]
         || ' ' || g,
       (ARRAY['Zincir market', 'Yerel market', 'Horeca', 'Toptancı'])[
         CASE WHEN random() < 0.15 THEN 1 WHEN random() < 0.55 THEN 2
              WHEN random() < 0.75 THEN 3 ELSE 4 END],
       -- More customers where more people live.
       (ARRAY[1, 1, 1, 1, 1, 2, 2, 3, 4, 5, 5, 5, 6, 7, 8, 9, 9, 9, 10, 11, 12, 13, 13, 14,
              15, 16, 17, 18])[1 + floor(random() * 28)::int],
       DATE '2023-01-01' + floor(random() * 700)::int
FROM generate_series(1, 400) AS g;

CREATE TABLE urun_grubu (
    id INTEGER PRIMARY KEY,
    ad VARCHAR(30) NOT NULL
);
INSERT INTO urun_grubu VALUES
    (1, 'İçecek'), (2, 'Süt ürünleri'), (3, 'Atıştırmalık'), (4, 'Temel gıda'),
    (5, 'Temizlik'), (6, 'Kişisel bakım');

CREATE TABLE urun (
    id INTEGER PRIMARY KEY,
    kod VARCHAR(12) NOT NULL UNIQUE,
    ad VARCHAR(60) NOT NULL,
    grup_id INTEGER NOT NULL REFERENCES urun_grubu (id),
    birim VARCHAR(8) NOT NULL,
    liste_fiyati NUMERIC(12, 2) NOT NULL
);
INSERT INTO urun
SELECT g,
       'P' || LPAD(g::text, 4, '0'),
       (ARRAY['Maden suyu', 'Meyve suyu', 'Gazoz', 'Ayran', 'Beyaz peynir', 'Kaşar', 'Yoğurt',
              'Tereyağı', 'Bisküvi', 'Kuruyemiş', 'Cips', 'Çikolata', 'Makarna', 'Pirinç',
              'Bulgur', 'Ayçiçek yağı', 'Bulaşık deterjanı', 'Çamaşır suyu', 'Yüzey temizleyici',
              'Şampuan', 'Sabun', 'Diş macunu'])[1 + ((g - 1) % 22)]
         || ' ' || (ARRAY['250 ml', '1 l', '500 g', '1 kg', '5 kg', 'koli'])[1 + ((g - 1) / 22) % 6],
       CASE WHEN (g - 1) % 22 < 4 THEN 1 WHEN (g - 1) % 22 < 8 THEN 2
            WHEN (g - 1) % 22 < 12 THEN 3 WHEN (g - 1) % 22 < 16 THEN 4
            WHEN (g - 1) % 22 < 19 THEN 5 ELSE 6 END,
       (ARRAY['adet', 'koli', 'kg'])[1 + (g % 3)],
       round((15 + random() * 285)::numeric, 2)
FROM generate_series(1, 132) AS g;

CREATE TABLE siparis (
    id INTEGER PRIMARY KEY,
    siparis_no VARCHAR(16) NOT NULL UNIQUE,
    siparis_tarihi DATE NOT NULL,
    musteri_id INTEGER NOT NULL REFERENCES musteri (id),
    -- The sales rep. Not declared, as in many a database that grew by hand: Truejoin's
    -- approved catalog (catalogs/, make_catalog.py) says what it points at.
    personel_id INTEGER NOT NULL,
    durum VARCHAR(12) NOT NULL,
    toplam_tutar NUMERIC(14, 2) NOT NULL DEFAULT 0,
    olusturma_zamani TIMESTAMP NOT NULL
);
-- Two years of orders, more of them in summer and before the year's end.
INSERT INTO siparis (id, siparis_no, siparis_tarihi, musteri_id, personel_id, durum,
                     olusturma_zamani)
SELECT g,
       'SP-' || LPAD(g::text, 6, '0'),
       d,
       1 + floor(random() * 400)::int,
       1 + floor(random() * 10)::int,
       CASE WHEN random() < 0.86 THEN 'onaylandi' WHEN random() < 0.6 THEN 'iptal'
            ELSE 'taslak' END,
       d + make_interval(hours => 8 + floor(random() * 10)::int)
FROM (
    SELECT g,
           DATE '2025-01-01' + floor(random() * 730)::int AS d
    FROM generate_series(1, 6000) AS g
) AS o
WHERE random() < 0.55 + 0.35 * abs(sin(EXTRACT(doy FROM d) / 365.0 * 3.1416 * 2));

CREATE TABLE siparis_kalemi (
    id INTEGER PRIMARY KEY,
    siparis_id INTEGER NOT NULL REFERENCES siparis (id),
    sira INTEGER NOT NULL,
    urun_id INTEGER NOT NULL REFERENCES urun (id),
    miktar NUMERIC(12, 2) NOT NULL,
    birim_fiyat NUMERIC(12, 2) NOT NULL,
    iskonto_orani NUMERIC(5, 4) NOT NULL,
    tutar NUMERIC(14, 2) NOT NULL
);
-- One to five lines an order (by its number), each a product, a quantity and a discount.
INSERT INTO siparis_kalemi
SELECT row_number() OVER (ORDER BY x.siparis_id, x.sira),
       x.siparis_id,
       x.sira,
       u.id,
       x.miktar,
       u.liste_fiyati,
       x.iskonto,
       round(x.miktar * u.liste_fiyati * (1 - x.iskonto), 2)
FROM (
    SELECT s.id AS siparis_id,
           k AS sira,
           1 + floor(random() * 132)::int AS urun_id,
           (1 + floor(random() * 40))::numeric AS miktar,
           (ARRAY[0, 0, 0, 0.05, 0.10, 0.15])[1 + floor(random() * 6)::int]::numeric AS iskonto
    FROM siparis AS s
    CROSS JOIN generate_series(1, 5) AS k
    WHERE k <= 1 + (s.id * 7919) % 5
) AS x
JOIN urun AS u ON u.id = x.urun_id;

UPDATE siparis AS s
SET toplam_tutar = t.toplam
FROM (SELECT siparis_id, SUM(tutar) AS toplam FROM siparis_kalemi GROUP BY siparis_id) AS t
WHERE t.siparis_id = s.id;
