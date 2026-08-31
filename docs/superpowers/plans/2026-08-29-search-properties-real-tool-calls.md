# SearchProperties Real Tool Calls Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Provide the Morada Arena with a database-backed searchProperties Ollama tool, seeded from catalogo_imoveis.csv, without mocks or a mandatory database.

**Architecture:** The CLI imports the CSV into a versioned PostgreSQL snapshot. During a chat, the orchestrator obtains Morada schemas, awaits ToolExecutionRouter, validates arguments in SearchPropertiesExecutor, and delegates parameterized reads to PgCatalogRepository. ToolCallEvent, ToolResultEvent, SSE serialization, and the three-iteration ceiling remain unchanged.

**Tech Stack:** Python 3.12, FastAPI, Ollama /api/chat, Psycopg 3 async, AsyncConnectionPool, PostgreSQL 14+, SQL migrations, pytest.

**Spec:** C:\Users\pedro\.codex\attachments\2a8a192b-f5cf-4826-9908-b466a85b0adf\pasted-text.txt

## Global Constraints

- src/delphi/ must not import delphi_app, FastAPI, psycopg, or psycopg_pool.
- Only src/delphi_app/store/ may import Psycopg or access the pool; repositories receive Database, not a pool.
- DELPHI_DATABASE_URL remains optional. Without a ready database, searchProperties is absent from Ollama schemas.
- Public interface names, schema descriptions, and error messages are English.
- Do not add Python dependencies, ORMs, another migration runner, or psycopg2.
- Migrations are global, forward-only, checksummed, transactional, and never edit 0001 or 0002.
- The raw CSV remains unchanged and is never read from an HTTP request path.
- The CSV currently has six source dates. The snapshot stores source_date_min and source_date_max, not one inaccurate date.
- The Morada profile owns searchProperties, so the Arena does not expose the internet-plan mock contract.
- The operational Morada tool declaration is local and ignored at `profiles/morada/ferramentas.json`, as required by the repository's client-surface hygiene rule. Tracked code and tests stay generic; when that local file is absent, the Arena has no Morada schemas rather than exposing Aurora.
- PostgreSQL partial-index predicates cannot contain subqueries. Enforce one active snapshot with a partial unique index on literal status = active.

---

## File Structure

| Path | Responsibility |
| --- | --- |
| profiles/morada/ferramentas.json (local, ignored) | Morada-only searchProperties schema, marked catalog-dependent. Its documented contract is not committed as executable profile data. |
| src/delphi_app/tools/registry.py | Tool metadata and availability filtering, with no SQL. |
| src/delphi_app/tools/execution.py | Async dispatch to real tool executors. |
| src/delphi_app/tools/search_properties.py | Strict validation and tool-result serialization. |
| src/delphi_app/store/catalog/models.py | Pure filters, result rows, parsed catalog, and import report. |
| src/delphi_app/store/catalog/protocol.py | Catalog repository protocol. |
| src/delphi_app/store/catalog/importer.py | CSV parsing, Decimal conversion, row validation. |
| src/delphi_app/store/catalog/postgres.py | Atomic imports and parameterized reads. |
| src/delphi_app/store/migrations/0003_catalog.sql | Catalog schema, constraints, and indexes. |
| src/delphi_app/cli.py and __main__.py | catalog import CLI entrypoint. |
| src/delphi_app/api.py and orchestrator.py | Dependency composition and awaited execution. |
| tests/catalog/ | Unit and PostgreSQL integration coverage. |

## Task 1: Declare the Morada tool and select it in the server

**Files:**
- Create locally (ignored): profiles/morada/ferramentas.json
- Modify: src/delphi_app/tools/registry.py
- Modify: src/delphi_app/__main__.py
- Modify: tests/test_tools.py
- Modify: tests/test_tools_mocks.py

**Interfaces:**
- ToolDefinition.requires_catalog: bool = False
- ToolRegistry.active_definitions(*, catalog_ready: bool) -> list[ToolDefinition]
- ToolRegistry.active_schemas(*, catalog_ready: bool) -> list[dict]

- [ ] **Step 1: Write the failing availability test**

    def test_catalog_tool_requires_ready_database():
        registry = ToolRegistry.from_profile([SEARCH_PROPERTIES_TOOL])
        assert registry.active_schemas(catalog_ready=False) == []
        assert [item["function"]["name"]
                for item in registry.active_schemas(catalog_ready=True)] == [
                    "searchProperties"
                ]

