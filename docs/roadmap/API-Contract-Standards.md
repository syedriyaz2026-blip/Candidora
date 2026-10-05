# API Contract Standards

- Prefix application routes with `/api`; no version prefix currently exists.
- Use Pydantic `Input` models with `extra="forbid"`, bounded lengths, enums/literals, and explicit range validators.
- Use ISO datetime values with timezone handling at boundaries; local UI helpers convert to/from ISO.
- Use generated string IDs and filtered public responses; never return passwords, CSRF values, storage keys, encrypted secrets, or user ownership fields unless a specific protected contract requires it.
- Use paginated `{items,total,page,page_size}` for paginated list endpoints; preserve existing unpaginated contracts where changing them would break consumers.
- Mutation requests require session authentication and CSRF; ownership/membership/admin checks are server-side.
- Errors expose safe `detail`; validation detail contains locations/messages/types without raw input values. Request ID is returned in response headers.
- Duplicate or invalid lifecycle operations use 409 where established; size and rate limits use 413/429.

There is no `/v1` or `/v2` API. Compatibility is currently coordinated frontend/backend release compatibility. Any breaking contract requires a documented migration, consumer update, regression tests, and removal criteria.
