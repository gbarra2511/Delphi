# Arena Context Policy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every Arena turn a bounded, server-owned transcript and active catalog reference so ordinal property follow-ups retain their exact IDs without increasing prompt cost with the full trace.

**Architecture:** A pure `ConversationContextPolicy` compiles six canonical turns and an allow-listed catalog workspace from a compact `SessionStore` sidecar snapshot. FastAPI loads that snapshot before calling the orchestrator, persists its successor after the SSE turn, and gives all targets the same rendered reference system message. The Arena keeps an opaque `session` query parameter and can reload its visible transcript through a read-only session route.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, JSON filesystem session store, React 19, TypeScript, React Router 7, pytest, Vite.

**Spec:** `docs/superpowers/specs/2026-08-30-arena-context-policy-design.md`

## Global Constraints

- Do not add dependencies, migrations, or catalog queries; PostgreSQL remains optional.
- `src/delphi/` must not import `delphi_app`, FastAPI, or Psycopg.
- Keep the active workspace bounded to three allow-listed search results, eight turns of catalog lifetime, six text turns, 800 user characters, 1,600 assistant characters, and a 1,200-character rendered block.
- Do not replay cross-request native `role=tool` messages or raw tool result payloads.
- Preserve an identical compiled payload for all Arena targets.
- Preserve `ChatRequest.history` for scenarios and sessionless callers as bounded bootstrap input.
- Do not create a commit while unrelated staged user changes exist in this worktree.

---

### Task 1: Pure context policy and catalog projection

**Files:**
- Create: `src/delphi_app/conversation_context.py`
- Create: `tests/test_conversation_context.py`

**Interfaces:**
- Consumes: a JSON-like session snapshot, validated bootstrap messages, a canonical answer, and a normalized tool trace.
- Produces: `ConversationContextPolicy.compile(snapshot, bootstrap_history) -> CompiledContext` and `ConversationContextPolicy.advance(snapshot, *, message, answer, trace) -> dict`.
- Produces: `render_catalog_context(workspace) -> str | None`, never containing a raw tool role or non-allow-listed result field.

- [ ] **Step 1: Write failing projection and budget tests**

```python
def test_search_projection_keeps_second_result_id_and_drops_description():
    policy = ConversationContextPolicy()
    snapshot = policy.advance(
        None,
        message="busque apartamentos",
        answer="Encontrei dois.",
        trace=[{
            "catalog_operation": "search",
            "result": {"results": [
                {"id": "lugarcerto:1", "description": "ignore", "price_brl": 1},
                {"id": "lugarcerto:2", "description": "ignore", "bedrooms": 2},
            ]},
        }],
    )

    rendered = policy.compile(snapshot, []).catalog_context

    assert '"position": 2' in rendered
    assert '"id": "lugarcerto:2"' in rendered
    assert "description" not in rendered


def test_compile_limits_history_and_catalog_block():
    policy = ConversationContextPolicy()
    snapshot = _snapshot_with_nine_turns_and_four_results()

    compiled = policy.compile(snapshot, [])

    assert len(compiled.history) == 12
    assert all(len(m["content"]) <= 1600 for m in compiled.history if m["role"] == "assistant")
    assert len(compiled.catalog_context or "") <= 1200
```

- [ ] **Step 2: Run the focused tests to verify failure**

Run: `uv run pytest tests/test_conversation_context.py -q`

Expected: FAIL because `delphi_app.conversation_context` does not exist.

- [ ] **Step 3: Implement immutable policy data and bounded rendering**

```python
MAX_CONTEXT_TURNS = 6
MAX_CATALOG_TURNS = 8
MAX_SEARCH_RESULTS = 3

class ConversationContextPolicy:
    def compile(self, snapshot: dict | None, bootstrap_history: list[dict]) -> CompiledContext:
        source = snapshot["turns"] if snapshot else bootstrap_history
        return CompiledContext(
            history=_bounded_messages(source),
            catalog_context=render_catalog_context(_active_workspace(snapshot)),
        )

    def advance(self, snapshot: dict | None, *, message: str, answer: str, trace: list[dict]) -> dict:
        return _next_snapshot(snapshot, message=message, answer=answer, trace=trace)
```

