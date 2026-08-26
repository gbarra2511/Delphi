# Frontend architecture

This document exists to answer one question before it gets asked: **where do I
put this?** If the answer is not here, the document is incomplete — not your
intuition wrong.

Its companion is [`DESIGN.md`](DESIGN.md), which answers *what should it look
like*.

---

## 1. The paradigm: artefact reader

Delphi is not a control panel. It is an **artefact reader** with two
interactive corners.

The distinction is operational, not philosophical. The three pipeline stages —
`generate`, `judge`, `analyze` — live in the CLI and will stay there. The
reason is provenance: a run has to record the git SHA, whether the tree was
dirty, the platform, and the fingerprint of each GGUF. A "Run" button on a web
page would produce a run whose origin nobody can reconstruct six months later,
which is exactly when someone asks.

So what the application does:

| What | Why on the web |
|---|---|
| **Read runs** — manifest, report, provenance | this is where numbers become reading |
| **Label** — the human gold set, blind | there is no other way for a human to label |
| **Chat** — the arena, two models side by side | live demonstration and exploration |
| **Configure** — models, tools, parameters | form editing is screen work |

And what it deliberately does **not** do: trigger generation, trigger judging,
write into `data/`. The runs API is read-only, and that is tested in
`tests/test_api_runs.py`.

### Design consequence

An artefact reader is **read-mostly, URL-addressable and free of global
state**. Every screen is a function of the URL plus what it fetched. There is
no store, no global cache, no cross-tab synchronisation — because nothing is
mutating underneath.

When that stops being true (one screen writing and another reading the same
resource), the answer is key-based invalidation in `useResource`, not
introducing Redux.

---

## 2. Addressing: the URL is the product

The central object of the platform is the **run**, and the thing you do with a
run is talk about it with someone else. `?tab=eval` does not address a run;
`/runs/2026-08-24T14-03-11--pilot` does.

```
/                          the entry screen
/start                     onboarding, step by step
/runs                      list of runs
/runs/:runId               report, judge health, calibration, provenance
/annotate                  pick a run and an annotator
/annotate/:runId           the blind queue
/routing                   runs that have a deferral curve
/routing/:runId            the curve, with its baselines
/arena                     side-by-side conversation
/probe                     the in-memory battery
/config                    the settings hub
/config/models             which two models enter the comparison
/config/judge              judge providers
/config/tools              tool catalogue and mocks
/config/params             generation parameters
```

Rules:

- **Every piece of state that survives an F5 lives in the URL.** Selected run,
  section tab within a run, annotator name. Ephemeral state (text being typed,
  an open accordion) lives in `useState`.
- **No route has a mandatory origin state.** Pasting `/runs/x` into a fresh tab
  works; there is no "you have to go through the list first".
- The router is `react-router-dom` v7 in `BrowserRouter` mode. The FastAPI
  server does the SPA fallback to `index.html`.

---

## 3. Directory structure

Organised **by domain**, not by file type. A `components/` directory with 40
files is an index, not an architecture: it does not say what belongs to what,
and the first thing you lose is knowing what can be deleted when a feature
dies.

```
src/
  app/                    composition — only here does anything know the whole app
    AppShell.tsx          sidebar, top bar, <Outlet />
    AppSidebar.tsx        navigation grouped by the method
    routes.tsx            the route map, and nothing else
    entrada/              the entry screen
    onboarding/           the step-by-step, and its step definitions
    config/               the settings hub
    home/panorama.ts      platform state, composed from two features

  features/               one directory per notion of the domain
    runs/
      RunsPage.tsx        route /runs
      RunPage.tsx         route /runs/:runId
      api.ts              calls and types belonging to THIS feature
      components/         components that only make sense here
        IntervalBar.tsx
        OrderTable.tsx
        StageRail.tsx
    annotate/
    arena/
    eval/
    routing/
    setup/
    settings/
    tools/

  shared/
    ui/                   design system — blind to the domain
    lib/                  useResource, formatters, http

  styles/
    design-preset.js      Tailwind tokens
    base.css              base layer and the model-identity mechanism
    ds/                   the design system tokens, three layers
```

### The three dependency rules

1. **`shared/` does not import from `features/`.** Ever. A design-system
   component that knows about `RunListing` has stopped being design system.
2. **`features/a` does not import from `features/b`.** If two features need the
   same thing, it moves up to `shared/`. If they need to talk to each other,
   `app/` is what composes them.
3. **`app/` imports from everyone, and nobody imports from `app/`.**

This is verifiable with a grep, and a failing grep is an architecture error,
not a matter of taste. **The grep runs**:
`tests/test_frontend_architecture.py` checks the three rules, plus several
other claims made by this document — that no layout class travels as a prop,
that no screen swallows an error silently, that no screen hardcodes a hex or a
pixel step, that the accent never touches a number, and that no class names a CSS
variable where a utility belongs. An architecture rule nobody executes is a
comment.

