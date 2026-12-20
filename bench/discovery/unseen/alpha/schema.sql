CREATE TABLE cari_hesap (
    id INTEGER PRIMARY KEY,
    cari_kod VARCHAR(20),
    unvan VARCHAR(100),
    il VARCHAR(30),
    cari_tipi CHAR(1),
    aktif BOOLEAN
);
CREATE TABLE urun (
    id INTEGER PRIMARY KEY,
    urun_kodu VARCHAR(20),
    urun_adi VARCHAR(60),
    urun_grubu VARCHAR(20),
    birim VARCHAR(5),
    liste_fiyati NUMERIC(12, 2)
);
CREATE TABLE depo (id INTEGER PRIMARY KEY, depo_adi VARCHAR(40), sehir VARCHAR(30));
CREATE TABLE personel (id INTEGER PRIMARY KEY, sicil_no VARCHAR(10), ad_soyad VARCHAR(60), gorev VARCHAR(20));
CREATE TABLE sevk_fisi (
    id INTEGER PRIMARY KEY,
    fis_no VARCHAR(20),
    fis_tarihi DATE,
    kayit_zamani TIMESTAMP,
    fis_turu VARCHAR(3),
    alici_cari INTEGER,
    cikis_depo INTEGER,
    hedef_depo INTEGER,
    plasiyer INTEGER,
    plaka VARCHAR(12),
    iptal BOOLEAN,
    kdv_dahil_toplam NUMERIC(14, 2),
    aciklama VARCHAR(200)
);
CREATE TABLE sevk_kalemi (
    id INTEGER PRIMARY KEY,
    fis_ref INTEGER,
    sira INTEGER,
    stok INTEGER,
    kalem_tipi VARCHAR(3),
    kasa_adet INTEGER,
    brut_kg NUMERIC(10, 2),
    dara_kg NUMERIC(10, 2),
    kg_fiyati NUMERIC(10, 2),
    iskonto_yuzde NUMERIC(5, 2),
    kdv_orani NUMERIC(5, 2)
);
CREATE TABLE tahsilat (
    id INTEGER PRIMARY KEY,
    cari INTEGER,
    tahsilat_tarihi DATE,
    tutar NUMERIC(14, 2),
    odeme_sekli VARCHAR(10)
);
