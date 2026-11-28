-- Credentials are exclusively for the loopback-bound disposable Compose database.
REVOKE ALL ON DATABASE avelius FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE ROLE cases LOGIN PASSWORD 'cases_local';
CREATE ROLE encounters LOGIN PASSWORD 'encounters_local';
GRANT CONNECT ON DATABASE avelius TO cases, encounters;
CREATE SCHEMA cases AUTHORIZATION cases;
CREATE SCHEMA encounters AUTHORIZATION encounters;
ALTER ROLE cases SET search_path = cases;
ALTER ROLE encounters SET search_path = encounters;