- [ ] **Step 2: Run it and confirm failure**

    uv run pytest tests/test_tools.py tests/test_tools_mocks.py -q

Expected: failure because requires_catalog and catalog_ready do not exist.

- [ ] **Step 3: Add the local ferramentas.json**

Declare locally exactly one tool named searchProperties. Its parameters are a closed object with required mode, enum sale/rent, optional query with maxLength 200, locations with at most five strings, propertyTypes restricted to apartamento/casa/cobertura/outro, minBedrooms 1 through 20, and positive integer maxPrice in whole BRL. Mark it requires_catalog: true. Use English descriptions. Do not add the file to Git: the repository's hygiene test explicitly prohibits real client tool surface in tracked `src/`, `tests/`, and `profiles/`.

- [ ] **Step 4: Implement filtering and profile materialization**

Add requires_catalog with default False so saved legacy tools still load. Implement:

    def active_definitions(self, *, catalog_ready: bool = True) -> list[ToolDefinition]:
        return [
            tool
            for tool in self._tools.values()
            if self.is_enabled(tool.name)
            and (catalog_ready or not tool.requires_catalog)
        ]

    def active_schemas(self, *, catalog_ready: bool = True) -> list[dict]:
        return [tool.to_ollama_schema() for tool in self.active_definitions(
            catalog_ready=catalog_ready
        )]

In serve(), load profiles/morada through load_profile(), build ToolRegistry.from_profile(profile.tools), and pass the same profile path to create_app. An absent local tool file materializes an empty registry. Do not use the reference mock seed in the Morada server.

- [ ] **Step 5: Run focused tests**

    uv run pytest tests/test_tools.py tests/test_tools_mocks.py tests/test_profile.py -q

Expected: PASS.

- [ ] **Step 6: Commit**

    git add .gitignore src/delphi_app/tools/registry.py src/delphi_app/__main__.py tests/test_tools.py tests/test_tools_mocks.py
    git commit -m "feat: declare catalog-dependent Morada tool"

## Task 2: Add pure catalog models and CSV validation

**Files:**
- Create: src/delphi_app/store/catalog/__init__.py
- Create: src/delphi_app/store/catalog/models.py
- Create: src/delphi_app/store/catalog/protocol.py
- Create: src/delphi_app/store/catalog/importer.py
- Create: tests/catalog/test_models.py
- Create: tests/catalog/test_importer.py

**Interfaces:**
- Frozen SearchFilters, PropertyResult, CatalogRow, ParsedCatalog, ImportReport.
- parse_csv(path: Path) -> ParsedCatalog.
- price_to_centavos(value: str | None) -> int.
- async CatalogRepository.search(filters: SearchFilters) -> tuple[list[PropertyResult], bool].

- [ ] **Step 1: Write failing unit tests**

Cover both valid modes; default empty location/type tuples; blank merge key, invalid mode, blank city/state/neighborhood, duplicate merge key, property_type None mapping to outro with warning, bad_flag_count above zero rejection, missing mode-specific price becoming zero with warning, and Decimal 261125.00 becoming 26_112_500.

- [ ] **Step 2: Run and confirm collection failure**

    uv run pytest tests/catalog/test_models.py tests/catalog/test_importer.py -q

Expected: collection failure because store.catalog does not yet exist.

- [ ] **Step 3: Implement types and parsing**

Use csv.DictReader, pathlib, hashlib, and Decimal. Convert money with:

    def price_to_centavos(value: str | None) -> int:
        if value is None or not value.strip():
            return 0
        decimal = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return int(decimal * 100)

Require the CSV columns _merge_key, transaction_type, property_type, price_sale_brl, rent_monthly_brl, city, state, neighborhood, title, _quality_score, _bad_flag_count, and _source_snapshot_date. Parse all accepted source dates and expose min/max dates. Reject duplicate keys before database I/O.

- [ ] **Step 4: Run focused unit tests**

    uv run pytest tests/catalog/test_models.py tests/catalog/test_importer.py -q

Expected: PASS.

- [ ] **Step 5: Commit**

    git add src/delphi_app/store/catalog tests/catalog/test_models.py tests/catalog/test_importer.py
    git commit -m "feat: validate Morada catalog input"

## Task 3: Create the catalog migration and indexes

