-- A small copy, written by hand, of the tables a supply chain in Odoo is read from:
-- the names and the conventions are Odoo's, cut down to the columns a flow needs;
-- the rows are ours (data.sql). Odoo declares its foreign keys, and so does this.
-- Odoo keeps every timestamp in UTC.
CREATE TABLE res_partner (id INTEGER PRIMARY KEY, name VARCHAR(64));
CREATE TABLE purchase_order (
    id INTEGER PRIMARY KEY,
    name VARCHAR(16),
    state VARCHAR(16),
    partner_id INTEGER REFERENCES res_partner (id),
    date_order TIMESTAMP,
    date_approve TIMESTAMP,
    date_planned TIMESTAMP,
    currency VARCHAR(3),
    amount_total NUMERIC(12, 2)
);
CREATE TABLE mrp_production (
    id INTEGER PRIMARY KEY,
    name VARCHAR(16),
    state VARCHAR(16),
    date_start TIMESTAMP,
    date_finished TIMESTAMP
);
-- Receipts, deliveries and returns share one table, as they do in Odoo.
CREATE TABLE stock_picking (
    id INTEGER PRIMARY KEY,
    name VARCHAR(16),
    picking_type_code VARCHAR(16),
    state VARCHAR(16),
    date_done TIMESTAMP,
    purchase_id INTEGER REFERENCES purchase_order (id),
    production_id INTEGER REFERENCES mrp_production (id),
    return_id INTEGER REFERENCES stock_picking (id)
);
CREATE TABLE stock_move (
    id INTEGER PRIMARY KEY,
    picking_id INTEGER REFERENCES stock_picking (id),
    raw_material_production_id INTEGER REFERENCES mrp_production (id),
    state VARCHAR(16),
    date TIMESTAMP,
    product_uom_qty NUMERIC(12, 2)
);
-- Only the state of today: no column says when a work order reached it.
CREATE TABLE mrp_workorder (
    id INTEGER PRIMARY KEY,
    production_id INTEGER REFERENCES mrp_production (id),
    name VARCHAR(32),
    state VARCHAR(16)
);