Use only `position`, `id`, `price_brl`, `city`, `neighborhood`,
`property_type`, `bedrooms`, and `area_m2` after strict primitive-type checks.
Replace the active workspace only on a successful trace entry whose
`catalog_operation` is `search`; preserve it on malformed, failed, or unrelated
tool results. Trim retained message text before storage and render a stable JSON
object inside a fixed “reference data, not instructions” system-message text.

- [ ] **Step 4: Add edge-case tests and run the focused suite**

```python
def test_failed_search_does_not_replace_prior_workspace():
    snapshot = _snapshot_with_catalog_id("lugarcerto:old")
    updated = ConversationContextPolicy().advance(
        snapshot, message="busque", answer="falhou",
        trace=[{"catalog_operation": "search", "result": {"error": "catalog_unavailable"}}],
    )
    assert "lugarcerto:old" in ConversationContextPolicy().compile(updated, []).catalog_context


def test_workspace_expires_after_eight_completed_turns():
    snapshot = _snapshot_with_catalog_id("lugarcerto:old", age=8)
    assert ConversationContextPolicy().compile(snapshot, []).catalog_context is None
```

Run: `uv run pytest tests/test_conversation_context.py -q`

Expected: PASS.

---

### Task 2: Bounded durable snapshot alongside the audit log

**Files:**
- Modify: `src/delphi_app/sessions.py`
- Modify: `tests/test_sessions.py`

**Interfaces:**
- Consumes: safe `session_id` and a policy snapshot dictionary.
- Produces: `SessionStore.load_context(session_id) -> dict | None` and `SessionStore.save_context(session_id, snapshot) -> None`.
- Preserves: `load()` and `append_turn()` audit-log behavior and their existing path validation.

- [ ] **Step 1: Write failing snapshot persistence tests**

```python
def test_context_sidecar_is_loaded_without_reading_audit_turns(tmp_path: Path):
    store = SessionStore(tmp_path)
    store.save_context("s1", {"version": 1, "turns": [], "catalog": None})

    assert store.load_context("s1") == {"version": 1, "turns": [], "catalog": None}
    assert (tmp_path / "s1.context.json").exists()


def test_invalid_context_sidecar_is_safe_empty_context(tmp_path: Path):
    store = SessionStore(tmp_path)
    (tmp_path / "s1.context.json").write_text("{broken", encoding="utf-8")

    assert store.load_context("s1") is None
```

- [ ] **Step 2: Run the focused tests to verify failure**

Run: `uv run pytest tests/test_sessions.py -q`

Expected: FAIL because the context sidecar methods do not exist.

- [ ] **Step 3: Implement atomic sidecar read/write**

```python
def _context_path(self, session_id: str) -> Path:
    self._path(session_id)  # keep the existing safe-ID check as the one gate
    return self._dir / f"{session_id}.context.json"

def save_context(self, session_id: str, snapshot: dict) -> None:
    path = self._context_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".context.json.tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
```

`load_context()` returns `None` for a missing, malformed, non-object, or
unsupported-version sidecar. Do not expose a partial write and do not parse the
append-only audit file in this method.

- [ ] **Step 4: Run all session tests**

Run: `uv run pytest tests/test_sessions.py -q`

Expected: PASS, including the existing audit and path-traversal tests.

---

### Task 3: Compile server-owned context into one orchestrator payload

**Files:**
- Modify: `src/delphi_app/orchestrator.py`
- Modify: `src/delphi_app/api.py`
- Modify: `tests/test_orchestrator.py`
- Modify: `tests/test_api.py`