**Files:**
- Create: src/delphi_app/store/migrations/0003_catalog.sql
- Modify: tests/test_store_migrations.py
- Modify: tests/test_store_postgres.py

**Interfaces:**
- catalog_snapshots with staging, active, and retired states.
- catalog_properties with one merge key per snapshot.

- [ ] **Step 1: Write migration assertions**

Assert that discovery finds 0003; its content creates both tables and required indexes; it contains no BEGIN, COMMIT, CREATE INDEX CONCURRENTLY, or WHERE predicate with SELECT.

- [ ] **Step 2: Run and confirm failure**

    uv run pytest tests/test_store_migrations.py -q

Expected: failure because 0003_catalog.sql is absent.

- [ ] **Step 3: Write schema**

Create catalog_snapshots with id, status, csv_path, CHAR(64) csv_hash, source_date_min, source_date_max, imported_at, row_count, rejected_count, notes, non-negative count checks, and min <= max. Add:

    CREATE UNIQUE INDEX uq_catalog_snapshot_active
      ON catalog_snapshots (status) WHERE status = 'active';

Create catalog_properties with snapshot_id FK, merge_key, transaction_type sale/rent check, non-null property_type, non-negative BIGINT price_centavos default 0, nullable physical fields, city/state/neighborhood/title, optional url, and quality_score. Add UNIQUE (snapshot_id, merge_key).

Add these B-tree indexes:

    CREATE INDEX idx_catalog_properties_browse
      ON catalog_properties (
        snapshot_id, transaction_type, quality_score DESC, price_centavos ASC, id ASC
      );
    CREATE INDEX idx_catalog_properties_city
      ON catalog_properties (snapshot_id, lower(city));
    CREATE INDEX idx_catalog_properties_neighborhood
      ON catalog_properties (snapshot_id, lower(neighborhood));
    CREATE INDEX idx_catalog_properties_type_bedrooms
      ON catalog_properties (snapshot_id, transaction_type, property_type, bedrooms);

Do not add pg_trgm or a title index for the 656-row initial catalog. Reassess a trigram extension only with a production benchmark.

- [ ] **Step 4: Run migration tests**

    uv run pytest tests/test_store_migrations.py tests/test_store_postgres.py -q

Expected: migration unit tests PASS; integration tests may SKIP only without DELPHI_TEST_DATABASE_URL.

- [ ] **Step 5: Commit**

    git add src/delphi_app/store/migrations/0003_catalog.sql tests/test_store_migrations.py tests/test_store_postgres.py
    git commit -m "feat: add catalog snapshot schema"

## Task 4: Import CSV snapshots atomically through the CLI

**Files:**
- Create: src/delphi_app/store/catalog/postgres.py
- Modify: src/delphi_app/cli.py
- Modify: src/delphi_app/__main__.py
- Create: tests/catalog/test_catalog_import_postgres.py

**Interfaces:**
- async PgCatalogRepository.import_snapshot(parsed: ParsedCatalog, source_path: Path) -> ImportReport.
- delphi catalog import --csv <path>.

- [ ] **Step 1: Write failing PostgreSQL import tests**

Using the existing DELPHI_TEST_DATABASE_URL pattern, assert: valid import creates one active snapshot; second valid import retires the first; rejected rows increment rejected_count; an exception before activation leaves the prior active snapshot unchanged; same CSV hash can create a later snapshot.

- [ ] **Step 2: Run and confirm failure**

    uv run pytest tests/catalog/test_catalog_import_postgres.py -q

Expected: collection failure until import APIs exist; a skip is expected only with no test database URL.

- [ ] **Step 3: Implement staged import and atomic promotion**

PgCatalogRepository receives Database. First create and commit a `staging` snapshot containing immutable provenance and parser rejected count. Then, in one `database.transaction()`, bulk insert accepted rows with parameter tuples, verify/update counts, retire the current active snapshot, and activate the staging snapshot. If the second phase fails, it rolls back: the prior active snapshot remains active and the new one remains staging for audit. Never activate a partial snapshot and never route import through HTTP.

- [ ] **Step 4: Add CLI dispatch**

Add catalog to __main__.PIPELINE and catalog import --csv to cli.build_parser(). Require StoreRuntime state ready, require an existing absolute CSV path, parse before database writes, call import_snapshot, print snapshot ID/counts/hash/date range, and return a nonzero code on parsing or database failure.

- [ ] **Step 5: Run focused tests**

    uv run pytest tests/catalog/test_catalog_import_postgres.py tests/test_store_postgres.py -q

