-- Run once as owner on the dedicated offercheck database, after pilot.sql.
-- Keep LOGIN disabled until an operator assigns the password in secure configuration.
BEGIN;
CREATE ROLE offercheck_runtime NOLOGIN NOCREATEDB NOCREATEROLE NOINHERIT;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE TEMPORARY ON DATABASE offercheck FROM PUBLIC;
REVOKE ALL ON SCHEMA offercheck FROM PUBLIC;
GRANT CONNECT ON DATABASE offercheck TO offercheck_runtime;
GRANT USAGE ON SCHEMA offercheck TO offercheck_runtime;
GRANT SELECT ON offercheck.policy TO offercheck_runtime;
-- SELECT FOR UPDATE requires an update grant. The ID is constrained to 1.
GRANT UPDATE (id) ON offercheck.policy TO offercheck_runtime;
GRANT SELECT, INSERT ON offercheck.runs, offercheck.calls TO offercheck_runtime;
GRANT UPDATE (active, held) ON offercheck.runs TO offercheck_runtime;
GRANT UPDATE (done) ON offercheck.calls TO offercheck_runtime;
COMMIT;
