# Database relationship audit

## Typed relationship foundations

The schema already uses foreign keys for organizations, users, agencies, jobs, applications, consent, contracts, submissions, placements, offers, onboarding and employees. These remain authoritative for domain invariants.

## New relationship ledger

`entity_relationships` is a normalized append-oriented edge table with:

- scalar endpoint type/id pairs for extensible entity kinds;
- typed foreign keys for organization, agency, consent and actors;
- relationship type, scope type/id and source attribution;
- active/revoked/expired status and valid-until timestamps;
- created/revoked actor references and reason;
- JSON metadata only for bounded, non-relational evidence;
- indexes for subject, target, scope and tenant queries;
- a nullable unique dedupe key so revoked history can coexist with a later active edge.

## Integrity decisions

Polymorphic endpoints cannot have a single SQL foreign key without creating a sparse union table. The ledger therefore validates endpoint existence in `relationship_engine.py`, while typed domain tables retain actual FK enforcement. This is intentional and documented; it prevents replacing the existing domain model with an unbounded JSON graph.

## Migration

Alembic revision: `ci12345678901_entity_relationship_ledger.py`  
Down revision: `ch12345678901` (service catalogue)

## Follow-up

Add first-class provider/legal-entity/subsidiary tables where product behavior requires them, then migrate the corresponding ledger endpoint types to typed foreign keys without changing the API contract.
