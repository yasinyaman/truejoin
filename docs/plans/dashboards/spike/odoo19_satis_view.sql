-- Odoo 19 (PostgreSQL). Run by a DBA, not by Truejoin. Checked against Odoo's own sale.report.
CREATE SCHEMA IF NOT EXISTS tj;
CREATE OR REPLACE VIEW tj.satis AS
SELECT l.id                                                   AS satir_id,
       s.id::text                                             AS siparis_id,
       s.date_order::date                                     AS tarih,
       s.company_id::text                                     AS sirket,
       COALESCE(t.name->>'tr_TR', t.name->>'en_US')           AS urun,
       c.complete_name                                        AS kategori,
       COALESCE(tm.name->>'tr_TR', tm.name->>'en_US')         AS ekip,
       l.product_uom_qty                                      AS miktar,
       l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1) AS tutar
FROM public.sale_order_line l
JOIN public.sale_order s            ON s.id = l.order_id
LEFT JOIN public.product_product p  ON p.id = l.product_id
LEFT JOIN public.product_template t ON t.id = p.product_tmpl_id
LEFT JOIN public.product_category c ON c.id = t.categ_id
LEFT JOIN public.crm_team tm        ON tm.id = s.team_id
WHERE s.state = 'sale' AND l.display_type IS NULL AND l.product_id IS NOT NULL;
-- CREATE ROLE bi_ro LOGIN PASSWORD '...';
-- GRANT USAGE ON SCHEMA tj TO bi_ro; GRANT SELECT ON tj.satis TO bi_ro;
-- Known gap: miktar is in the line's own unit; Odoo's report converts units.
