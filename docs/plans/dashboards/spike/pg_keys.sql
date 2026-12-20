-- Primary key columns. Readable with SELECT-only rights, unlike information_schema.
-- $1 schema, $2 table
SELECT a.attname AS column_name
FROM pg_constraint con
JOIN pg_class t ON t.oid = con.conrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
CROSS JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
WHERE con.contype = 'p' AND n.nspname = $1 AND t.relname = $2
ORDER BY k.ord;

-- Foreign keys: one row per column pair, composite keys paired in order.
SELECT a.attname AS column_name, f.relname AS foreign_table,
       fa.attname AS foreign_column, con.conname AS constraint_name
FROM pg_constraint con
JOIN pg_class t ON t.oid = con.conrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
JOIN pg_class f ON f.oid = con.confrelid
CROSS JOIN LATERAL unnest(con.conkey, con.confkey) WITH ORDINALITY AS k(attnum, fattnum, ord)
JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
JOIN pg_attribute fa ON fa.attrelid = con.confrelid AND fa.attnum = k.fattnum
WHERE con.contype = 'f' AND n.nspname = $1 AND t.relname = $2
  AND f.relnamespace = t.relnamespace   -- a key into another schema is left out
ORDER BY con.conname, k.ord;
