# `getPropertyDetails` catalog detail design

## Scope

Extend the optional Morada PostgreSQL catalog with a second, local-profile tool
that resolves up to ten stable `_merge_key` identifiers to complete property
details. This design implements the approved user handoff while adapting it to
the current checkout.

## Boundaries

- PostgreSQL remains optional. Without `DELPHI_DATABASE_URL`, the application
  still starts and every catalog-dependent definition stays unavailable.
- `models.py` contains immutable domain data, `protocol.py` owns the repository
  boundary, and `postgres.py` is the only layer that creates catalog SQL.
- Tool declarations remain in the ignored Morada profile. Versioned source
  must not hard-code customer tool names or schemas; it dispatches a declared
  catalog operation to a composed executor.
- Existing migration `0003_catalog.sql` already contains `bathrooms`, `suites`,
  and `url`. The forward-only `0004_catalog_detail.sql` adds only
  `condo_fee_centavos`, `iptu_centavos`, `description`, `accepts_pets`, and
  `accepts_fgts`.

## Import and persistence

`CatalogRow` gains the detail fields. The importer truncates `description` to
500 characters, maps absent pets/FGTS to `None`, and stores monetary values as
integer centavos. A condominium amount above R$10,000 is converted to zero and
reported in import audit counts; zero means unavailable/sanitized at rest and
becomes `null` at the tool boundary. IPTU is preserved without that outlier
rule. An immutable active snapshot remains the exclusive read source.

`CatalogRepository.get_by_ids(ids)` returns a map containing every requested
ID. `PgCatalogRepository` selects the active snapshot with a parameterized
`merge_key = ANY(%s)` query, maps found rows to `PropertyDetail`, and supplies
`None` for valid but unknown IDs.

## Tool behavior

The detail executor receives a closed object with `propertiesIds`. It rejects
missing, empty, non-string, blank, and over-200-character IDs as
`invalid_arguments`, validates all supplied values, then retains the first ten
IDs. On repository failure it returns `catalog_unavailable`.

Success is `{ "properties": { id: detail | null } }`. A detail has the
approved fields, converts positive centavos to integer BRL, and always includes
nullable `accepts_pets` and `accepts_fgts`. `null` conveys missing information;
it is never converted to `false`.

## Composition and verification

The generic router resolves catalog executors by the operation in a
`ToolDefinition`, so the local profile can expose both search and detail tools
without placing their customer contract in tracked source. `create_app()`
composes both only after `StoreRuntime` provides `Database` in its lifespan.

Unit tests cover domain, migration, importer, query, executor, generic router,
registry availability, and API composition. PostgreSQL and Ollama validation
are separate operational checks because they require local configuration.
