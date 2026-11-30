# Database migrations

These migrations are additive and must not be run against production until they
have been tested against a disposable MySQL 8 database with a copy of the
current schema.

Each migration has a numeric version and a purpose comment. Migration 000
creates `schema_migrations`. The migration runner records the version, file
name, SHA-256 checksum, and application timestamp after all statements succeed.

Run from the project root:

```bash
flask --app app migrate-database
```

The runner skips versions already present in `schema_migrations`. It does not
change or recreate existing tables. Before an upgrade, back up the database
and verify that existing foreign keys and seed records still exist.

Migrations 005 and later are tracked additive migrations. Do not rerun them
manually after they have been recorded, because they add columns, constraints,
and indexes.

Rollback instructions are in each migration file. Rollbacks are intentionally
manual and must preserve existing records.