The second rule is the most violated in practice, because violating it solves
the immediate problem: just import the neighbour's type. The cost shows up
later, when deleting one feature breaks another that nobody remembered depended
on it.

The detectors operate on the whole file and ignore comments and template
literals — not line by line. A test that looks for `.catch(() => undefined)` on
one line stops finding anything the day the formatter breaks the expression
across three, and starts approving everything without anyone noticing, because
a passing test draws no attention. There is a meta-test for that.

### Formatting

`npm run format` (Prettier, `printWidth: 80`). `npm run format:check` in CI.
Formatting is not a code-review topic.

The token files under `src/styles/ds/` are in `.prettierignore`: they come
verbatim from the design system kit, and Prettier would rewrap their trailing
comments, producing diff noise in files you want to be able to compare against
their source. `semantic.css` is the exception — it diverged on purpose, carries
a note explaining why, and is edited here.

### Where the API types live

In `features/<x>/api.ts`, next to the functions that produce them — **not** in
a central `src/types.ts`. The `RunReport` type only exists because the
`/api/runs` route exists; separating them makes a backend change touch two
files that do not reference each other, and the stale type survives because it
compiles.

---

## 4. The data layer

There is no library. There is one hook, `shared/lib/useResource.ts`, and it
returns a **discriminated union**:

```ts
type Resource<T> =
  | { status: "loading" }
  | { status: "error"; error: Error; retry: () => void }
  | { status: "ready"; data: T; refresh: () => void };
```

The type is the reason the hook exists. With `{data, loading, error}` — three
independent fields — nothing stops a screen from rendering `data` while `error`
is populated, and `data?.` ends up scattered everywhere. With the union,
**TypeScript refuses** to read `data` outside the `ready` branch, and the three
states the design system requires (loading, error, empty) stop depending on
discipline.

The earlier pattern — `api.tools().then(setTools).catch(() => undefined)` —
appeared in three places and swallowed the error silently: the screen went
blank without saying why. That is now impossible to write.

**No cache, on purpose.** These are six endpoints on localhost reading files
from disk. A cache here would solve a problem we do not have and create one we
would: invalidation. When an endpoint becomes expensive, it gets a cache — one,
with a name, and a comment saying why.

### Streaming

Chat and the battery are SSE, and they do not go through `useResource`: they do
not have a "result", they have a sequence. They live next to the feature that
consumes them, with one callback per event, and the screen accumulates. See
`features/arena/useArena.ts`.

---

## 5. Screen composition

Fixed order, and it comes from the design system:

```tsx
<PageContainer>          {/* side padding, max-w, mx-auto, space-y-6 */}
  <PageHeader eyebrow title description meta actions backTo />
  {/* KPI, if any */}
  {/* content */}
</PageContainer>
```

`PageContainer` exists to kill a specific anti-pattern this code had: the
constant `RAIL = "px-4 sm:px-6 lg:px-8"` passed as a `rail` prop to five
components. That is a layout primitive travelling as data — the exact symptom
of a missing layout component. If the side rail ever changes, it changes in one
file.

`DataCard` is for what is an **object** — a run in the list, a model seat, a
provider. Things you can count, click, remove. `Secao` is for what is
**grouping** — "judge health", "human calibration". Grouping is done with a
title and a hairline; a card border around that is the same information given
twice.

**Every asynchronous piece of content writes all three states**: `Skeleton` in
the shape of the real box, `EmptyState` with an action, `ErrorState` with the
`retry` the `Resource` already carries.

---

## 6. The server

The compiled bundle is served by FastAPI itself (`delphi_app/api.py`), mounted
at `/static`, with an SPA fallback to `index.html`.

In development, `npm run dev` starts Vite on `:5173` proxying `/api` to
`:8000` — see `vite.config.ts`.

> **There used to be a second frontend.** `web/` was the vanilla v1, and
> `api.py` fell back to it when `frontend/dist/index.html` did not exist. The
> fallback was a trap: with the bundle stale or missing, the server would serve
> the **wrong** application without warning, and the symptom was "my change did
> not show up". We prefer to fail saying `run npm run build`.

---

## 7. Accessibility and mobile

The full rules are in the `gustavo-frontend` design system; the operable
summary is short:

- Minimum touch target of 44px height on anything clickable.
- Grids start at `grid-cols-1` and step up by breakpoint.
- `min-w-0` on every content column — without it a 64-character hash pushes the
  layout off screen.
- Tables always inside a horizontally scrolling wrapper.
- No information by colour alone. See the epistemic-state section of
  `DESIGN.md`: colour **accompanies** a label, it never replaces one.
