-- conversion_rate is the company's currency per one of the order's: an amount
-- becomes the company's by MULTIPLYING (100 EUR * 40 = 4000 TRY), and
-- ERPNext keeps the result beside it in the base_ column.
INSERT INTO `tabSales Order` VALUES
    ('SO-1', 1, 'Completed',  '2025-02-01', 'Ana Sirket', 'TRY', 1,  1500, 1500, 'Türkiye', NULL),
    ('SO-2', 1, 'To Deliver', '2025-07-01', 'Ana Sirket', 'EUR', 40,  100, 4000, 'Avrupa',  NULL),
    ('SO-3', 0, 'Draft',      '2026-01-01', 'Ana Sirket', 'TRY', 1,  9999, 9999, 'Türkiye', NULL),
    ('SO-4', 2, 'Cancelled',  '2026-02-01', 'Ana Sirket', 'TRY', 1,  7777, 7777, 'Türkiye', NULL),
    ('SO-5', 1, 'To Bill',    '2026-03-31', 'Ana Sirket', 'TRY', 1,   250,  250, NULL,      NULL);
INSERT INTO `tabSales Order Item` VALUES
    ('a', 'SO-1', 'Sales Order', 'Masa',     'Mobilya',  2, 1000, 1000),
    ('b', 'SO-1', 'Sales Order', 'Sandalye', 'Mobilya',  1,  500,  500),
    ('c', 'SO-2', 'Sales Order', 'Masa',     'Mobilya',  1,  100, 4000),
    ('d', 'SO-3', 'Sales Order', 'Masa',     'Mobilya', 10, 9999, 9999),
    ('e', 'SO-4', 'Sales Order', 'Sandalye', 'Mobilya',  1, 7777, 7777),
    ('f', 'SO-5', 'Sales Order', 'Lamba',    'Aksesuar', 5,  250,  250),
    ('g', 'SO-1', 'Quotation',   'Masa',     'Mobilya',  1,  123,  123);
