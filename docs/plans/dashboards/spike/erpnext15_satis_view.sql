-- ERPNext 15 (MariaDB). Run by a DBA, not by Truejoin. Checked against ERPNext's Sales Analytics report.
-- Replace erpdb with the site's database.
CREATE DATABASE IF NOT EXISTS tj;
CREATE OR REPLACE SQL SECURITY DEFINER VIEW tj.satis AS
SELECT i.name             AS satir_id,
       s.name             AS siparis_id,
       s.transaction_date AS tarih,
       s.company          AS sirket,
       i.item_name        AS urun,
       i.item_group       AS kategori,
       s.territory        AS ekip,
       i.stock_qty        AS miktar,
       i.base_net_amount  AS tutar
FROM erpdb.`tabSales Order Item` i
JOIN erpdb.`tabSales Order` s ON s.name = i.parent AND i.parenttype = 'Sales Order'
WHERE s.docstatus = 1;
-- CREATE USER 'bi_ro'@'%' IDENTIFIED BY '...'; GRANT SELECT ON tj.* TO 'bi_ro'@'%';
-- Meaning differs from Odoo: ekip is the territory here, the sales team there.
