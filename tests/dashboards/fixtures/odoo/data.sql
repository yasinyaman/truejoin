INSERT INTO res_company VALUES (1, 'Ana Sirket', 'TRY'), (2, 'US Branch', 'USD');
INSERT INTO crm_team VALUES (1, '{"en_US": "Sales", "tr_TR": "Satış"}'), (2, '{"en_US": "Website", "tr_TR": "Web"}');
INSERT INTO product_category VALUES (1, 'Mobilya'), (2, 'Aksesuar');
INSERT INTO product_template VALUES
    (1, '{"en_US": "Desk", "tr_TR": "Masa"}', 1),
    (2, '{"en_US": "Chair", "tr_TR": "Sandalye"}', 1),
    (3, '{"en_US": "Lamp", "tr_TR": "Lamba"}', 2),
    (4, '{"en_US": "Cable"}', 2);
INSERT INTO product_product VALUES (1, 1), (2, 2), (3, 3), (4, 4);
-- currency_rate is the order's currency per one of the company's: an amount
-- becomes the company's by DIVIDING by it (100 EUR / 0.025 = 4000 TRY).
INSERT INTO sale_order VALUES
    (1, 'S001', 'sale',   '2025-01-15 10:00:00', 1, 'TRY', 1,     1,    1500.00),
    (2, 'S002', 'sale',   '2025-06-10 09:00:00', 1, 'EUR', 0.025, 1,     100.00),
    (3, 'S003', 'sale',   '2026-03-31 22:30:00', 1, 'TRY', 1,     2,     250.00),
    (4, 'S004', 'draft',  '2026-05-02 11:00:00', 1, 'TRY', 1,     1,    9999.00),
    (5, 'S005', 'cancel', '2026-05-03 11:00:00', 1, 'TRY', 1,     2,    7777.00),
    (6, 'S006', 'sent',   '2026-06-01 11:00:00', 1, 'TRY', 1,     1,     300.00),
    (7, 'S007', 'sale',   '2026-11-20 12:00:00', 2, 'USD', 1,     2,     200.00),
    (8, 'S008', 'sale',   '2026-12-01 08:00:00', 1, 'TRY', 1,     NULL,   50.00);
INSERT INTO sale_order_line VALUES
    (1,  1, 1,    NULL,           1000.00,  2),
    (2,  1, 2,    NULL,            500.00,  1),
    (3,  2, 1,    NULL,            100.00,  1),
    (4,  3, 3,    NULL,            250.00,  5),
    (5,  3, NULL, 'line_section',    0.00,  0),
    (6,  3, NULL, 'line_note',       0.00,  0),
    (7,  4, 1,    NULL,           9999.00, 10),
    (8,  5, 2,    NULL,           7777.00,  1),
    (9,  6, 2,    NULL,            300.00,  1),
    (10, 7, 2,    NULL,            200.00,  3),
    (11, 8, 4,    NULL,             50.00,  1);
INSERT INTO sale_order_tag_rel VALUES (1, 1), (1, 2);
