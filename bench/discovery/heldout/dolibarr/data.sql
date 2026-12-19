INSERT INTO llx_c_country VALUES (1, 'FR', 'France'), (2, 'TR', 'Türkiye');
INSERT INTO llx_societe VALUES (1, 'Acme', 1, 1, '2024-01-05 09:00:00'), (2, 'Bosphorus', 2, 1, '2024-02-11 10:30:00');
INSERT INTO llx_user VALUES (1, 'admin', 'Admin', '2023-12-01 08:00:00');
INSERT INTO llx_product VALUES
    (1, 'DESK', 'Desk', 0, 500),
    (2, 'LAMP', 'Lamp', 0, 50),
    (3, 'INST', 'Install', 1, 100);
INSERT INTO llx_categorie VALUES (1, 'Furniture', 0), (2, 'Office', 0), (3, 'Lighting', 0);
-- The desk is in two categories.
INSERT INTO llx_categorie_product VALUES (1, 1), (2, 1), (3, 2);
-- fk_statut: -1 cancelled, 0 draft, 1 validated, 2 being shipped, 3 delivered.
-- Order 2 was made in lira at 40 to the euro; total_ht is always in the company's euros.
INSERT INTO llx_commande VALUES
    (1, 'CO2503-0001', 1, 1, 1, '2025-03-09 16:20:00', '2025-03-10', 1, 1200, 240, 1440, 'EUR', 1, 1200),
    (2, 'CO2504-0002', 1, 2, 1, '2025-04-01 11:00:00', '2025-04-02', 3, 800, 160, 960, 'TRY', 40, 32000),
    (3, 'CO2504-0003', 1, 1, 1, '2025-04-15 09:10:00', '2025-04-15', 0, 5000, 1000, 6000, 'EUR', 1, 5000),
    (4, 'CO2505-0004', 1, 2, 1, '2025-05-01 14:45:00', '2025-05-01', -1, 300, 60, 360, 'EUR', 1, 300),
    (5, 'CO2505-0005', 1, 1, 1, '2025-05-19 18:05:00', '2025-05-20', 2, 500, 100, 600, 'EUR', 1, 500);
-- product_type 9 is a title or subtotal line; a line with no product is free text.
INSERT INTO llx_commandedet VALUES
    (1, 1, 1, 'Desk', 0, 2, 500, 0, 1000, 200, 1200, 1000, 0, 1),
    (2, 1, 2, 'Lamp', 0, 4, 50, 0, 200, 40, 240, 200, 0, 2),
    (3, 1, NULL, 'Subtotal', 9, 0, 0, 0, 0, 0, 0, 0, 104777, 3),
    (4, 2, 1, 'Desk', 0, 1, 500, 0, 500, 100, 600, 20000, 0, 1),
    (5, 2, 3, 'Install', 1, 3, 100, 0, 300, 60, 360, 12000, 0, 2),
    (6, 3, 1, 'Desk', 0, 10, 500, 0, 5000, 1000, 6000, 5000, 0, 1),
    (7, 4, 2, 'Lamp', 0, 6, 50, 0, 300, 60, 360, 300, 0, 1),
    (8, 5, 2, 'Lamp', 0, 9, 50, 0, 450, 90, 540, 450, 0, 1),
    (9, 5, NULL, 'Delivery', 1, 1, 50, 0, 50, 10, 60, 50, 0, 2);
INSERT INTO llx_facture VALUES
    (1, 'FA2503-0001', 1, '2025-03-20', 2, 1, 1200, 1440),
    (2, 'FA2504-0002', 2, '2025-04-10', 1, 0, 800, 960);
INSERT INTO llx_facturedet VALUES (1, 1, 1, 0, 2, 1000), (2, 1, 2, 0, 4, 200), (3, 2, 1, 0, 1, 500), (4, 2, 3, 1, 3, 300);
INSERT INTO llx_actioncomm VALUES (1, '2025-03-09 16:25:00', 1, 100, 600), (2, '2025-04-01 11:05:00', 2, 100, 1200), (3, '2025-05-02 09:00:00', 2, 0, 900);
