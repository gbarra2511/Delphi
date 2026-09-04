# Arena lead-write policy implementation plan

> Execute locally with TDD. Preserve the optional PostgreSQL boundary and the
> existing dirty worktree; stage only files belonging to this change.

**Goal:** Make `update_lead_data` executable, idempotent, and observable for
both Arena models under dry-run, human-confirmed, and automatic write modes.

**Architecture:** Tool definitions declare generic operation/capability/effect
metadata.  A per-turn execution context authorizes only the selected model.
The router applies generic write policy and delegates lead validation and SQL
to a lead executor/repository.  SSE carries additive execution metadata, and
the Arena groups call/result pairs by call id.

**Stack:** Python 3.12, FastAPI, psycopg 3 async, Pydantic, React, TypeScript,
Tailwind, Vitest/pytest.

---

## Task 1: Lock the tool-file compatibility contract

**Files:** `tests/test_tools.py`, `src/delphi_app/tools/registry.py`,
`src/delphi_app/profile.py`, `src/delphi_app/api.py`

1. Add tests loading the root legacy fields and preserving them through save.
2. Add a failing test for profile-first/root-fallback composition.
3. Normalize old catalog aliases into generic metadata.
4. Make writes atomic and API mutations transactional in memory.
5. Run `uv run pytest tests/test_tools.py tests/test_api.py -q`.

## Task 2: Add the lead persistence domain

**Files:** `src/delphi_app/store/migrations/0005_leads.sql`,
`src/delphi_app/store/leads/{__init__,models,protocol,postgres}.py`,
`tests/leads/test_postgres_leads.py`

1. Write skipped-without-DSN integration tests for create/update, idempotent
   replay, conflicting replay, and proposal confirmation.
2. Add the forward-only migration for leads, updates, and pending proposals.
3. Implement parameterized async psycopg repository operations.
4. Run the lead tests; confirm the expected skip without
   `DELPHI_TEST_DATABASE_URL`.

## Task 3: Implement side-effect policy in the execution router

**Files:** `src/delphi_app/tools/execution.py`,
`src/delphi_app/tools/lead_update.py`, `tests/test_tool_write_policy.py`

1. Test both-model visibility and the three policies.
2. Test first-valid-write wins, repeated calls, unavailable database, and no
   personal data in public result payloads.
3. Add execution context/outcome and the lead executor.
4. Keep non-database mocks and catalog executors compatible.
5. Run the focused router and executor tests.

## Task 4: Wire request, stream, confirmation, and runtime refresh

**Files:** `src/delphi_app/api.py`, `src/delphi_app/orchestrator.py`,
`src/delphi_app/runtime/base.py`, `src/delphi_app/store/api.py`,
`tests/test_api.py`, `tests/test_orchestrator.py`,
`tests/test_store_admin_api.py`

1. Test request defaults/validation and additive SSE fields.
2. Test confirmation endpoint idempotency and lead-context event.
3. Pass per-target contexts through the orchestrator.
4. Recompose executors after store changes and query real catalog readiness.
5. Run focused API/orchestrator/store tests.

## Task 5: Harden model streaming

**Files:** `src/delphi_app/runtime/ollama.py`,
`src/delphi_app/orchestrator.py`, `tests/test_ollama_runtime.py`,
`tests/test_orchestrator.py`

1. Add tests for bounded HTTP timeouts and missing terminal events.
2. Add tests for partial assistant text before a call and aggregated metrics.
3. Convert pump failures to model-scoped errors and await cancellation.
4. Bound/de-duplicate Arena targets at the API boundary.
5. Run the focused runtime/orchestrator tests.

## Task 6: Build the Arena control and trace

**Files:** `frontend/src/features/arena/{api,useArena,ArenaPage}.tsx`,
`frontend/src/features/arena/components/Arena.tsx`,
`frontend/src/shared/i18n/dicionario.ts`, `tests/test_frontend_architecture.py`

1. Add source-contract tests for labelled policy controls, writer selection,
   call-id pairing, textual states, and confirmation action.
2. Add the compact progressive policy control to the top strip.
3. Group calls/results by call id and show expandable arguments plus outcome.
4. Implement confirmation loading/error/success without using green.
5. Run frontend architecture tests, format check, TypeScript build, and the
   375px/accessibility checklist available to automated tests.

## Task 7: Verify the whole application

1. Run `uv run pytest -q`.
2. Run the frontend formatter/check/build commands from `frontend/package.json`.
3. Run `uv run delphi db status` and confirm filesystem mode still works.
4. If `DELPHI_TEST_DATABASE_URL` exists, run the real lead integration suite;
   otherwise report the skips without claiming live PostgreSQL validation.
5. Inspect `git diff --check`, `git diff --stat`, and the final scoped diff.
