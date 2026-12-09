-- Runs once on an empty PostgreSQL data directory.
-- The backend integration tests require a database that is separate from the
-- development database so fixtures never touch developer data.
CREATE DATABASE shipshape_test;
