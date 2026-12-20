-- Two accounts that may only read: one for Truejoin (the catalog, counts and
-- sums while it discovers), one for Superset (the dashboard's queries). Sample
-- passwords in a public repository: the port is bound to this machine.
CREATE ROLE satis_tj LOGIN PASSWORD 'satis_tj';
CREATE ROLE satis_ss LOGIN PASSWORD 'satis_ss';
GRANT CONNECT ON DATABASE satis TO satis_tj, satis_ss;
GRANT USAGE ON SCHEMA public TO satis_tj, satis_ss;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO satis_tj, satis_ss;
-- Superset keeps its own data beside it.
CREATE ROLE superset LOGIN PASSWORD 'superset';
CREATE DATABASE superset OWNER superset;
