INSERT INTO `tabLead` VALUES
    ('LEAD-01', 'Akin',  '2026-04-02 09:00:00'),
    ('LEAD-02', 'Bora',  '2026-04-03 09:00:00'),
    ('LEAD-03', 'Ceren', '2026-04-20 09:00:00'),
    ('LEAD-04', 'Deniz', '2026-05-04 09:00:00'),
    ('LEAD-05', 'Ege',   '2026-05-05 09:00:00'),
    ('LEAD-06', 'Fidan', '2026-05-07 09:00:00'),
    ('LEAD-07', 'Gul',   '2026-05-11 09:00:00'),
    ('LEAD-08', 'Hale',  '2026-05-14 09:00:00'),
    ('LEAD-09', 'Ipek',  '2026-06-03 09:00:00'),
    ('LEAD-10', 'Jale',  '2026-05-20 09:00:00'),
    ('LEAD-11', 'Kaya',  '2026-06-12 09:00:00'),
    ('LEAD-12', 'Lale',  '2026-05-06 09:00:00');
-- OPP-n came from LEAD-n. status is the one of today; there is no OPP-13 any more.
INSERT INTO `tabOpportunity` VALUES
    ('OPP-01', 'LEAD-01', 'Converted', 'TRY', 1000),
    ('OPP-02', 'LEAD-02', 'Converted', 'TRY', 2000),
    ('OPP-03', 'LEAD-03', 'Converted', 'TRY', 1500),
    ('OPP-04', 'LEAD-04', 'Lost',      'TRY',  800),
    ('OPP-05', 'LEAD-05', 'Converted', 'TRY', 1200),
    ('OPP-06', 'LEAD-06', 'Converted', 'TRY',  600),
    ('OPP-07', 'LEAD-07', 'Converted', 'TRY',  900),
    ('OPP-08', 'LEAD-08', 'Open',      'TRY',  400),
    ('OPP-09', 'LEAD-09', 'Quotation', 'TRY',  700),
    ('OPP-12', 'LEAD-12', 'Lost',      'TRY',  300);
-- docstatus: 0 is a draft, 1 submitted, 2 cancelled after it was submitted.
INSERT INTO `tabQuotation` VALUES
    ('QTN-01', 1, 'OPP-01', '2026-04-14'),
    ('QTN-02', 1, 'OPP-02', '2026-04-16'),
    ('QTN-03', 1, 'OPP-03', '2026-05-05'),
    ('QTN-04', 1, 'OPP-04', '2026-05-13'),
    ('QTN-05', 1, 'OPP-05', '2026-06-11'),
    ('QTN-06', 1, 'OPP-06', '2026-05-18'),
    ('QTN-07', 1, 'OPP-07', '2026-06-02'),
    ('QTN-08', 0, 'OPP-08', '2026-06-04'),
    ('QTN-09', 1, 'OPP-09', '2026-06-16');
INSERT INTO `tabSales Order` VALUES
    ('SO-01', 1, '2026-04-21'),
    ('SO-02', 1, '2026-04-28'),
    ('SO-03', 1, '2026-05-12'),
    ('SO-05', 1, '2026-06-18'),
    ('SO-06', 2, '2026-05-25'),
    ('SO-07', 1, '2026-06-08');
INSERT INTO `tabSales Order Item` VALUES
    ('soi-1', 'SO-01', 'QTN-01', 1000),
    ('soi-2', 'SO-02', 'QTN-02', 2000),
    ('soi-3', 'SO-03', 'QTN-03', 1000),
    ('soi-4', 'SO-03', 'QTN-03',  500),
    ('soi-5', 'SO-05', 'QTN-05', 1200),
    ('soi-6', 'SO-06', 'QTN-06',  600),
    ('soi-7', 'SO-07', 'QTN-07',  900);
-- INV-01 bills two orders, SO-01 and SO-02.
INSERT INTO `tabSales Invoice` VALUES
    ('INV-01', 1, '2026-05-08', '2026-05-15', 3000),
    ('INV-02', 1, '2026-05-26', '2026-06-15', 1500),
    ('INV-03', 1, '2026-06-22', '2026-07-22',  900);
INSERT INTO `tabSales Invoice Item` VALUES
    ('sii-1', 'INV-01', 'SO-01', 1000),
    ('sii-2', 'INV-01', 'SO-02', 2000),
    ('sii-3', 'INV-02', 'SO-03', 1500),
    ('sii-4', 'INV-03', 'SO-07',  900);
-- PAY-03 is still a draft.
INSERT INTO `tabPayment Entry` VALUES
    ('PAY-01', 1, '2026-05-20', 3000),
    ('PAY-02', 1, '2026-06-09', 1500),
    ('PAY-03', 0, '2026-06-29',  900);
INSERT INTO `tabPayment Entry Reference` VALUES
    ('per-1', 'PAY-01', 'INV-01', 3000),
    ('per-2', 'PAY-02', 'INV-02', 1500),
    ('per-3', 'PAY-03', 'INV-03',  900);
-- What people changed by hand. The statuses that follow from a document (Quotation,
-- Converted) are set by the product and leave no row here. OPP-13 was deleted; its log stayed.
INSERT INTO `tabVersion` VALUES
    ('v01', 'Opportunity', 'OPP-01', NULL,   'Open',      '2026-04-07 10:00:00'),
    ('v02', 'Opportunity', 'OPP-02', NULL,   'Open',      '2026-04-09 10:00:00'),
    ('v03', 'Opportunity', 'OPP-03', NULL,   'Open',      '2026-04-27 10:00:00'),
    ('v04', 'Opportunity', 'OPP-04', NULL,   'Open',      '2026-05-06 10:00:00'),
    ('v05', 'Opportunity', 'OPP-05', NULL,   'Open',      '2026-05-08 10:00:00'),
    ('v06', 'Opportunity', 'OPP-06', NULL,   'Open',      '2026-05-11 10:00:00'),
    ('v07', 'Opportunity', 'OPP-13', NULL,   'Open',      '2026-05-12 10:00:00'),
    ('v08', 'Opportunity', 'OPP-12', NULL,   'Open',      '2026-05-15 10:00:00'),
    ('v09', 'Opportunity', 'OPP-07', NULL,   'Open',      '2026-05-18 10:00:00'),
    ('v10', 'Opportunity', 'OPP-13', 'Open', 'Lost',      '2026-05-21 10:00:00'),
    ('v11', 'Opportunity', 'OPP-05', 'Open', 'Lost',      '2026-05-22 10:00:00'),
    ('v12', 'Opportunity', 'OPP-04', 'Quotation', 'Lost', '2026-05-27 10:00:00'),
    ('v13', 'Opportunity', 'OPP-08', NULL,   'Open',      '2026-05-28 10:00:00'),
    ('v14', 'Opportunity', 'OPP-05', 'Lost', 'Open',      '2026-06-05 10:00:00'),
    ('v15', 'Opportunity', 'OPP-09', NULL,   'Open',      '2026-06-09 10:00:00'),
    ('v16', 'Sales Order', 'SO-06',  'To Bill', 'Cancelled', '2026-06-10 10:00:00'),
    ('v17', 'Opportunity', 'OPP-12', 'Open', 'Lost',      '2026-06-16 10:00:00');
