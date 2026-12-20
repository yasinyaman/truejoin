INSERT INTO tblClinic VALUES (1, 'NTH', 'Northgate Vets', 'Leeds'), (2, 'RVS', 'Riverside Animal Clinic', 'York');
INSERT INTO tblOwner VALUES
    (1, 'Hughes', 'Ann', 'LS6 2AB', '2021-04-12 10:00:00'),
    (2, 'Patel', 'Ravi', 'YO1 7HH', '2022-09-30 15:20:00'),
    (3, 'Novak', 'Eva', 'LS2 9JT', '2024-01-08 09:45:00');
INSERT INTO tblPet VALUES
    (1, 1, 'Biscuit', 'Dog', '2019-05-01', 0),
    (2, 2, 'Misty', 'Cat', '2016-11-20', 0),
    (3, 3, 'Pepper', 'Rabbit', '2022-03-14', 0),
    (4, 1, 'Toffee', 'Cat', '2020-07-07', 0);
INSERT INTO tblStaff VALUES (1, 'JW', 'Dr James Whitfield', 'V'), (2, 'SK', 'Dr Sara Kowalski', 'V'), (3, 'LM', 'Lucy Moore', 'N');
INSERT INTO tblInsurer VALUES (1, 'PetCover Mutual'), (2, 'Paws Assurance');
INSERT INTO tblItemMaster VALUES
    (1, 'CONS-STD', 'Standard consultation', 'Consultation', 'S', 42.00),
    (2, 'VAC-DHP', 'DHP booster vaccine', 'Vaccination', 'S', 55.00),
    (3, 'MED-MLX', 'Meloxicam oral 10ml', 'Medication', 'M', 18.50),
    (4, 'LAB-BLD', 'Blood panel', 'Diagnostics', 'S', 95.00),
    (5, 'MED-FLE', 'Flea spot-on 3pk', 'Medication', 'M', 24.00),
    (6, 'CONS-EMG', 'Out-of-hours consultation', 'Consultation', 'S', 120.00);
INSERT INTO tblConsult VALUES
    (1, 'C25-0101', '2025-06-02 09:15:00', '2025-06-02 09:50:00', 1, 1, 1, 'R', 0, 97.00, 19.40, NULL),
    (2, 'C25-0102', '2025-06-02 11:00:00', '2025-06-02 11:40:00', 2, 2, 2, 'R', 0, 81.00, 16.20, NULL),
    (3, 'C25-0103', '2025-06-03 22:30:00', '2025-06-04 00:10:00', 3, 1, 1, 'E', 0, 252.00, 50.40, 1),
    (4, 'C25-0104', '2025-06-04 10:00:00', NULL, 4, 2, 2, 'Q', 0, 137.00, 27.40, NULL),
    (5, 'C25-0105', '2025-06-05 14:20:00', '2025-06-05 14:55:00', 1, 2, 2, 'R', 1, 60.50, 12.10, NULL),
    (6, 'C25-0106', '2025-06-06 16:00:00', NULL, 4, 1, 1, 'R', 0, 66.00, 13.20, NULL);
INSERT INTO tblConsultLine VALUES
    (1, 1, 1, 1, 'C', 1, 42.00, 0, 42.00, 1, NULL),
    (2, 1, 2, 2, 'C', 1, 55.00, 0, 55.00, 3, NULL),
    (3, 1, 3, NULL, 'N', 0, 0, 0, 0, 1, 'Next booster due June 2026'),
    (4, 2, 1, 1, 'C', 1, 42.00, 10, 37.80, 2, NULL),
    (5, 2, 2, 5, 'C', 2, 24.00, 10, 43.20, 2, NULL),
    (6, 3, 1, 6, 'C', 1, 120.00, 0, 120.00, 1, NULL),
    (7, 3, 2, 4, 'C', 1, 95.00, 0, 95.00, 1, NULL),
    (8, 3, 3, 3, 'C', 2, 18.50, 0, 37.00, 3, NULL),
    (9, 3, 4, NULL, 'N', 0, 0, 0, 0, 1, 'Recheck in 48 hours'),
    (10, 4, 1, 1, 'C', 1, 42.00, 0, 42.00, 2, NULL),
    (11, 4, 2, 4, 'C', 1, 95.00, 0, 95.00, 2, NULL),
    (12, 5, 1, 1, 'C', 1, 42.00, 0, 42.00, 2, NULL),
    (13, 5, 2, 3, 'C', 1, 18.50, 0, 18.50, 2, NULL),
    (14, 6, 1, 1, 'C', 1, 42.00, 0, 42.00, 1, NULL),
    (15, 6, 2, 5, 'C', 1, 24.00, 0, 24.00, 1, NULL);
INSERT INTO tblPayment VALUES
    (1, 1, '2025-06-02 09:52:00', 116.40, 'CARD'),
    (2, 2, '2025-06-02 11:41:00', 97.20, 'CARD'),
    (3, 3, '2025-06-04 00:15:00', 150.00, 'CASH');
