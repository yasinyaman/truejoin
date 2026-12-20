INSERT INTO cari_hesap VALUES
    (1, '120.001', 'Yıldız Manav', 'İstanbul', 'M', TRUE),
    (2, '120.002', 'Ege Gıda Ltd', 'İzmir', 'M', TRUE),
    (3, '120.003', 'Başkent Market', 'Ankara', 'M', TRUE),
    (4, '320.001', 'Toros Tarım Koop.', 'Mersin', 'T', TRUE);
INSERT INTO urun VALUES
    (1, 'DMT-01', 'Domates', 'SEBZE', 'KG', 20.00),
    (2, 'BBR-01', 'Sivri Biber', 'SEBZE', 'KG', 30.00),
    (3, 'PRT-01', 'Portakal', 'MEYVE', 'KG', 15.00),
    (4, 'ELM-01', 'Elma', 'MEYVE', 'KG', 25.00);
INSERT INTO depo VALUES (1, 'Antalya Hal Deposu', 'Antalya'), (2, 'Mersin Soğuk Hava', 'Mersin');
INSERT INTO personel VALUES
    (1, 'P001', 'Kemal Arslan', 'PLASIYER'),
    (2, 'P002', 'Selin Koç', 'PLASIYER'),
    (3, 'S010', 'Hakan Er', 'SOFOR');
INSERT INTO sevk_fisi VALUES
    (1, 'SV-2025-0001', '2025-03-03', '2025-03-03 06:10:00', 'SAT', 1, 1, NULL, 1, '07 ABC 123', FALSE, 5454.00, NULL),
    (2, 'SV-2025-0002', '2025-03-03', '2025-03-03 07:45:00', 'SAT', 2, 1, NULL, 2, '07 ABC 123', FALSE, 5757.00, NULL),
    (3, 'SV-2025-0003', '2025-03-05', '2025-03-05 05:30:00', 'SAT', 3, 2, NULL, 1, '33 KL 456', TRUE, 6666.00, 'Müşteri teslim almadı'),
    (4, 'TR-2025-0001', '2025-03-06', '2025-03-06 18:20:00', 'TRF', NULL, 1, 2, NULL, '07 ABC 123', FALSE, NULL, 'Depolar arası'),
    (5, 'SV-2025-0004', '2025-03-07', '2025-03-08 09:00:00', 'SAT', 1, 2, NULL, 2, '33 KL 456', FALSE, 6969.00, NULL),
    (6, 'KN-2025-0001', '2025-03-08', '2025-03-08 06:00:00', 'KON', 4, 2, NULL, 1, '33 KL 456', FALSE, 12625.00, 'Konsinye'),
    (7, 'SV-2025-0005', '2025-03-10', '2025-03-10 06:40:00', 'SAT', 3, 1, NULL, 1, '07 ABC 123', FALSE, 3939.00, NULL);
INSERT INTO sevk_kalemi VALUES
    (1, 1, 1, 1, 'MAL', 20, 220.00, 20.00, 18.00, 0, 1),
    (2, 1, 2, 3, 'MAL', 10, 165.00, 15.00, 12.00, 0, 1),
    (3, 1, 3, 4, 'NUM', 1, 11.00, 1.00, 0, 0, 1),
    (4, 2, 1, 2, 'MAL', 15, 160.00, 10.00, 28.00, 5, 1),
    (5, 2, 2, 1, 'MAL', 10, 110.00, 10.00, 18.00, 5, 1),
    (6, 3, 1, 4, 'MAL', 30, 330.00, 30.00, 22.00, 0, 1),
    (7, 4, 1, 3, 'MAL', 40, 640.00, 40.00, 9.00, 0, 0),
    (8, 5, 1, 4, 'MAL', 25, 270.00, 20.00, 24.00, 10, 1),
    (9, 5, 2, 3, 'MAL', 8, 130.00, 10.00, 12.50, 0, 1),
    (10, 6, 1, 2, 'MAL', 50, 520.00, 20.00, 25.00, 0, 1),
    (11, 7, 1, 1, 'MAL', 12, 130.00, 10.00, 17.50, 0, 1),
    (12, 7, 2, 2, 'MAL', 6, 64.00, 4.00, 30.00, 0, 1),
    (13, 7, 3, 3, 'NUM', 1, 12.00, 2.00, 0, 0, 1);
INSERT INTO tahsilat VALUES
    (1, 1, '2025-03-05', 5454.00, 'HAVALE'),
    (2, 2, '2025-03-10', 3000.00, 'CEK'),
    (3, 1, '2025-03-12', 6969.00, 'HAVALE');
