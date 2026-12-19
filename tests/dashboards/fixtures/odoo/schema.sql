-- A small copy, written by hand, of the tables an Odoo sales dashboard reads:
-- the names and the conventions are Odoo 19's, the rows are ours (data.sql).
-- Odoo declares its foreign keys, and so does this.
CREATE TABLE res_company (id INTEGER PRIMARY KEY, name VARCHAR(64), currency VARCHAR(3));
CREATE TABLE crm_team (id INTEGER PRIMARY KEY, name JSONB);
CREATE TABLE product_category (id INTEGER PRIMARY KEY, complete_name VARCHAR(64));
CREATE TABLE product_template (id INTEGER PRIMARY KEY, name JSONB, categ_id INTEGER REFERENCES product_category (id));
CREATE TABLE product_product (id INTEGER PRIMARY KEY, product_tmpl_id INTEGER REFERENCES product_template (id));
CREATE TABLE sale_order (
    id INTEGER PRIMARY KEY,
    name VARCHAR(16),
    state VARCHAR(16),
    date_order TIMESTAMP,
    company_id INTEGER REFERENCES res_company (id),
    currency VARCHAR(3),
    currency_rate NUMERIC(12, 6),
    team_id INTEGER REFERENCES crm_team (id),
    amount_untaxed NUMERIC(12, 2)
);
CREATE TABLE sale_order_line (
    id INTEGER PRIMARY KEY,
    order_id INTEGER REFERENCES sale_order (id),
    product_id INTEGER REFERENCES product_product (id),
    display_type VARCHAR(16),
    price_subtotal NUMERIC(12, 2),
    product_uom_qty NUMERIC(12, 2)
);
CREATE TABLE sale_order_tag_rel (order_id INTEGER REFERENCES sale_order (id), tag_id INTEGER);