Expected: PASS with a test database; SKIP only when it is not configured.

- [ ] **Step 6: Commit**

    git add src/delphi_app/store/catalog src/delphi_app/cli.py src/delphi_app/__main__.py tests/catalog/test_catalog_import_postgres.py
    git commit -m "feat: import catalog snapshots from CSV"

## Task 5: Implement parameterized active-snapshot search

**Files:**
- Modify: src/delphi_app/store/catalog/postgres.py
- Create: tests/catalog/test_postgres_query.py
- Create: tests/catalog/test_catalog_search_postgres.py

**Interfaces:**
- async PgCatalogRepository.search(filters: SearchFilters) -> tuple[list[PropertyResult], bool].

- [ ] **Step 1: Write query-builder failures**

Test that mode is a %s parameter; max_price_brl 500000 passes 50_000_000; locations and property types are parameters; hostile text does not appear in SQL; and query has LIMIT 4.

- [ ] **Step 2: Run and confirm failure**

    uv run pytest tests/catalog/test_postgres_query.py -q

Expected: failure because search() and _build_search_query() are absent.

- [ ] **Step 3: Implement fixed-clause SQL**

Select the active snapshot in a CTE and join properties. Build only clauses owned by source code. Values remain parameters. Locations match city OR neighborhood through case-insensitive equality. Text search uses p.title ILIKE %s with the percent-wrapped query as a parameter. Apply price_centavos > 0 only when maxPrice exists. End every search with:

    ORDER BY p.quality_score DESC, p.price_centavos ASC, p.id ASC
    LIMIT 4

Return rows[:3] and has_more = len(rows) == 4.

- [ ] **Step 4: Add integration cases and run them**

Cover mode, price, location, type, bedrooms, combined filters, deterministic order, cap, has_more, and inactive-snapshot exclusion.

    uv run pytest tests/catalog/test_postgres_query.py tests/catalog/test_catalog_search_postgres.py -q

Expected: unit PASS; PostgreSQL PASS with test DB and otherwise SKIP.

- [ ] **Step 5: Commit**

    git add src/delphi_app/store/catalog/postgres.py tests/catalog/test_postgres_query.py tests/catalog/test_catalog_search_postgres.py
    git commit -m "feat: search active property catalog"

## Task 6: Implement strict executor and async router

**Files:**
- Create: src/delphi_app/tools/search_properties.py
- Create: src/delphi_app/tools/execution.py
- Create: tests/catalog/test_executor.py
- Create: tests/catalog/test_router.py

**Interfaces:**
- async SearchPropertiesExecutor.run(arguments: dict) -> dict.
- async ToolExecutionRouter.execute(name: str, arguments: dict) -> dict.

- [ ] **Step 1: Write failing tests**

Cover missing/invalid mode, unknown field, invalid query/location/type/bedroom/price, exact success keys, omitted description, zero-price None, repository exception becoming catalog_unavailable, router unavailable, unknown tool, and awaited delegation.

- [ ] **Step 2: Run and confirm failure**

    uv run pytest tests/catalog/test_executor.py tests/catalog/test_router.py -q

Expected: collection failure because the modules are absent.

- [ ] **Step 3: Implement validation and serialization**

Reject every key outside mode, query, locations, propertyTypes, minBedrooms, and maxPrice. Return only English stable errors:

    {"error": "invalid_arguments", "message": "Field 'maxPrice' must be a positive integer."}
    {"error": "catalog_unavailable", "message": "Property catalog is temporarily unavailable."}

Serialize result rows with exactly id, title, price_brl, city, neighborhood, property_type, area_m2, and bedrooms. Root keys are results, has_more, and total_shown.

- [ ] **Step 4: Implement router**

The router resolves the registry definition first. A tool marked `requires_catalog` delegates to the catalog executor; a missing catalog executor returns `catalog_unavailable`. Legacy non-catalog definitions keep their registry execution path. Unknown names return `unknown_tool`. This keeps client-specific names in the ignored local profile rather than tracked source. Catch ValueError and repository exceptions so an SSE stream cannot terminate from a tool exception.

- [ ] **Step 5: Run focused tests**

    uv run pytest tests/catalog/test_executor.py tests/catalog/test_router.py -q

Expected: PASS.

