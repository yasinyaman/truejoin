INSERT INTO categories VALUES (1, 'Beverages', 'Soft drinks, coffees, teas'), (2, 'Dairy', 'Cheeses');
INSERT INTO suppliers VALUES (1, 'Exotic Liquids', 'UK'), (2, 'Fromages du Nord', 'France');
INSERT INTO products VALUES
    (1, 'Chai', 1, 1, 18.00, 39, 0),
    (2, 'Chang', 1, 1, 19.00, 17, 0),
    (3, 'Brie', 2, 2, 34.00, 22, 0);
INSERT INTO customers VALUES ('ALFKI', 'Alfreds', 'Germany'), ('BONAP', 'Bon app', 'France');
INSERT INTO employees VALUES
    (1, 'Davolio', 'Nancy', '1968-12-08', '2012-05-01', 2),
    (2, 'Fuller', 'Andrew', '1962-02-19', '2012-08-14', NULL);
INSERT INTO shippers VALUES (1, 'Speedy Express'), (2, 'United Package');
INSERT INTO region VALUES (1, 'Eastern'), (2, 'Western');
INSERT INTO territories VALUES ('01581', 'Westboro', 1), ('98004', 'Bellevue', 2);
INSERT INTO employee_territories VALUES (1, '01581'), (2, '98004'), (2, '01581');
INSERT INTO orders VALUES
    (10248, 'ALFKI', 1, '2024-07-04', '2024-08-01', '2024-07-16', 1, 32.38, 'Germany'),
    (10249, 'BONAP', 2, '2024-07-05', '2024-08-16', NULL, 2, 11.61, 'France'),
    (10250, 'ALFKI', 1, '2024-08-08', '2024-09-05', '2024-08-12', 2, 65.83, 'Germany');
-- The price on a line is the price agreed that day, not the catalogue's.
INSERT INTO order_details VALUES
    (10248, 1, 14.40, 10, 0),
    (10248, 3, 27.20, 5, 0.25),
    (10249, 2, 15.20, 20, 0),
    (10250, 1, 18.00, 10, 0.1),
    (10250, 2, 19.00, 5, 0),
    (10250, 3, 34.00, 2, 0.5);
