# getPropertyDetails Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a database-backed, optional catalog detail lookup that returns complete property records for stable IDs.

**Architecture:** Persist detail columns through migration `0004`, expose them through database-independent catalog types and a parameterized active-snapshot repository query, then serialize them through a dedicated executor. A generic catalog operation discriminator keeps Morada’s local tool surface outside versioned code while FastAPI composes both executors only with a ready database.

**Tech Stack:** Python 3.12, FastAPI lifespan, Psycopg 3 async through the existing `Database` boundary, PostgreSQL migrations, pytest/pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-08-30-get-property-details-design.md`

## Global Constraints

- Keep `DELPHI_DATABASE_URL` optional; no database may prevent ordinary startup.
- Use existing Psycopg 3 async `Database` methods only; add no dependency.
- Add a numbered, forward-only migration and never edit `0003_catalog.sql`.
- Keep `src/delphi/` independent of `delphi_app`, FastAPI, and Psycopg.
- Keep interface/error text in English and internal comments/names in Portuguese.
- Do not track Morada client schemas or tool names in `src/`, `tests/`, or `profiles/`.

---

### Task 1: Domain records and migration

**Files:**
- Modify: `src/delphi_app/store/catalog/models.py`
- Modify: `src/delphi_app/store/catalog/protocol.py`
- Create: `src/delphi_app/store/migrations/0004_catalog_detail.sql`
- Modify: `tests/catalog/test_models.py`
- Create: `tests/catalog/test_catalog_detail_migration.py`

**Interfaces:**
- Produces `PropertyDetail` and `CatalogRepository.get_by_ids(ids: list[str]) -> dict[str, PropertyDetail | None]`.
- Produces only the five missing detail columns in migration 0004.

- [ ] **Step 1: Write failing domain and migration tests**

```python
detail = PropertyDetail(merge_key="source:1", ..., accepts_fgts=None)
assert detail.condo_fee_centavos == 41_000
assert migration_sql.count("ADD COLUMN") == 5
```

- [ ] **Step 2: Run the focused tests and verify the missing symbols/migration fail.**

Run: `uv run pytest tests/catalog/test_models.py tests/catalog/test_catalog_detail_migration.py -q`

- [ ] **Step 3: Add the immutable detail type, protocol method, and 0004 SQL.**

- [ ] **Step 4: Re-run the focused tests and verify they pass.**

### Task 2: Detail import mapping and audit

**Files:**
- Modify: `src/delphi_app/store/catalog/importer.py`
- Modify: `src/delphi_app/store/catalog/models.py`
- Modify: `src/delphi_app/store/catalog/postgres.py`
- Modify: `tests/catalog/test_importer.py`
- Modify: `tests/catalog/test_postgres_import.py`

**Interfaces:**
- Produces non-negative centavo fields, a 500-character description, and per-import detail audit counts.
- Consumes the `CatalogRow` fields from Task 1 and writes values in the 0004 column order.

- [ ] **Step 1: Write failing parser tests for a normal condominium, an outlier, a missing URL, a long description, and unknown enriched flags.**

```python
assert parse_csv(path).rows[0].condo_fee_centavos == 0
assert parse_csv(path).rows[0].description == "x" * 500
```

- [ ] **Step 2: Run importer tests and verify they fail because the fields/sanitizer are absent.**

Run: `uv run pytest tests/catalog/test_importer.py tests/catalog/test_postgres_import.py -q`

- [ ] **Step 3: Implement decimal-safe sanitization, parsing, audit accounting, and INSERT values.**

- [ ] **Step 4: Re-run the importer and import tests.**

### Task 3: Active-snapshot detail lookup

**Files:**
- Modify: `src/delphi_app/store/catalog/postgres.py`
- Create: `tests/catalog/test_postgres_get_by_ids.py`
- Modify: `tests/catalog/test_catalog_search_postgres.py`

**Interfaces:**
- Produces `PgCatalogRepository.get_by_ids(ids)` with every input key in its result.
- Uses `ANY(%s)` and the active snapshot; no identifier appears in SQL text.

- [ ] **Step 1: Write failing query and repository-behavior tests.**

```python
sql, params = _build_get_by_ids_query(["x'); DROP TABLE catalog_properties; --"])
assert "DROP TABLE" not in sql
assert params == (["x'); DROP TABLE catalog_properties; --"],)
```

- [ ] **Step 2: Run the focused tests and verify the missing query method fails.**

Run: `uv run pytest tests/catalog/test_postgres_get_by_ids.py -q`

- [ ] **Step 3: Add the query builder, row mapper, and map completion logic.**

- [ ] **Step 4: Re-run focused query tests and PostgreSQL integration tests when `DELPHI_TEST_DATABASE_URL` is configured.**

### Task 4: Detail executor and generic router operation

**Files:**
- Create: `src/delphi_app/tools/get_property_details.py`
- Modify: `src/delphi_app/tools/registry.py`
- Modify: `src/delphi_app/tools/execution.py`
- Create: `tests/catalog/test_get_property_details_executor.py`
- Modify: `tests/catalog/test_router.py`
- Modify: `tests/test_tools.py`

**Interfaces:**
- Produces `GetPropertyDetailsExecutor.run(arguments: dict) -> dict`.
- Adds a generic catalog operation on `ToolDefinition`; router selects a composed executor by that operation.

- [ ] **Step 1: Write failing executor tests for validation, ten-ID truncation, serialization, unknown IDs, and contained repository failures.**

```python
result = await executor.run({"propertiesIds": ["source:1", "missing:2"]})
assert result["properties"]["missing:2"] is None
```

- [ ] **Step 2: Run executor tests and verify import/attribute failures.**

Run: `uv run pytest tests/catalog/test_get_property_details_executor.py -q`

- [ ] **Step 3: Implement the executor and minimal generic operation dispatch.**

- [ ] **Step 4: Write/run router and registry tests showing both catalog operations are unavailable without composition and legacy mock tools still behave unchanged.**

Run: `uv run pytest tests/catalog/test_router.py tests/test_tools.py -q`

### Task 5: Lifespan composition and full verification

**Files:**
- Modify: `src/delphi_app/api.py`
- Modify: `tests/test_api.py`
- Modify: `tests/test_orchestrator.py`

**Interfaces:**
- Composes search/detail executors from one `PgCatalogRepository` only after `StoreRuntime.start()` yields a database.
- Keeps `/api/tools` and Ollama schemas free of all catalog tools without a ready database.

- [ ] **Step 1: Write failing API/orchestrator tests for both declared catalog operations and their SSE result routing.**

- [ ] **Step 2: Run those tests and verify that detail dispatch is not yet composed.**

Run: `uv run pytest tests/test_api.py tests/test_orchestrator.py -q`

- [ ] **Step 3: Compose both executors in the existing lifespan without opening pools elsewhere.**

- [ ] **Step 4: Run focused catalog/API tests, then the entire test suite.**

Run: `uv run pytest tests/catalog tests/test_api.py tests/test_orchestrator.py tests/test_tools.py -q`

Run: `uv run pytest -q`

## Review

- Spec coverage: Tasks 1–5 cover forward-only storage, import sanitation/audit, active snapshot isolation, protocol validation/serialization, generic catalog availability, and application composition.
- Placeholder scan: no deferred behavior or unnamed interfaces remain.
- Type consistency: the repository map uses `PropertyDetail | None` from domain through executor; only the executor exposes BRL integers and JSON `null`.