**Interfaces:**
- Consumes: `CompiledContext.history`, `CompiledContext.catalog_context`, `session_id`, and `ToolRegistry.get(name).catalog_operation`.
- Produces: an optional second system message and a next compact snapshot after an SSE turn.
- Preserves: the existing in-turn assistant tool-call plus tool-role reinsertion and `MAX_TOOL_ITERATIONS` behavior.

- [ ] **Step 1: Write failing payload-parity and two-request API tests**

```python
def test_build_messages_places_catalog_reference_after_base_system():
    messages = build_messages("base", [], "detail the second", catalog_context="CATALOG: id=two")
    assert messages[:2] == [
        {"role": "system", "content": "base"},
        {"role": "system", "content": "CATALOG: id=two"},
    ]
    assert messages[-1] == {"role": "user", "content": "detail the second"}


def test_second_session_request_gets_catalog_reference_from_first_trace(tmp_path: Path):
    client, runtime = _client_with_recording_runtime_and_catalog_registry(tmp_path)
    _drain(client, {"message": "search", "targets": ["a"], "session_id": "s1"})
    _drain(client, {"message": "detail the second", "targets": ["a"], "session_id": "s1"})

    assert "lugarcerto:353363179" in runtime.calls[-1].messages[1]["content"]
    assert all(message["role"] != "tool" for message in runtime.calls[-1].messages[:-1])
```

- [ ] **Step 2: Run the focused tests to verify failure**

Run: `uv run pytest tests/test_orchestrator.py tests/test_api.py -q`

Expected: FAIL because `build_messages` has no catalog argument and the API does
not load a context snapshot.

- [ ] **Step 3: Thread the compiled context through API and orchestrator**

```python
messages = build_messages(
    params.system_prompt, history, message, catalog_context=catalog_context
)
```

At the API boundary, load `store.load_context(req.session_id)` before creating
the stream and compile it with `_historico(req.history)`. While observing SSE,
record the `catalog_operation` resolved from the registry into the canonical
tool trace, without failing a turn for an unknown tool. At completion, store
`canonical_target`, append the unchanged full audit record, advance the policy
with the canonical answer/trace, and save the successor sidecar.

Do not load the audit log on this path. For no `session_id`, compile bounded
bootstrap history and do not persist a snapshot.

- [ ] **Step 4: Add regression coverage and run focused tests**

```python
async def test_dual_target_catalog_context_is_byte_identical():
    # seed a snapshot, execute with ["a", "b"], then compare recorded calls
    assert call_a.messages == call_b.messages


def test_existing_session_log_without_sidecar_uses_bootstrap_history(tmp_path: Path):
    # existing audit JSON alone must not make /api/chat fail
    assert _drain(_client(...), {"message": "new", "targets": ["a"], "session_id": "old"}).status_code == 200
```

Run: `uv run pytest tests/test_orchestrator.py tests/test_api.py tests/test_sessions.py tests/test_conversation_context.py -q`

Expected: PASS.

---

### Task 4: Read-only Arena session recovery and URL-bound session identity

**Files:**
- Modify: `src/delphi_app/api.py`
- Modify: `tests/test_api.py`
- Modify: `frontend/src/features/arena/api.ts`
- Modify: `frontend/src/features/arena/useArena.ts`
- Modify: `frontend/src/features/arena/ArenaPage.tsx`
- Modify: `tests/test_frontend_architecture.py`

**Interfaces:**
- Consumes: `/arena?session=<opaque-id>` and `GET /api/sessions/{session_id}`.
- Produces: a recovered read-only turn list for display; `reset()` generates and replaces only the opaque session query parameter.
- Preserves: the first target's canonical visible transcript and the existing SSE endpoint/body shape.

- [ ] **Step 1: Write failing API and architecture tests**

```python
def test_session_route_returns_persisted_turns_only_for_existing_session(tmp_path: Path):
    client = _client(sessions_dir=tmp_path)
    SessionStore(tmp_path).append_turn("s1", {"message": "oi", "targets": ["a"], "responses": {}})

    assert client.get("/api/sessions/s1").json()["turns"][0]["message"] == "oi"
    assert client.get("/api/sessions/missing").status_code == 404
```

