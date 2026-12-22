INSERT INTO res_partner VALUES (1, 'Demir Ltd'), (2, 'Ahsap AS');
-- P005 goes from the supplier straight to the customer: no receipt, no production.
-- P007 was approved and nobody wrote down when. P009 was cancelled after its goods had gone.
INSERT INTO purchase_order VALUES
    (1,  'P001', 'purchase', 1, '2026-04-06 08:00:00', '2026-04-08 08:00:00', '2026-04-22 08:00:00', 'TRY', 1000.00),
    (2,  'P002', 'purchase', 2, '2026-04-14 08:00:00', '2026-04-16 08:00:00', '2026-05-05 08:00:00', 'TRY', 2000.00),
    (3,  'P003', 'purchase', 1, '2026-04-20 08:00:00', '2026-04-22 08:00:00', '2026-05-15 08:00:00', 'TRY', 1500.00),
    (4,  'P004', 'purchase', 2, '2026-05-04 08:00:00', '2026-05-06 08:00:00', '2026-05-25 08:00:00', 'TRY',  500.00),
    (5,  'P005', 'purchase', 1, '2026-05-11 08:00:00', '2026-05-13 08:00:00', '2026-06-10 08:00:00', 'TRY',  800.00),
    (6,  'P006', 'purchase', 2, '2026-05-18 08:00:00', '2026-05-20 08:00:00', '2026-06-03 08:00:00', 'TRY', 1200.00),
    (7,  'P007', 'purchase', 1, '2026-05-19 08:00:00', NULL,                  '2026-06-01 08:00:00', 'TRY',  900.00),
    (8,  'P008', 'purchase', 2, '2026-05-25 08:00:00', '2026-06-05 08:00:00', '2026-06-05 08:00:00', 'TRY',  600.00),
    (9,  'P009', 'cancel',   1, '2026-05-05 08:00:00', '2026-05-07 08:00:00', '2026-05-20 08:00:00', 'TRY',  700.00),
    (10, 'P010', 'purchase', 2, '2026-06-02 08:00:00', '2026-06-04 08:00:00', '2026-07-10 08:00:00', 'TRY',  400.00),
    (11, 'P011', 'draft',    1, '2026-06-15 08:00:00', NULL,                  '2026-07-20 08:00:00', 'TRY',  300.00),
    (12, 'P012', 'sent',     2, '2026-05-27 08:00:00', NULL,                  '2026-06-30 08:00:00', 'TRY',  100.00);
-- Production 3 uses the material of two orders, P003 and P004.
INSERT INTO mrp_production VALUES
    (1, 'MO01', 'done',      '2026-04-27 08:00:00', '2026-05-06 08:00:00'),
    (2, 'MO02', 'done',      '2026-05-18 08:00:00', '2026-05-25 08:00:00'),
    (3, 'MO03', 'done',      '2026-06-03 08:00:00', '2026-06-09 08:00:00'),
    (4, 'MO04', 'done',      '2026-06-15 08:00:00', '2026-06-24 08:00:00'),
    (5, 'MO05', 'done',      '2026-05-26 08:00:00', '2026-06-02 08:00:00'),
    (6, 'MO06', 'progress',  '2026-06-26 08:00:00', NULL),
    (7, 'MO07', 'confirmed', NULL,                  NULL);
-- Receipt 6 was done on June 1 at 01:30 in Istanbul. Receipt 8 was typed in in June
-- with a date in May, before its order was approved. Receipt 10 has not come yet.
INSERT INTO stock_picking VALUES
    (1,  'IN01', 'incoming', 'done',     '2026-04-20 08:00:00', 1,  NULL, NULL),
    (2,  'IN02', 'incoming', 'done',     '2026-05-07 08:00:00', 2,  NULL, NULL),
    (3,  'IN03', 'incoming', 'done',     '2026-05-14 08:00:00', 3,  NULL, NULL),
    (4,  'IN04', 'incoming', 'done',     '2026-05-28 08:00:00', 4,  NULL, NULL),
    (6,  'IN06', 'incoming', 'done',     '2026-05-31 22:30:00', 6,  NULL, NULL),
    (7,  'IN07', 'incoming', 'done',     '2026-06-03 08:00:00', 7,  NULL, NULL),
    (8,  'IN08', 'incoming', 'done',     '2026-05-29 08:00:00', 8,  NULL, NULL),
    (9,  'IN09', 'incoming', 'done',     '2026-05-19 08:00:00', 9,  NULL, NULL),
    (10, 'IN10', 'incoming', 'assigned', NULL,                  10, NULL, NULL);
-- Production 1 went out in two deliveries, 21 and 22. Delivery 25 is P005's own.
-- Production 3 went out again after the reading moment (27): P003 and P004 were delivered
-- with the first, 24, and a reading that takes the last would not see them delivered yet.
INSERT INTO stock_picking VALUES
    (21, 'OUT21', 'outgoing', 'done', '2026-05-12 08:00:00', NULL, 1,    NULL),
    (22, 'OUT22', 'outgoing', 'done', '2026-05-20 08:00:00', NULL, 1,    NULL),
    (23, 'OUT23', 'outgoing', 'done', '2026-06-04 08:00:00', NULL, 2,    NULL),
    (24, 'OUT24', 'outgoing', 'done', '2026-06-16 08:00:00', NULL, 3,    NULL),
    (25, 'OUT25', 'outgoing', 'done', '2026-06-08 08:00:00', 5,    NULL, NULL),
    (26, 'OUT26', 'outgoing', 'done', '2026-06-10 08:00:00', NULL, 5,    NULL),
    (27, 'OUT27', 'outgoing', 'done', '2026-07-06 08:00:00', NULL, 3,    NULL);
-- Delivery 23 came back: a return is an incoming picking that points at the delivery.
INSERT INTO stock_picking VALUES
    (31, 'RET31', 'incoming', 'done', '2026-06-18 08:00:00', NULL, NULL, 23);
-- Receipt 2 was put away in two moves. Move 11 is only planned: its date is a plan too.
INSERT INTO stock_move VALUES
    (1,  1,  1,    'done',     '2026-04-22 08:00:00', 10),
    (2,  2,  2,    'done',     '2026-05-11 08:00:00', 12),
    (3,  2,  2,    'done',     '2026-05-13 08:00:00',  8),
    (4,  3,  3,    'done',     '2026-05-18 08:00:00', 15),
    (5,  4,  3,    'done',     '2026-06-02 08:00:00',  5),
    (6,  6,  6,    'done',     '2026-06-05 22:30:00', 12),
    (7,  7,  4,    'done',     '2026-06-10 08:00:00',  9),
    (8,  8,  7,    'done',     '2026-06-12 08:00:00',  6),
    (9,  9,  5,    'done',     '2026-05-21 08:00:00',  7),
    (11, 10, NULL, 'assigned', '2026-06-25 08:00:00',  4);
INSERT INTO mrp_workorder VALUES
    (1,  1, 'Kesim',  'done'),
    (2,  1, 'Montaj', 'done'),
    (3,  2, 'Kesim',  'done'),
    (4,  3, 'Kesim',  'done'),
    (5,  3, 'Montaj', 'done'),
    (6,  4, 'Kesim',  'done'),
    (7,  5, 'Kesim',  'cancel'),
    (8,  6, 'Kesim',  'progress'),
    (9,  6, 'Montaj', 'ready'),
    (10, 7, 'Kesim',  'ready'),
    (11, 7, 'Montaj', 'pending');
