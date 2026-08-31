# Arena context policy design

## Scope

Replace Arena's unbounded, browser-derived chat history with a bounded,
server-owned conversation context. The policy must preserve an active property
search's ordinal-to-ID mapping across requests so a follow-up such as “detail
the second property” can call `getPropertyDetails` with the exact ID returned
by `searchProperties`.

This is a context-management change, not a change to the catalog query or to
the native tool loop. PostgreSQL remains optional and no dependency is added.

## Goals

- Send the same compact context to every Arena target on a turn.
- Bound prompt growth independently of the length of the audit transcript.
- Preserve active catalog references across an F5 through an opaque session ID.
- Keep native `assistant.tool_calls` / `role=tool` pairs inside their original
  turn only; never replay an orphaned tool result as ordinary cross-turn
  history.
- Keep the complete session trace available for local audit.

## Non-goals

- No vector store, embeddings, LLM-written summaries, or semantic retrieval.
- No direct catalog reads before a model explicitly calls a catalog tool.
- No alteration of tool schemas or of the `ToolExecutionRouter` → executor →
  repository boundary.
- No attempt to make an invalid explicit property ID valid. The catalog
  executor continues to return `null` for an unknown valid ID.

## Architecture

`SessionStore` owns two artifacts per opaque session ID:

1. The existing append-only JSON turn log, containing the full text, timings,
   tool trace, and targets for auditing.
2. A compact context snapshot, written at the same end-of-turn boundary. It
   contains only the six most recent canonical text turns and an optional
   `ActiveCatalogContext`.

The compact snapshot is the only session artifact loaded on the chat hot path;
the audit log is never parsed just to construct a prompt. This avoids a
linear disk/JSON cost as a long conversation grows.

`ConversationContextPolicy`, a pure `delphi_app` module, receives the compact
snapshot and the request's bootstrap history and returns:

- bounded canonical user/assistant history;
- an optional, rendered catalog reference block.

The API owns loading and saving the snapshot. The orchestrator receives only
the compiled history and catalog block, so the reusable `src/delphi/` core and
catalog repository stay unaware of sessions and UI state.

`build_messages()` adds the catalog reference as a second system message after
the configured system prompt and before the transcript. Its wording explicitly
labels the contents as reference data, not instructions. The current user
message remains last. Within a single model invocation, the existing native
tool-call loop is unchanged.

## Canonical response and request compatibility

Arena already requires a single history identical to all targets. Each stored
turn therefore records `canonical_target`, the first requested target for that
turn, and uses that target's completed text and tool trace for future context.
All later targets receive that same compiled context, even if the visible Arena
continues to show one answer per model.

`ChatRequest.history` remains accepted for scenarios and stateless callers. It
is bootstrap input only: when a session snapshot has prior turns, the server
uses the server-owned snapshot instead of accepting an unbounded duplicate
history from the browser. Without `session_id`, the request keeps the current
stateless behavior but applies the same size limits before generation.

The frontend keeps an opaque `session` query parameter on `/arena`. A missing
parameter receives a new cryptographically random, path-safe ID; reset replaces
it with a new ID. This makes the session survive F5 without placing chat text
or catalog data in the URL. Existing links with no parameter keep working.

## Active catalog workspace

`ActiveCatalogContext` is an allow-listed projection of the most recent
successful catalog search made by the canonical target:

```json
{
  "version": 1,
  "search_turn": 12,
  "results": [
    {
      "position": 2,
      "id": "lugarcerto:353363179",
      "price_brl": 6000,
      "city": "Belo Horizonte",
      "neighborhood": "Savassi",
      "property_type": "apartamento",
      "bedrooms": 2,
      "area_m2": 73
    }
  ]
}
```

Only a successful catalog operation declared as `catalog_operation: "search"`
can replace this workspace. The policy identifies that operation from the
registered tool declaration while serializing the trace; it does not hard-code
customer tool names in tracked source.

The projection is capped at three results and excludes title, description, URL,
photos, and arbitrary result keys. Thus scraped text cannot become instructions
in the prompt, and detail payloads do not inflate every later request. Detail
questions call the existing detail tool again; their full result stays only in
the immediate native tool loop and audit log.

The workspace expires after eight completed turns, is replaced by the next
successful search, and is removed by a new Arena session. An unsuccessful tool
call never erases a previously valid workspace.

## Prompt and latency budget

The policy retains at most six completed canonical turns. Each user message is
limited to 800 characters and each assistant answer to 1,600 characters,
keeping the most recent text when truncation is necessary. The rendered catalog
block is capped at 1,200 characters. Limits apply before calling Ollama and are
tested as hard bounds.

The steady-state request performs one bounded snapshot read and no additional
database query. It contributes at most 1,200 catalog characters plus the
bounded transcript, rather than replaying the complete trace. This is the
highest-return implementation for the current local Arena: it fixes the exact
reference-resolution failure without per-turn summarization, vector search, or
new infrastructure.

## Persistence and failure behavior

Context snapshot writes use a temporary sibling file followed by replace, so a
partially written snapshot is never read. A failed or missing snapshot is
treated as empty context; chat still proceeds with valid bootstrap history and
never fabricates an ID. The full audit append remains best-effort as it is
today, but an audit-write error must be recorded in server logs rather than
breaking an already-streaming SSE response.

Snapshot parsing validates its version, shapes, string bounds, and result
allow-list. Invalid persisted data is ignored as empty context. Session IDs
continue through `SessionStore`'s path-safe validation before any file access.

## UI recovery

After F5, Arena reloads the compact transcript from a read-only session route
and reconstructs the visible canonical exchanges and tool badges from the
stored audit record. It does not ask the model to regenerate old answers.
The hook distinguishes a freshly minted ID (empty until its first completed
turn) from an ID supplied by a URL. A supplied but unavailable session produces
a clear recoverable error; it must not silently attach an unrelated session.

## Verification

Tests cover:

- catalog projection extracts only allow-listed fields, ordinal positions, and
  IDs; malformed or failed results cannot replace a valid workspace;
- policy bounds transcript and catalog text, chooses the stored canonical
  target, and creates one identical payload for all targets;
- a second request with the same session ID resolves “second property” from the
  stored search context while the prompt contains no raw tool-role message;
- a new search replaces prior references; expiry and reset remove them;
- snapshot write/load is bounded, atomic, rejects path traversal, and degrades
  safely when invalid;
- Arena preserves `session` through F5 and reset creates a distinct session;
- existing scenario history and sessionless API clients remain compatible;
- focused API/SSE tests plus `uv run pytest` remain green.

## Rollout

The change is local and backwards-compatible at the HTTP boundary. Existing
session logs without a context snapshot compile as empty context on the first
follow-up; the next completed turn creates the snapshot. No migration or data
import is required.
