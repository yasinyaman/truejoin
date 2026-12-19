-- Held out. A small copy, written by hand, of the classic "Northwind" trading schema:
-- the table and column names are that schema's, the rows are ours (data.sql).
-- What it has that the developed-against worlds lack: a line with no id of its own
-- (the key is order + product), no line total (it is price x quantity x discount),
-- no status and no total on the order.
CREATE TABLE categories (category_id SMALLINT PRIMARY KEY, category_name VARCHAR(15), description TEXT);
CREATE TABLE suppliers (supplier_id SMALLINT PRIMARY KEY, company_name VARCHAR(40), country VARCHAR(15));
CREATE TABLE products (
    product_id SMALLINT PRIMARY KEY,
    product_name VARCHAR(40),
    supplier_id SMALLINT,
    category_id SMALLINT,
    unit_price NUMERIC(10, 2),
    units_in_stock SMALLINT,
    discontinued INTEGER
);
CREATE TABLE customers (customer_id VARCHAR(5) PRIMARY KEY, company_name VARCHAR(40), country VARCHAR(15));
CREATE TABLE employees (
    employee_id SMALLINT PRIMARY KEY,
    last_name VARCHAR(20),
    first_name VARCHAR(10),
    birth_date DATE,
    hire_date DATE,
    reports_to SMALLINT
);
CREATE TABLE shippers (shipper_id SMALLINT PRIMARY KEY, company_name VARCHAR(40));
CREATE TABLE region (region_id SMALLINT PRIMARY KEY, region_description VARCHAR(60));
CREATE TABLE territories (territory_id VARCHAR(20) PRIMARY KEY, territory_description VARCHAR(60), region_id SMALLINT);
CREATE TABLE employee_territories (employee_id SMALLINT, territory_id VARCHAR(20), PRIMARY KEY (employee_id, territory_id));
CREATE TABLE orders (
    order_id SMALLINT PRIMARY KEY,
    customer_id VARCHAR(5),
    employee_id SMALLINT,
    order_date DATE,
    required_date DATE,
    shipped_date DATE,
    ship_via SMALLINT,
    freight NUMERIC(10, 2),
    ship_country VARCHAR(15)
);
CREATE TABLE order_details (
    order_id SMALLINT,
    product_id SMALLINT,
    unit_price NUMERIC(10, 2),
    quantity SMALLINT,
    discount REAL,
    PRIMARY KEY (order_id, product_id)
);
