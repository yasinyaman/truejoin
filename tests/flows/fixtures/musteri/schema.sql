-- A small copy, written by hand, of the tables a customer's way through ERPNext is read
-- from: the names and the conventions are ERPNext's, cut down to the columns a flow
-- needs; the rows are ours (data.sql). Keys are text and no foreign key is declared.
CREATE TABLE `tabLead` (
    `name` VARCHAR(140) PRIMARY KEY,
    `lead_name` VARCHAR(140),
    `creation` DATETIME
);
CREATE TABLE `tabOpportunity` (
    `name` VARCHAR(140) PRIMARY KEY,
    `party_name` VARCHAR(140),
    `status` VARCHAR(140),
    `currency` VARCHAR(140),
    `opportunity_amount` DECIMAL(21, 9)
);
CREATE TABLE `tabQuotation` (
    `name` VARCHAR(140) PRIMARY KEY,
    `docstatus` INT,
    `opportunity` VARCHAR(140),
    `transaction_date` DATE
);
CREATE TABLE `tabSales Order` (
    `name` VARCHAR(140) PRIMARY KEY,
    `docstatus` INT,
    `transaction_date` DATE
);
CREATE TABLE `tabSales Order Item` (
    `name` VARCHAR(140) PRIMARY KEY,
    `parent` VARCHAR(140),
    `prevdoc_docname` VARCHAR(140),
    `amount` DECIMAL(21, 9)
);
CREATE TABLE `tabSales Invoice` (
    `name` VARCHAR(140) PRIMARY KEY,
    `docstatus` INT,
    `posting_date` DATE,
    `due_date` DATE,
    `grand_total` DECIMAL(21, 9)
);
CREATE TABLE `tabSales Invoice Item` (
    `name` VARCHAR(140) PRIMARY KEY,
    `parent` VARCHAR(140),
    `sales_order` VARCHAR(140),
    `amount` DECIMAL(21, 9)
);
CREATE TABLE `tabPayment Entry` (
    `name` VARCHAR(140) PRIMARY KEY,
    `docstatus` INT,
    `posting_date` DATE,
    `paid_amount` DECIMAL(21, 9)
);
CREATE TABLE `tabPayment Entry Reference` (
    `name` VARCHAR(140) PRIMARY KEY,
    `parent` VARCHAR(140),
    `reference_name` VARCHAR(140),
    `allocated_amount` DECIMAL(21, 9)
);
-- The change log. ERPNext keeps the old and new values of a change inside one JSON
-- column; here each has a column of its own.
CREATE TABLE `tabVersion` (
    `name` VARCHAR(140) PRIMARY KEY,
    `ref_doctype` VARCHAR(140),
    `docname` VARCHAR(140),
    `old_value` VARCHAR(140),
    `new_value` VARCHAR(140),
    `creation` DATETIME
);
