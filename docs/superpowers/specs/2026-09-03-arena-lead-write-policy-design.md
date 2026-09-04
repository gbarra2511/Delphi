# Arena lead-write policy

**Date:** 2026-09-03
**Status:** approved

## Objective

Make `update_lead_data` a real PostgreSQL-backed tool while keeping both Arena
models' tool calls visible.  A turn has one explicit write policy and, when a
write is allowed, one selected writer.  Model latency must never decide which
proposal reaches the database.

The application continues to boot and chat without PostgreSQL.  A missing or
unready database disables persistence only; it does not hide the tool in
dry-run mode or disable unrelated capabilities.

## Policy

Every Arena turn carries an optional additive `tool_policy`:

```json
{
  "write_mode": "dry_run | confirm | automatic",
  "writer": "a | b"
}
```

The default is `dry_run`.  The effective writer must be one of the request's
targets whenever the mode is not `dry_run`.

- `dry_run`: validate every proposal and write nothing.
- `confirm`: validate every proposal.  The selected writer's first valid
  proposal becomes pending and can later be committed through a dedicated
  confirmation endpoint.  The model loop receives a dry-run result and does
  not wait for browser input.
- `automatic`: validate every proposal and immediately commit the selected
  writer's first valid proposal.

Calls by the non-writer remain visible and receive a dry-run result.  Calls
after the selected writer's first accepted proposal remain visible and receive
`already_committed` or `already_pending`; they never cause a second write.

## Lead identity and idempotency

The lead identifier is opaque and server-owned.  It never appears in the tool
schema offered to the model.  The browser returns the opaque context on later
turns, and the server verifies it before use.

Each request gets a server-owned turn id.  PostgreSQL enforces one accepted
lead update per `(turn_id, operation)`.  Replaying the same confirmation is
idempotent; a conflicting replay does not overwrite the first accepted patch.
Dry-run creates no lead row.

## Execution boundary

`ToolExecutionRouter` receives a per-model execution context.  It owns generic
side-effect policy; the lead executor owns lead validation and persistence.
The orchestrator continues to give both models the same tool schemas and model
parameters, but passes a different authorization bit for the selected writer.

Tool definitions accept the executable metadata already present in
`tools.json`: `operation`, `requires_database`, and `side_effect`.  Existing
catalog fields remain accepted as compatibility aliases.  Profile tools remain
the primary source; root `tools.json` is the documented fallback.

## Streaming and audit contract

Existing `tool_call` and `tool_result` event types remain intact.  Additive
fields provide `call_id`, `outcome`, `write_mode`, and `writer`.  A policy frame
at stream start reports the server-normalized policy and database availability.
A successful write emits an opaque lead-context frame.

The persisted conversation keeps every call and result, including dry-runs and
non-writer proposals.  Logs never include lead arguments or results containing
personal data.

## Confirmation

Confirmation uses an opaque, single-purpose proposal id returned only for the
selected writer's pending call.  `POST /api/tools/lead-proposals/{id}/confirm`
commits the already validated payload.  It does not accept replacement lead
fields.  Repeated confirmation returns the original outcome.

## Arena interface

The existing top control strip gains one compact, labelled policy control.
Its progressive panel contains:

1. `Simulate` (default), `Confirm`, and `Automatic` choices;
2. a labelled writer selector shown for `Confirm` and `Automatic`;
3. database readiness and a plain-language consequence of the selected mode.

Every model column groups a call and its result by `call_id`.  The tool name and
text status are always visible; arguments are disclosed in an expandable,
keyboard-operable region.  Status is never communicated by colour alone:
`Proposed`, `Validated`, `Simulated`, `Pending confirmation`, `Written`,
`Ignored — another model is the writer`, `Rejected`, or `Failed`.

Only the selected writer's pending card exposes `Confirm write`.  The button
has loading, success, failure, disabled, focus, and screen-reader states.  The
UI uses Delphi's existing achromatic model identity and semantic tokens; green
is not used for operational success.

## Model-call robustness

- Bound and de-duplicate targets before fan-out.
- Use finite connect/write/pool and idle-read timeouts for Ollama.
- Convert unexpected per-model failures to that model's SSE error and await
  cancelled tasks.
- Preserve assistant text emitted before tool calls in the native tool loop.
- Aggregate tokens and timings across all model iterations while reporting
  end-to-end turn time.
- Treat a stream ending without a terminal event as an explicit error.

## Compatibility

All new request fields are optional and all new SSE fields/events are additive.
Old tool files continue to load.  Editing a tool preserves executable metadata,
and disabled tools remain visible to the administration screen.  Registry
writes are atomic and roll back in-memory mutations if persistence fails.

Database connection, migration, or disconnection recomposes tool executors for
subsequent turns.  Catalog readiness means an active snapshot exists, not only
that a pool exists.
