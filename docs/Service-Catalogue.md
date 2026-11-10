# Candidora service catalogue

The master development directive names 27 enterprise modules. The shared catalogue now gives each module a database identity and a stable public slug, while preserving the existing bounded domain tables for operational records.

## Model

`service_catalogue_items` is a hierarchical table. The seed creates one `CATEGORY` and one `SERVICE` node for each directive module, then materializes `SUBSERVICE`, `FEATURE`, `WORKFLOW`, `TASK`, and `DELIVERABLE` nodes from the module capability definitions. The node types are deliberately generic so a bounded domain can replace a generic child with a richer configuration without changing service identity.

Each service stores its description, features, deliverables, eligibility, target customers, pricing model, plan references, configuration, required documents, required workflows, SLA policy, dependencies, permissions, activation rules, renewal rules, status, and public visibility.

`service_entitlements` records activation for a user, organisation, or agency subscriber. Activation is idempotent, requires the `catalog.activate` permission, and requires an active or trial subscription. The activation record stores the selected configuration, actor, subscription reference, timestamps, and audit metadata.

`service_module_relationships` is the governed cross-module graph. The seed creates a bidirectional `CONNECTED_TO` edge for every pair of the 27 modules (702 directed edges), plus explicit `DEPENDS_ON` edges wherever a module declares another Candidora module as a dependency. This means every service can discover all adjacent modules while dependency semantics remain queryable and auditable instead of being hidden in JSON.

## Seed and API

After migrations:

```powershell
python scripts/seed-service-catalogue.py
```

Public discovery:

- `GET /api/service-catalog`
- `GET /api/service-catalog/categories`
- `GET /api/service-catalog/{slug}`
- `GET /api/service-catalog/{slug}/relationships`

Authenticated operations:

- `GET /api/service-catalog/me/entitlements`
- `POST /api/service-catalog/{service_id}/activate`
- `GET /api/service-catalog/admin/coverage`

The public marketing build is generated from `marketing-site/src/service-catalog.json` and emits `/service-marketplace.html` plus `/services/{slug}.html` for all 27 modules. Runtime product claims must continue to come from the database/API; the static marketing manifest is a publishing artifact and contains no tenant data.

## Safety boundary

The catalogue does not replace payroll, compliance, audit, finance, or HR domain models. It describes how services are discovered and activated. Sensitive actions remain subject to the domain permission, approval, audit, and provider verification gates already used by those modules.
