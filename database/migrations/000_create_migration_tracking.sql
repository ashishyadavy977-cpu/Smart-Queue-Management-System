-- Version: 000
-- Purpose: Track which additive database migrations have been applied.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: Drop only after later migrations have been removed.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT NOT NULL PRIMARY KEY,
    name TEXT NOT NULL,
    checksum TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
