-- A small copy, written by hand, of the tables an ERPNext sales dashboard reads:
-- the names and the conventions are ERPNext 15's, the rows are ours (data.sql).
CREATE TABLE `tabSales Order` (
    `name` VARCHAR(140) PRIMARY KEY,
    `docstatus` INT,
    `status` VARCHAR(140),
    `transaction_date` DATE,
    `company` VARCHAR(140),
    `currency` VARCHAR(140),
    `conversion_rate` DECIMAL(21, 9),
    `net_total` DECIMAL(21, 9),
    `base_net_total` DECIMAL(21, 9),
    `territory` VARCHAR(140),
    `_user_tags` TEXT
);
CREATE TABLE `tabSales Order Item` (
    `name` VARCHAR(140) PRIMARY KEY,
    `parent` VARCHAR(140),
    `parenttype` VARCHAR(140),
    `item_name` VARCHAR(140),
    `item_group` VARCHAR(140),
    `stock_qty` DECIMAL(21, 9),
    `net_amount` DECIMAL(21, 9),
    `base_net_amount` DECIMAL(21, 9)
);
