-- Version: 000
-- Purpose: Track which additive database migrations have been applied.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: DROP TABLE schema_migrations only after all later migrations
--           have been removed or the deployment understands the reset.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(20) NOT NULL,
    name VARCHAR(255) NOT NULL,
    checksum CHAR(64) NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (version)
) ENGINE=InnoDB;
