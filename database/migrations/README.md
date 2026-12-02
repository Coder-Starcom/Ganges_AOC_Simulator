# Migrations

No migrations have been applied. `database/schema.sql` is the original legacy schema,
preserved unchanged after the move from `data/schema.sql`.

The script begins with `DROP TABLE ... CASCADE` and is therefore a **controlled rebuild**
tool, not an incremental migration. Future milestones must add forward-only migration
files here and must not run destructive DDL against an existing database without a
backup.
