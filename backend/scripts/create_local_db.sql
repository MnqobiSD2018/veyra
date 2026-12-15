-- Creates the local development database and its login role.
-- Run as the PostgreSQL superuser, passing the password you put in backend/.env:
--   psql -U postgres -h 127.0.0.1 -v db_password=YOUR_PASSWORD -f scripts/create_local_db.sql
-- CREATEDB lets Django create (and drop) its throwaway test database.
\set ON_ERROR_STOP on
SELECT format('CREATE ROLE veyra LOGIN CREATEDB PASSWORD %L', :'db_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'veyra') \gexec
SELECT format('ALTER ROLE veyra LOGIN CREATEDB PASSWORD %L', :'db_password') \gexec
SELECT 'CREATE DATABASE veyra OWNER veyra ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'veyra') \gexec
\echo 'VEYRA database is ready.'
