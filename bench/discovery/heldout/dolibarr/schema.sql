-- Held out. A small copy, written by hand, of the tables a Dolibarr sales report reads:
-- the names and the conventions are Dolibarr's, the rows are ours (data.sql).
-- What it has that the developed-against worlds lack: a prefix on every table, keys
-- named fk_*, status as a number, amounts kept twice (company currency and the
-- order's own), special lines, and a second document of the same shape (invoices).
CREATE TABLE llx_c_country (rowid INT PRIMARY KEY, code VARCHAR(2), label VARCHAR(128));
CREATE TABLE llx_societe (rowid INT PRIMARY KEY, nom VARCHAR(128), fk_pays INT, client TINYINT, datec DATETIME);
CREATE TABLE llx_user (rowid INT PRIMARY KEY, login VARCHAR(50), lastname VARCHAR(50), datec DATETIME);
CREATE TABLE llx_product (rowid INT PRIMARY KEY, ref VARCHAR(128), label VARCHAR(255), fk_product_type INT, price DOUBLE(24, 8));
CREATE TABLE llx_categorie (rowid INT PRIMARY KEY, label VARCHAR(180), type INT);
CREATE TABLE llx_categorie_product (fk_categorie INT, fk_product INT, PRIMARY KEY (fk_categorie, fk_product));
CREATE TABLE llx_commande (
    rowid INT PRIMARY KEY,
    ref VARCHAR(30),
    entity INT,
    fk_soc INT,
    fk_user_author INT,
    date_creation DATETIME,
    date_commande DATE,
    fk_statut SMALLINT,
    total_ht DOUBLE(24, 8),
    total_tva DOUBLE(24, 8),
    total_ttc DOUBLE(24, 8),
    multicurrency_code VARCHAR(3),
    multicurrency_tx DOUBLE(24, 8),
    multicurrency_total_ht DOUBLE(24, 8)
);
CREATE TABLE llx_commandedet (
    rowid INT PRIMARY KEY,
    fk_commande INT,
    fk_product INT,
    description TEXT,
    product_type INT,
    qty DOUBLE,
    subprice DOUBLE(24, 8),
    remise_percent DOUBLE,
    total_ht DOUBLE(24, 8),
    total_tva DOUBLE(24, 8),
    total_ttc DOUBLE(24, 8),
    multicurrency_total_ht DOUBLE(24, 8),
    special_code INT,
    rang INT
);
CREATE TABLE llx_facture (
    rowid INT PRIMARY KEY,
    ref VARCHAR(30),
    fk_soc INT,
    datef DATE,
    fk_statut SMALLINT,
    paye SMALLINT,
    total_ht DOUBLE(24, 8),
    total_ttc DOUBLE(24, 8)
);
CREATE TABLE llx_facturedet (
    rowid INT PRIMARY KEY,
    fk_facture INT,
    fk_product INT,
    product_type INT,
    qty DOUBLE,
    total_ht DOUBLE(24, 8)
);
CREATE TABLE llx_actioncomm (id INT PRIMARY KEY, datep DATETIME, fk_soc INT, percent SMALLINT, durationp DOUBLE);