- [ ] **Step 6: Commit**

    git add src/delphi_app/tools/search_properties.py src/delphi_app/tools/execution.py tests/catalog/test_executor.py tests/catalog/test_router.py
    git commit -m "feat: execute real property searches"

## Task 7: Inject the router and await execution in the orchestrator

**Files:**
- Modify: src/delphi_app/orchestrator.py
- Modify: src/delphi_app/api.py
- Modify: tests/test_orchestrator.py
- Modify: tests/test_api.py
- Modify: tests/test_api_edges.py

**Interfaces:**
- Orchestrator receives a ToolExecutionRouter and a zero-argument catalog_ready callback.
- Every ToolCallEvent executes through await router.execute().

- [ ] **Step 1: Write failing integration tests**

Use a fake async router. Assert a call is awaited, produces ToolResultEvent, its success or error JSON becomes the following role=tool message, and three iterations remain the ceiling. Add API assertions that a filesystem StoreRuntime omits searchProperties from /api/tools and Ollama payloads, while a ready runtime includes it.

- [ ] **Step 2: Run and confirm failure**

    uv run pytest tests/test_orchestrator.py tests/test_api.py tests/test_api_edges.py -q

Expected: failure because constructor injection and awaited dispatch do not exist.

- [ ] **Step 3: Compose at the FastAPI boundary**

In create_app(), build the repository and executor only when store_runtime.database() is available. The callback reads StoreRuntime status at request time; if the database becomes unavailable, active_schemas omits searchProperties. Make GET /api/tools enumerate active_definitions(catalog_ready=catalog_ready()) too, so the Arena cannot display a catalog tool that Ollama will not receive. Routes and the registry do not open pools or access SQL.

- [ ] **Step 4: Await router execution**

Replace direct synchronous registry execution with:

    result = await self._router.execute(call.tool_name, call.arguments)

Always emit ToolResultEvent and reinject the result exactly as current code does. Keep SSE names and MAX_TOOL_ITERATIONS unchanged.

- [ ] **Step 5: Run regression suite**

    uv run pytest tests/test_orchestrator.py tests/test_api.py tests/test_api_edges.py tests/test_tools.py -q

Expected: PASS.

- [ ] **Step 6: Commit**

    git add src/delphi_app/orchestrator.py src/delphi_app/api.py tests/test_orchestrator.py tests/test_api.py tests/test_api_edges.py
    git commit -m "feat: route tool calls to catalog executor"

## Task 8: Validate the real deployment path

**Files:**
- Modify: README.md or existing database operation docs only if the CLI help is not sufficient.

- [ ] **Step 1: Start PostgreSQL and migrate**

    docker compose up -d db
    $env:DELPHI_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi"
    uv run delphi db migrate

Expected: state ready, version 3 of 3.

- [ ] **Step 2: Seed the initial snapshot**

    uv run delphi catalog import --csv "C:\Users\pedro\Documents\Pedro\UFMG\IC\FUTURE_MORADA\Notebooks\dataset\data\catalogo_imoveis.csv"

Expected: active snapshot ID, accepted/rejected counts, SHA-256, and source date range. The raw CSV stays byte-for-byte unchanged.

- [ ] **Step 3: Run structural and database tests**

    uv run pytest tests/test_delphi_boundary.py tests/test_store_migrations.py tests/catalog tests/test_orchestrator.py tests/test_api.py -q

Expected: PASS. Tests requiring PostgreSQL must run rather than skip when DELPHI_TEST_DATABASE_URL is configured.

- [ ] **Step 4: Capture separate Ollama evidence**

Start uv run delphi and use POST /api/chat with a Morada property-search prompt. Confirm SSE order: tool_call searchProperties, tool_result, final generated answer. Report real model behavior separately from unit and integration tests.

- [ ] **Step 5: Commit documentation only if changed**

    git add README.md docs
    git commit -m "docs: document catalog import workflow"

Skip this commit when no documentation file changed.

## Plan Self-Review

- D1 through D10 map to Tasks 1 through 7; importer, repository, executor, router, orchestration, SSE, and integration each have a testable task.
- The plan preserves all real tool-call boundaries: no SQL in the registry, no pool outside store, no mock fallback, and no database startup requirement.
- The source-date range and legal index definitions correct checkout/data incompatibilities without changing the public tool contract.
- Out of scope: Arena-authored tool persistence, pagination cursor, leadIncome, raw CSV edits, and a PostgreSQL text-search extension without measured need.
