# AGENTS.md

Delphi compares language models and reports a score **with an error bar**,
measuring the judge's own error first. Python 3.12+, `uv`, FastAPI, Ollama.

## Commands

```bash
uv sync
uv run delphi                  # serves http://localhost:8000
uv run pytest                  # must be green before every commit
uv run delphi db status        # database state, read-only
```

## Hard constraints

- **The app boots without a database. That is not a bug to fix.** No
  `DELPHI_DATABASE_URL` means the on-disk backend is active and everything
  works. Never make storage a startup requirement.
- **`psycopg` 3, async only. Never `psycopg2`.** Pools are built with
  `open=False` and opened in the FastAPI `lifespan`; opening in the constructor
  is deprecated for async pools.
- **Tables come from numbered migrations** in `src/delphi_app/store/migrations/`,
  never from hand-written DDL. A correction is a **new** migration — editing an
  applied one is refused by checksum.
- **Integration tests skip without `DELPHI_TEST_DATABASE_URL`.** That skip is
  expected. Do not "fix" it by deleting the skip.
- **`src/delphi/` is the reusable core.** It must not import `delphi_app`,
  `psycopg`, or FastAPI. Enforced by `tests/test_delphi_boundary.py`.
- **No new dependencies** without asking. Interface and error text in English;
  internal comments and names in Portuguese.

## Where decisions live

`docs/superpowers/specs/` — requirements are numbered (`DB-*`, `CONV-*`,
`AST-*`). Cite the identifier; do not restate it here.
`frontend/ARCHITECTURE.md` — frontend structure, enforced by a test.
