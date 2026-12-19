-- The same SELECT as the view, for a virtual dataset (no DDL). Checked against sale.report.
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