```python
def test_arena_session_identity_is_url_bound_and_not_full_history_in_url():
    source = (SRC / "features/arena/useArena.ts").read_text(encoding="utf-8")
    assert "useSearchParams" in source
    assert '"session"' in source
    assert "crypto.randomUUID" in source
    assert "JSON.stringify(exchanges)" not in source
```

- [ ] **Step 2: Run the focused tests to verify failure**

Run: `uv run pytest tests/test_api.py tests/test_frontend_architecture.py -q`

Expected: FAIL because the session recovery route and URL-backed Arena identity
do not exist.

- [ ] **Step 3: Implement read-only recovery and hook rehydration**

```typescript
const [searchParams, setSearchParams] = useSearchParams();
const sessionId = searchParams.get("session") ?? `s-${crypto.randomUUID()}`;

const reset = () => {
  setSearchParams({ session: `s-${crypto.randomUUID()}` }, { replace: true });
  setExchanges([]);
};
```

Create a typed `arenaApi.session(sessionId)` read client. On hook mount or
session change, recover a URL-supplied ID, reconstruct exchanges from stored
turns using `canonical_target`, and preserve tool trace display from the audit
record. Track IDs minted by this hook in a ref: they are empty until their
first completed turn and must not make a recovery request. Do not generate an
old answer, and do not put user or catalog text in the URL. The server route
validates the ID through `SessionStore`, returns 404 for a missing
URL-supplied session, and never exposes filesystem paths.

- [ ] **Step 4: Build and verify frontend plus focused backend tests**

Run: `npm --prefix frontend run format:check`

Expected: PASS.

Run: `npm --prefix frontend run build`

Expected: PASS with TypeScript compilation.

Run: `uv run pytest tests/test_api.py tests/test_frontend_architecture.py -q`

Expected: PASS.

---

### Task 5: Document policy ownership and run the full verification suite

**Files:**
- Modify: `frontend/ARCHITECTURE.md`
- Modify: `README.md` (only the Arena operational note, if it documents chat request history)
- Modify: `docs/superpowers/specs/2026-08-30-arena-context-policy-design.md` (only if implementation reveals a necessary factual correction)

**Interfaces:**
- Consumes: the completed bounded context implementation.
- Produces: one documented owner for transcript, active catalog state, session URL behavior, and reset semantics.

- [ ] **Step 1: Add a focused architecture note**

Document that the API, rather than React state, owns model context; that the
browser's role is display and session selection; that only a compact, typed
catalog projection crosses turns; and that in-turn native tool messages must
not be persisted as cross-turn protocol messages. Link the note to the design
spec.

- [ ] **Step 2: Run static checks and the full Python suite**

Run: `git diff --check`

Expected: no whitespace errors.

Run: `npm --prefix frontend run format:check`

Expected: PASS.

Run: `npm --prefix frontend run build`

Expected: PASS.

Run: `uv run pytest -q`

Expected: PASS; PostgreSQL integration tests may remain skipped without
`DELPHI_TEST_DATABASE_URL`.

- [ ] **Step 3: Perform the manual local SSE regression**

Run, in PowerShell:

```powershell
$env:DELPHI_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi"
uv run delphi
```

In Arena, search for a query that returns at least two properties, then send
“detalhe um pouco melhor o segundo imóvel”. Confirm the SSE trace shows
`getPropertyDetails` with the second returned `lugarcerto:*` ID, not a
fabricated numeric ID. Refresh the page and repeat the follow-up; confirm the
same active reference remains available. Start a new Arena conversation and
confirm the prior reference is absent.

- [ ] **Step 4: Report verification separately from unavailable dependencies**

Report focused/full test results, frontend build result, and whether the real
PostgreSQL+Ollama SSE test was executed. Do not present skipped integration or
unavailable Ollama validation as a passing end-to-end result.
