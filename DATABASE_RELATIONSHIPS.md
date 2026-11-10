# Database relationships

See `DATABASE_RELATIONSHIP_AUDIT.md` for the full integrity decision. The current database uses explicit FKs for core domain tables and the normalized `entity_relationships` ledger for extensible cross-module edges. All new ledger rows include timestamps, actor, status and optional tenant/agency/consent scope.
