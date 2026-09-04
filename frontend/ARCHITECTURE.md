# Delphi — architecture

This document exists to answer one question before it gets asked: **where do I
put this?** If the answer is not here, the document is incomplete — not your
intuition wrong.

Its companion is [`DESIGN.md`](DESIGN.md), which answers *what should it look
like*.

**Every architectural decision and every solution to a real defect belongs
here.** The reason is specific to this codebase: most of the decisions below
were made *because something broke*, and the failure mode was almost always the
same — nothing errored, no test went red, the screen simply became a little
wrong and nobody noticed. A decision recorded without its failure reads like
taste, and taste gets reverted. So each section says what broke.

---

## 1. The paradigm: artefact reader

Delphi is not a control panel. It is an **artefact reader** with three
interactive corners.

The distinction is operational, not philosophical. The three pipeline stages —
`generate`, `judge`, `analyze` — live in the CLI, and **the CLI remains their
only implementation**.

This paragraph used to end differently, and the correction matters. It said the
stages would stay CLI-only because provenance requires the git SHA, the dirty
flag, the platform and each GGUF's fingerprint, and that "a Run button on a web
page would produce a run whose origin nobody can reconstruct".

**Half of that was wrong, and it stayed wrong for a while because a document does
not compile.** The server *is* the person's machine: `uv run delphi` records the
same SHA, the same platform, the same fingerprints as `uv run delphi generate`.
There was never an origin problem — there was a second-implementation problem.

So there is now a Run button (§14), and it is a **launcher**: it builds the
command from the real profile and spawns the CLI, relaying its output. What the
architecture still refuses is a *reimplementation* of the pipeline inside the
server, which would give one artefact two producers and two error paths.

So what the application does:

| What | Why on the web |
|---|---|
| **Read runs** — manifest, report, provenance | this is where numbers become reading |
| **Label** — the human gold set, blind | there is no other way for a human to label |
| **Chat** — arena and relay, live | demonstration, and the routing decision is only legible in motion |
| **Convene a jury** — live, over one pair | the jury law is abstract until you watch a panel be refused (§12) |
| **Launch a study** — the CLI, from a button | the command was a guess on screen; now it comes from the real profile (§14) |
| **Configure** — keys, models, tools, parameters | form editing is screen work |
| **Read the method** — `/docs`, `/start` | the order between the screens is the one thing you cannot guess |

And what it deliberately does **not** do: reimplement the pipeline, or write
into `data/`. The runs API is read-only, and that is tested in
`tests/test_api_runs.py`. Generation and judging can be *launched* from the
screen — never reproduced by it.

### Design consequence

An artefact reader is **read-mostly, URL-addressable and free of global
state**. Every screen is a function of the URL plus what it fetched. There is
no store and no cross-screen cache, because nothing is mutating underneath.

Two exceptions exist, and both are *preferences*, not data: theme and language.
They live in React context / a class on `<html>`, not in a store — see §7.

---

## 2. Addressing: the URL is the product

The central object of the platform is the **run**, and the thing you do with a
run is talk about it with someone else. `?tab=eval` does not address a run;
`/runs/2026-08-24T14-03-11--pilot` does.

```
/                          the entry screen — outside the shell
/start                     onboarding, step by step — outside the shell
/docs                      the method, in order: seven steps and what each costs
/runs                      list of runs
/runs/:runId               report, judge health, calibration, provenance
/annotate                  pick a run and an annotator
/annotate/:runId           the blind queue
/routing                   live routing, in before or after mode
/routing/curve             runs that have an escalation curve
/routing/:runId            the curve, with its baselines
/arena                     side-by-side conversation
/relay                     legacy redirect to /routing
/probe                     judge capability probe ("Aptidão")
/config                    the settings hub
/config/keys               API keys — Claude, OpenAI, Gemini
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
- **Two paths do not match their screen name, and that is deliberate.**
  `/annotate` is labelled *Label* and `/probe` is labelled *Aptidão*. Paths stay
  stable because they are URLs pasted into conversations; a shared link that
  starts 404-ing is the cheapest way to make someone distrust the whole tool.
  The old Bench behind `/probe` was removed, and the path now opens the judge
  capability probe.
- **Paths stay in English, and so do labels.** This note used to say labels were
  in Portuguese ("the person always reads *Rodadas*"). That went stale when the
  platform moved to English, and survived because a comment does not compile. It
  is now false in the other direction too: labels are translated at runtime — see
  §7.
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
    AppShell.tsx          sidebar, top bar, the navigation drawer, <Outlet />
    AppSidebar.tsx        navigation grouped by the method
    routes.tsx            the route map, and nothing else
    entrada/              the entry screen — its own screen dictionary and canvas
    onboarding/           the guided setup, and its step definitions
    docs/                 the method in order: passos.ts (structure) + textos.ts (prose)
    config/               the settings hub, and Appearance (theme + language)
    home/panorama.ts      platform state, composed from two features

  features/               one directory per notion of the domain
    runs/
      RunsPage.tsx        route /runs
      RunPage.tsx         route /runs/:runId
      api.ts              calls and types belonging to THIS feature
      components/         components that only make sense here
    annotate/  arena/  assets/  conversations/  credentials/  judge/
    relay/  routing/  runs/  settings/  setup/  store/  tools/

  shared/
    ui/                   design system — blind to the domain
    lib/                  useResource, formatters, http, tema, modelos, contrato
    models/               model PROVENANCE — the picker three screens share
    i18n/                 the dictionary, the provider, the language hook

  styles/
    design-preset.js      Tailwind tokens
    base.css              base layer, model identity, the touch-target utility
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
not a matter of taste. **The grep runs** — see §9 for the full catalogue of what
is enforced.

The second rule is the most violated in practice, because violating it solves
the immediate problem: just import the neighbour's type. The cost shows up
later, when deleting one feature breaks another that nobody remembered depended
on it.

The detectors operate on the whole file and ignore comments and template
literals — not line by line. A test that looks for `.catch(() => undefined)` on
one line stops finding anything the day the formatter breaks the expression
across three, and starts approving everything without anyone noticing, because
a passing test draws no attention. There is a meta-test for that.

### `shared/models/` is not a feature, and the test is what proved it

**The defect:** the model picker was written as `features/models` — the four
provenances (installed, local file, Hugging Face, remote API), the hub search,
the automatic download. It looked like a feature: it had a screen, a client and
its own types.

Then the second consumer appeared. The setup screen wanted the hub search inside
its existing pull flow, and `test_a_feature_does_not_import_from_a_sibling_feature`
went red immediately — `features/setup → features/models`. Arena seats and the
two Relay legs want the same picker, which would have been the third and fourth
violation.

Picking a model is not a screen; it is **a gesture that several screens make**.
So it lives in `shared/models/`, and its API client (`/api/setup/ollama-models`,
`/inspect`, `/pull`) lives in `shared/lib/modelos.ts`.

Two things came out of `features/setup/api.ts` in the same move, and it still
re-exports both so the setup screen and the onboarding step kept their imports:

- `shared/lib/modelos.ts` — `ModeloLocal`, `Inspecao`, `PullEvent`, the two read
  routes, `pullModel` and `tamanho`.
- `shared/lib/contrato.ts` — `validado(schema, promise)`, the Zod check. Two
  clients needed it, and copying a validation helper is how one of the copies
  stops throwing.

**The rule this makes concrete:** the sibling-import test is not bureaucracy —
it is the thing that tells you your feature was actually a shared capability,
and it tells you the first time a second screen asks for it.

### One download client, because the errors arrive inside the body

`pullModel` in `shared/lib/modelos.ts` is the only thing in the frontend that
posts to `/api/setup/pull`, and there is a test that fails if a second one
appears.

The reason is specific: it is gigabytes over SSE, and **the error does not come
back as an HTTP status.** The request already answered `200` by the time Ollama
discovers the repository is gated or the disk is full — the failure arrives as an
`error` field inside a frame. A second copy of that read is the one that forgets
to check the field, and the symptom is a progress bar that reaches 100% and
installs nothing.

The bar itself is `shared/ui/ProgressoDeDownload.tsx`, for the same reason at the
presentation level: the setup screen had one, the picker needed one, and "another
similar bar" is how two screens diverge in silence — one treats a missing
`completed` as 0, the other makes the bar disappear, and the second one blinks
on every new layer as though it had stalled.

### The screen never builds `hf.co/{repo}:{quant}`

Each quantization arrives from `GET /api/hub/files` with the `pull` field already
assembled. Interpolating it in the TSX would be one template string, and it would
put the rule in two languages — with the duplicate being exactly the one no test
covers. The day the prefix changes, Python stays green and the screen starts
asking for a repository that does not exist.

There is a test asserting `hf.co/` does not appear in `ProcedenciaHub.tsx`.

### Where the API types live

In `features/<x>/api.ts`, next to the functions that produce them — **not** in
a central `src/types.ts`. The `RunReport` type only exists because the
`/api/runs` route exists; separating them makes a backend change touch two
files that do not reference each other, and the stale type survives because it
compiles.

### Formatting

`npm run format` (Prettier, `printWidth: 80`). `npm run format:check` in CI.
Formatting is not a code-review topic.

The token files under `src/styles/ds/` are in `.prettierignore`: they come
verbatim from the design system kit, and Prettier would rewrap their trailing
comments, producing diff noise in files you want to be able to compare against
their source. `semantic.css` is the exception — it diverged on purpose, carries
a note explaining why, and is edited here.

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

**No cache, on purpose.** These are a handful of endpoints on localhost reading
files from disk. A cache here would solve a problem we do not have and create
one we would: invalidation. When an endpoint becomes expensive, it gets a cache
— one, with a name, and a comment saying why.

### The transport, and the method in the helper's name

`shared/lib/http.ts` has `json(url, init)` plus two body helpers: **`asPost`**
and **`asPut`**. The method is in the name, and that is the whole point.

There used to be one helper called `asJson(body)`, and it hardcoded
`method: "PUT"`. It was written for `PUT /api/config`, it was correct for
`PUT /api/tools/{name}`, and the annotation screen reused it for
`POST /api/annotate/{id}/submit`. The submission went out as PUT, FastAPI
answered 405, and **the entire human-labelling flow silently recorded nothing**:
the person read both answers, chose, marked confidence, clicked, and got
`Method Not Allowed` in red. Nothing in the call site hinted at the cause,
because the helper's name mentioned no method.

There is now a contract test that crosses every frontend call against the
methods FastAPI declares (§9).

### Error messages name the culprit

`json()` used to fall back to `resp.statusText` when the body carried no
`detail`, so a 405 surfaced as the bare string `Method Not Allowed`.

On a route the application calls by itself, **404 and 405 are never the user's
fault** — they are programming errors. The message now says so, with the method
and the URL, because the alternative is the person re-reading what they typed
looking for their own mistake. A 5xx points at the terminal running
`uv run delphi`, where the traceback is.

### Streaming

Chat, relay and the battery are SSE, and they do not go through `useResource`:
they do not have a "result", they have a sequence. They live next to the feature
that consumes them, with one callback per event, and the screen accumulates. See
`features/arena/useArena.ts` and `features/relay/useRelay.ts`.

Tool calls and results are paired by the server's `call_id`, never by tool name
or arrival order. Two models may call the same write tool in one Arena turn:
both calls stay in their model columns, while the turn policy authorizes only
the selected writer. `dry_run`, `confirm`, and `automatic` are request state;
the default is `dry_run`. Confirmation commits the opaque proposal already
shown in the trace, rather than accepting editable arguments a second time.

**The history is read from a ref, not from state.** The relay used to derive it
inside a `setTurnos` updater — and a React updater does not run when you call
it, it runs at render, so the request left with the *previous* value. The model
answered "I cannot remember previous questions", and it was right: nobody had
sent them. Turn 1 worked (the history is genuinely empty there), so the defect
only appeared on turn 2, where it reads as a model limitation instead of a bug.
Pinned by a test.

### Arena context belongs to the server

Arena used to rebuild every request's history from the visible React exchanges.
That made the view the accidental owner of model memory: a tool result was
visible in a trace, but its ordinal-to-ID relation vanished before the next
request. Replaying the whole trace would fix that one absence by making every
later prompt grow without bound.

The owner is now the API. `SessionStore` retains the complete audit log and a
separate bounded snapshot; `ConversationContextPolicy` compiles at most six
canonical text turns plus an allow-listed three-result catalog workspace. The
browser sends an opaque `?session=` identity, not chat or catalog text, and
uses `GET /api/sessions/{id}` only to redraw an existing transcript after F5.
Both Arena targets receive the same compiled context.

The catalog workspace is data, not a replayed native tool protocol. It contains
only ordinal, stable ID, and small structured search fields; descriptions,
URLs, raw traces, and `role=tool` messages stay in the audit or the in-turn
native tool loop. A new successful search replaces it, it expires after eight
turns, and New conversation changes the opaque session ID. The full policy and
limits live in
[`2026-08-30-arena-context-policy-design.md`](../docs/superpowers/specs/2026-08-30-arena-context-policy-design.md).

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

**Vertical rhythm comes from the container**, not from stacked `mt-*`. `RouteCard`
carried five `mt-3` — five places for the next adjustment to miss one, and the
missed one breaks nothing: it just gets the wrong spacing, and nobody sees it
because two of the five are mutually exclusive on screen.

### Two colour rules that are not style

Both are stated in `DESIGN.md` and both have bitten:

- **`bg-action` pairs with `text-action-fg`, never with `text-white`.**
  `--action-primary-bg` is ink in light mode and `grey-100` in dark: the primary
  action inverts with the surface so it stays the highest-contrast thing on
  screen. `text-white` does not invert. In light mode it looked right; in dark it
  was white on near-white, and the user's message bubble in Arena and in the
  labelling screen became invisible — same size, same position, unreadable. Four
  sites had it. Pinned by a test.
- **Chromatic state comes from the `--state-*` tokens, not from raw Tailwind
  scales.** `bg-red-50 dark:bg-red-900/20` written by hand at ten sites means ten
  places that can drift, and the light/dark pair is re-derived every time.
  `border-invalid-border bg-invalid-bg text-invalid-fg` inverts on its own.

---

## 6. The server, and how the bundle is served

The compiled bundle is served by FastAPI itself (`delphi_app/api.py`), mounted
at `/static`, with an SPA fallback to `index.html`.

In development, `npm run dev` starts Vite on `:5173` proxying `/api` to
`:8000` — see `vite.config.ts`.

An unknown **client** path returns `index.html` with 200 (correct: the router
resolves it). An unknown **API** path must return 404 — never `index.html`, or
the client parses HTML as JSON and the error surfaces three layers away from the
cause.

> **There used to be a second frontend.** `web/` was the vanilla v1, and
> `api.py` fell back to it when `frontend/dist/index.html` did not exist. The
> fallback was a trap: with the bundle stale or missing, the server would serve
> the **wrong** application without warning, and the symptom was "my change did
> not show up". We prefer to fail saying `run npm run build`.

### `dist/` is committed

The server reads the built files from disk, so a commit that changes a screen
and not `dist/` ships a stale interface. It is noisy in diffs and it is the
lesser evil.

### Resolving a `run_id` that came from a URL

`delphi_app/run_lookup.py` — `abrir_run(runs_dir, run_id)` — and it exists
because the two guards it holds were duplicated and **one copy took only half**.

`runs_api._store` had both: reject path traversal, and treat "name too long for
the filesystem" as a missing run. `annotation_api._store` copied the second one
and left the first behind, with a comment saying "see the note in
`runs_api._store`" — the half it did not copy was the half that mattered.

The result shipped: `/api/annotate/%2e%2e/progress` returned 200 while
`/api/runs/%2e%2e` returned 400, for the same id. And annotation is the only
family of routes that **writes**: `append_annotation` calls
`mkdir(parents=True)` before writing, so a traversing `submit` would have
created files outside the runs directory.

The second guard is its own lesson: `Path.is_dir()` **raises**
`OSError: [Errno 63] File name too long` instead of returning `False`. A
600-character id produced a 500, which reads as "the server broke" when what
happened is "that id does not exist". The same pattern was still alive in
`setup.inspect_gguf` months later, because nobody searched for the other `is_*`
calls.

---

## 7. Preferences: theme and language

These are the only two pieces of cross-screen state, and both had the same
failure: **more than one copy of the rule**.

### Theme — one owner, plus one legitimate duplicate

`shared/lib/tema.ts` owns the key (`delphi:tema`), the default and the write to
`<html>`. The default is dark, and the rule is written `!== "claro"` rather than
`=== "escuro"`: with nothing stored, dark. Written the other way, anyone who
never chose would land on light — and this is a screen where you read numbers
for hours, over a drawing that is a field of pale dots.

The **inline script in `index.html` is the one legitimate second copy.** It
applies the class before the bundle loads. As a React effect the page flashes
white on every reload, because `<body>` has a colour before React mounts. A test
asserts the two agree, and asserts that the entry screen has not grown its own
copy back — which is how the language selector ended up not applying to the rest
of the application.

`useTema` and the language provider both listen to `storage`, so two open tabs
do not disagree. Two tabs disagreeing about language is worse than about theme:
the second one looks like a half-finished translation.

### Language — the provider sits above the router

The platform was English by explicit decision, and the entry screen had a PT/EN
selector whose scope was declared as *that screen*: "whoever picks Portuguese
here enters an application in English. The choice persists, so it is not lost —
it just does not propagate."

That was honest in the documentation and dishonest on screen. **A button that
says PT and does not change the language of what comes next is a control that
lies**, and nobody reads the comment before clicking. Either the selector goes,
or it works.

`IdiomaProvider` lives in `main.tsx`, **above `RouterProvider`**, because the
entry screen is a different route outside the shell — which is exactly why the
choice did not cross before. A test asserts the nesting order.

### Coverage is enforced by the compiler, not by a test

```ts
const EN = { ... };                    // no `as const`
export type Dicionario = typeof EN;
const PT: Dicionario = { ... };        // a missing key is a compile error
```

Without `as const`, `typeof EN` has `string` at each leaf, so `PT` must have
every key and may hold any value. A key missing from Portuguese is a compile
error — not an `undefined` that renders as nothing, in one language only, which
nobody goes looking for.

The trick is fragile in two specific ways, and both are guarded by a test:
adding `as const` to `EN` (Portuguese would then have to repeat the *English*
literals, and the quick way out is deleting the annotation), or dropping
`: Dicionario` from `PT`.

Two type traps follow from it, and both cost time:

- **A function returning a literal must annotate `: string`.** Otherwise
  `typeof EN` infers `(n: number) => "turn" | "turns"` and Portuguese becomes
  impossible to write — with the error reported on the *Portuguese* key and the
  cause sitting in the English one.
- **Widening needs an annotation, not `satisfies`.** `satisfies` preserves the
  narrow type. `app/docs/textos.ts` types its steps as
  `Record<IdDoPasso, Passo>` explicitly, because inferred each step gets the
  exact shape of what was written into it — one has `ressalva`, another does not
  — and the resulting union has `ressalva` nowhere.

### What is never translated

Command names (`delphi analyze`), file and directory names (`report.json`,
`data/verdicts.jsonl`), environment variable keys, run identifiers, hashes,
established statistical names (`Krippendorff α`, `κ`, `bootstrap`), and model
labels that come from data.

They are **identifiers**. A translated command does not run, and a translated
path breaks the one thing the person is going to copy. The Appearance section
says this on screen, so nobody concludes the translation is half-done.

This is also why `app/docs` splits `passos.ts` (command, cost, artefact, route)
from `textos.ts` (prose, two languages), joined by an `id`: having command and
prose in the same object is the invitation for someone to translate both on the
next pass.

### Two dictionaries, and the seam is deliberate

`shared/i18n/dicionario.ts` is the application dictionary: labels, states,
messages — short things that recur.

`app/entrada/textos.ts` and `app/docs/textos.ts` are **screen dictionaries**,
for long-form prose that no other screen uses. Putting forty sentences of
documentation into the shared dictionary would make a file where a dead key
hides, and would make the application's dictionary carry marketing copy.

### One rendering trap worth knowing

`t` is the conventional name for the dictionary, and it is also this codebase's
habit for a *turn* (`turnos.map((t, i) => …)`). Where they meet, the dictionary
wins and the loop variable is renamed — `t={t}` would otherwise pass the turn
where the texts belong, and TypeScript's complaint does not point at the cause.

### Preferences show the current state, not the destination

Both toggles on the entry screen used to show where a click would take you.
The logic is defensible and the arrangement defeats it: two buttons side by
side, no verb and no icon, read as a **status pair**. `EN · Claro` on a page
that is Portuguese and dark is a statement about the page, and a wrong one
twice. It was also inconsistent with Appearance in Settings, which marks the
current option — and two screens disagreeing about the same preference is worse
than either convention. What the click does lives in the `title`.

---

## 8. Credentials

The rule used to be: **an API key lives only in the shell environment, never in
a file, and never crosses the HTTP API.** It existed for good reasons — a key
that passes through the browser shows up in proxy logs, DevTools history and
screenshots; a key in a file shows up in `git status` the day someone saves it in
the wrong place.

And it made the platform unusable for its main case. With no key, `judge` does
not run, `remote` does not run, the deferral curve does not exist and routing has
no target — four of the seven screens are decorative. The only way in was an
`export` in a shell followed by a server restart. **A security rule that forces
you to restart the process in order to use the tool is a rule that will be
worked around.**

### What changed, precisely

The key **enters** through the API. What did not change, and is the half that
matters more: **it never leaves.** `SituacaoDoProvedor` has no field for a
value — the Pydantic model is the guarantee, not the discipline of whoever
writes the route. Adding a `key` field would require adding it to the model, and
that shows up in review. `test_no_credential_ever_crosses_the_api` still holds,
and is still about *responses*.

### Where the key lives

`os.environ` of the server process. That is the correct insertion point because
**all** backend code reads from `os.environ` — `detect_backend`,
`build_backend`, the jury, the remote routing target. No existing path had to
change, which is why routing started working without touching routing.

And, optionally, `~/.delphi/credentials.json` at mode `0600`. Outside the
repository on purpose: inside it, a badly edited `.gitignore` or a distracted
`git add -A` publishes the key and there is no unpublishing. Outside, that is
impossible by construction rather than by discipline. The file is created
*already* at `0600` via `os.open` — creating it with the system default and
fixing the mode afterwards leaves a window in which the key is world-readable.

### What you saved in the UI wins over a shell export

**This rule was reversed, and the reversal is the interesting part.**

It used to say "the shell wins over the file": on boot, a variable already in the
environment was not overwritten, because whoever exported made the more explicit
of the two choices, and a study silently run with the wrong judge is an error
that does not show up in the result.

The argument mattered. What it missed is the fact at the centre of this platform:
**it is local and single-user.** "The shell" and "the screen" are the *same
person*. The old rule came from a world where the environment belongs to whoever
operates the server and the interface belongs to whoever uses it; here both are
one person, running their own models.

The effect was the worst kind: paste the key on screen, watch it work, restart,
and the platform ignores your choice in favour of an `export` you forgot about in
`.zshrc` — saying nothing.

**What the old rule actually protected was against a SILENT switch, and that
survives.** When the file wins over a value present in the environment, the
status reports `shadowing: true` and the screen says there is an active export
that is *not* in use. Reversing precedence without that would trade one silence
for another.

Two details worth keeping:

- `shadowing` is about **divergence**, not coincidence. Someone who saved a key
  and then exported the same one has no conflict, and an alarm about nothing
  teaches people to ignore alarms.
- The trace is **recomputed on every load**, not accumulated. A shadow that
  existed in a previous load must not keep being reported after the variable is
  gone — same reason.

Deleting from the screen still can have no effect, and the button still says so:
a key that came only from the shell is not ours to remove.

### The catalogue: where the key is BORN, and who may judge

"Configure your key" without a link is an instruction that does not instruct. The
Gemini key is born in AI Studio, not in Google Cloud; the wrong path lands on a
billing page and the person concludes they need a card for something that has a
free tier. `GET /api/credentials/catalog` returns, per provider: `console`,
`base_url`, `openai_compatible`, `family`, `free_tier`, `can_be_juror`, plus a
`checked_at` date — console addresses move, and a screen that does not say when it
was checked gives you no way to tell whether it aged.

**It deliberately carries no price and no rate limit.** Those age in weeks, and a
screen asserting "5 million tokens a day" becomes wrong with nobody editing it —
wrong about money, which is the worst place to be wrong. The interface links to
the console; authority over the terms stays with whoever has it. There is a test
for that refusal.

`can_be_juror` exists so the screen does not offer a seat it will lose. An
aggregator's `family` is `null`, and that is a **refusal, not a blank**: you
cannot know which provider answered, so two "different jurors" may be the same
weights, and the agreement the report measures would come out high by
construction. Leaving the check to the backend would let someone assemble the
whole jury and get refused at the end.

### The `compat` slot: filling in the base URL from the table

The `openai-compat` backend already spoke to any endpoint implementing
`chat/completions` — which is every aggregator on the market. What was missing was
being *configurable*: it required knowing that OpenRouter's base is
`https://openrouter.ai/api/v1`, a datum that lives three clicks into their
console, in a place a beginner does not know to look.

So `PUT /api/credentials/compat` takes **provider and model**, and fills
`JUDGE_BASE_URL` from `delphi/provedores.py`. Asking you to type it would be
asking you to copy something Delphi already has.

`PUT` and not `POST` because it is **one** slot, replaced whole: the three
variables are process-wide, so there is no "OpenRouter and Groq at the same
time". That is a real limitation, and it is stated on screen rather than
discovered.

**Route order is load-bearing.** `/catalog` and `/compat` are declared *before*
`/{provider}`. FastAPI matches by declaration order, so with the wildcard first,
`DELETE /api/credentials/compat` would land in the provider handler and the
disconnect button would answer "unknown provider: 'compat'" — an error accusing
the person of choosing something they never chose. There is a test.

---

## 9. What the tests enforce

`tests/test_frontend_architecture.py` and `tests/test_api_edges.py` are not
coverage. Each test corresponds to a defect that **broke nothing** — no error, no
red test, just a slightly wrong screen. That is the selection criterion: if the
failure announces itself, it does not need a test here.

| What is asserted | The defect behind it |
|---|---|
| the three dependency rules | deleting a feature broke a neighbour |
| no layout class travels as a prop | `RAIL` passed to five components |
| no screen swallows an error | `.catch(() => undefined)` in three places |
| no raw hex, no raw grey, no arbitrary pixel step | 439 raw greys, once |
| the accent never touches a number | colour next to a number means epistemic state |
| no class names a CSS variable | `bg-surface-inverse` emits nothing; the Arena composer rendered transparent |
| `text-white` never sits on `bg-action` | white on near-white in dark mode, four sites |
| no letter where the mark goes | a `D` tile survived in three headers after the mark existed |
| dark is the default in both places | the entry screen and `index.html` can drift |
| the language provider sits above the router | that is why PT did not propagate |
| dictionary coverage is compiler-enforced | two innocent edits kill the guarantee |
| no screen keeps its own preference key | `delphi:tema` lived in three places |
| the landing announces every screen | two of seven features were invisible |
| every frontend call uses a method the backend serves | `asJson` hardcoded PUT; labelling recorded nothing |
| a traversing `run_id` is rejected | one of two guards was copied |
| a 600-char path is not a 500 | `is_dir()` raises instead of returning `False` |
| no credential in any response | the rule that survived the rule change |
| the UI-saved key wins, and says when it shadows | "configured it and it did not take", silently |
| a one-seat jury gets that judge's verdict | the panel quorum made a consistent judge come out inconsistent |
| a one-juror profile is refused at load | it would produce `inconsistente` for every pair |
| Foundry shares Anthropic's family | the same weights behind two doors are not two jurors |
| the credentials file is `0600` | a world-readable window at creation |
| the catalogue names no price or rate limit | being wrong about money, with nobody editing |
| an aggregator is not offered a jury seat | opaque provider = correlated jurors, silently |
| `/compat` is not eaten by `/{provider}` | route order decides matching; the error accuses the user |
| the hub screen does not build `hf.co/…` | the rule would live in two languages, one untested |
| exactly one download client | the second copy forgets the in-body `error` field |
| no `fill-`/`stroke-` with a semantic token | the class emits no CSS; the SVG went black and silent |
| the jury room does not build its own prompt | it would measure something other than the batch |
| the unswap rule lives in one language | a flipped sign is a perfect position bias with plausible numbers |
| the Relay caption depends on the mode | it stated one mode's behaviour as universal, in hardcoded English |
| no shell path in the study launcher | AST, not substring: the substring version failed on its own docstring |
| a malicious profile name never becomes `argv` | an HTTP route that spawns a process |
| every step of the MVP path answers | a route nobody mounts passes every unit test |
| body text meets WCAG AA | `text-tertiary` shipped at 2.54:1 |
| the accent is legible in both themes | a hue swap breaks nothing visibly |

### Meta-tests, and why they are not paranoia

A detector that stops matching turns a contract test into permanent green, and
**green draws no attention**. It happened here: the first version of the
method-contract test matched "path followed by helper" with a regex, and a
three-line comment between the two made it match nothing. Reintroducing the real
defect on purpose left the test green.

So: every detector whose shape can drift has a companion test asserting that it
still catches the thing it was born from, and — where the extractor could go
blind — that it still *finds* the calls at all.

### Environment leakage in tests

The credentials tests write real `os.environ`, and `monkeypatch` does not cover
that: `monkeypatch.delenv(name, raising=False)` on a variable that does not exist
records nothing to undo. The fixture snapshots and restores explicitly.

There is a second-order trap. `monkeypatch` is set up before a fixture that
depends on it, so it is torn down **after** — and it will restore, as "the
original value", whatever the test wrote a line earlier, on top of the fixture's
restore. The first version of these tests leaked `OPENAI_API_KEY` and broke four
tests in `test_eval.py`, ten files away, none of them about credentials.

---

## 10. Accessibility and mobile

The full rules are in the `gustavo-frontend` design system; the operable
summary is short:

- **Touch target ≥ 44px, on coarse pointers only.** `ActionButton` is 32px at
  `sm` — the most-used size — and 40px at `md`. On a mouse that is correct;
  inflating everything to 44px makes the interface look built for another
  screen. The `.touch-target` utility in `base.css` raises the floor under
  `@media (pointer: coarse)` and changes nothing otherwise. The question is
  `pointer: coarse` and not `max-width`: a large tablet has a finger and a small
  laptop has a mouse, and screen width does not tell them apart.
- Grids start at `grid-cols-1` and step up by breakpoint.
- `min-w-0` on every content column — without it a 64-character hash pushes the
  layout off screen.
- Tables always inside a horizontally scrolling wrapper.
- A table of comparable numbers needs a header saying **which column is which**.
  The Bench judge table shipped with two columns of scores and no header: the
  score was on screen and the model's identity was not.
- No information by colour alone. See the epistemic-state section of
  `DESIGN.md`: colour **accompanies** a label, it never replaces one.

### Floating controls anchor to the page rail

The Arena write-policy panel is positioned by its control bar, not by the
trigger button. Anchoring a `22rem` panel with `right: 0` to a trigger near the
left edge made the panel cross the work surface and disappear underneath the
sidebar at intermediate widths. The bar is the containing block; the panel
starts on the same responsive rail as the page and, below `sm`, uses both page
gutters so it cannot leave the viewport.

### The navigation drawer is a dialog

It opens as a `<div>` over the screen, and four things were missing: `Escape`
did not close it, the page behind kept scrolling, `Tab` left the menu and walked
through the invisible content behind the overlay, and on close the focus fell
nowhere instead of returning to the button that opened it.

None of the four shows up in a screenshot. All four show up for someone
navigating by keyboard, and that person gets stuck: the focus is in a menu they
can no longer see, with no way out. The `Tab` cycle is hand-written because
`inert` is not yet reliable in the Safari this project supports, and a focus-trap
dependency for one drawer would weigh more than the problem.

Those four fixes are now a component: **`shared/ui/Dialogo.tsx`**. It arrived
when the model picker needed a modal, and writing the second copy by hand would
have guaranteed one of the two ended up behind the other. The drawer in
`AppShell` predates it and still carries its own hand-written cycle; that is
technical debt with a known shape, not a second opinion about how modals work.

`Dialogo` renders `null` when closed, so the content's state is discarded with
it. That is deliberate for the picker: reopening with the previous search still
on screen would show results for a question the person has already forgotten.

---

## 11. The entry screen

It is the only screen with a canvas, and two decisions there are worth keeping.

**The field's mathematics lives outside the hook.** `campoDeBootstrap.ts`
exports `criarCampo(L, dobra)` returning a pure `intensidade(x, y)`, and
`useBootstrapDome` only rasterises: DPR, resize, colour. The reason is not
purity — it is that **a pure function can be looked at without a browser**. Two
consecutive revisions of this screen were spent on composition errors that only
appeared in a screenshot; rendering the field to a PNG from a script catches them
before shipping.

**Geometry is measured on the fold; the canvas covers the page.** One
measurement is not enough: sized to the page, the platform mock covered the
bottom half of the drawing — where the bootstrap distribution is; sized to the
fold, the texture ended in a hard horizontal cut with the card sitting on flat
black. So the hook returns two refs.

The decay below the fold is exponential with a scale in **pixels**, not in a
fraction of the remaining page. Decaying over what was left of the page, the body
of the distribution was still at 75% halfway down and an 800px near-white
rectangle took the screen.

A scroll container reports `clientHeight` of what is visible, not of what
scrolls — so the canvas hangs off an inner `relative` div whose height is the
content's. A canvas pinned `inset-0` to the scroller would cover one screen and
stop.

---

## 12. The jury room, and the two things that make it honest

The room draws the jurors in an arc around the pair being judged — the mark at
screen size. It is the flagship screen, and everything below exists so that it
cannot lie.

### It is a window into the protocol, not a second judge

`POST /api/jury` does not build a prompt, does not decide the swap and does not
aggregate votes. `JuryProtocol.render()` returns the requests with the orders
already inverted, and `aggregate()` returns the `Verdict` with
`position_consistent` and `juror_agreement` — **the same code the batch runs**.

This is not code economy. It is what makes the number on screen relate to the
number in the report. A prompt of its own here would measure something else, and
the room would be a pretty demonstration of nothing.

### The unswap rule lives in ONE language

The `ba` order presents the answers swapped, so a judge saying "A" means model B
won. The translation is `unswap`, in `protocols/pairwise.py`, and the stream
sends `winner_model` already translated.

It was briefly written in TypeScript too — one line. With the sign flipped in one
of the two copies, **every consistent juror would look inconsistent and vice
versa**: no error, no red test, a perfect position bias with plausible numbers.
`winner` still travels raw so the screen can show what the judge actually said.

### Never refuse, always label

A panel that does not hold judges anyway. Refusing would block the commonest case
— a single key — and a single judge is a legitimate instrument; it just is not a
panel. What cannot happen is a verdict that *looks* like a panel, so
`panel_holds` and `panel_reason` travel with it.

Same division the rest of the platform uses: `compare_slots` warns,
`delphi generate` refuses.

### Family is declared by whoever knows it

Never inferred by us. The providers table for remote seats; Ollama's
`details.family` for local ones; `null` when nobody knows — and `null` means
**"cannot affirm"**, not "let it pass". Two unknown seats might be the same family
or not, and a panel needs the positive claim of decorrelation.

This extends the decision in `backends.py` rather than overturning it: a
name-to-family map ages in weeks, and every source here is a declaration.

### Two local jurors do not fight over VRAM

On a laptop two models are not resident at once. Without serialising, six calls
become six model swaps and each swap costs more than the inference. The symptom
is not an error — it is a room that takes minutes where it would take seconds,
and the conclusion is that local juries are useless.

One lock, shared by the local seats. Remote seats do not take it. The test
demands **grouping** by juror, not just absence of overlap: interleaving also
avoids overlap and still costs four reloads instead of two.

---

## 13. Drawing: the geometry is a pure module, and the browser is not optional

`shared/ui/conclave.ts` computes seat positions, label anchors and the segment
clipped at the centre node's rectangle. `scripts/verificar-conclave.ts` executes
it, asserts, and writes an SVG; `tests/test_conclave.py` runs that script inside
`pytest`, because a verification nobody runs is worth nothing.

Node strips types natively, so the **same `.ts` file the screen imports** is the
one the script executes. Two copies of the geometry would diverge, and the one
that diverged would be the one nobody looks at.

### What the assertions caught, and what only the eye caught

The first version passed **every** numeric assertion and was wrong on screen in
three ways, all found by rendering the SVG and looking at it:

1. A third of dead space at the bottom — the composition floated at the top.
2. Connector lines the size of ticks; the top seat's was 20px.
3. The cause of both: the inset was a **circular radius** on a **rectangular**
   node. The same radius that touches the top edge stops far from the side.

Then, with the component running in a browser, three more:

4. **No colour at all.** `fill-primary`, `stroke-strong`, `fill-card` emit *no
   CSS*: the preset extends `textColor`, `backgroundColor` and `borderColor`, not
   `fill`/`stroke`. The SVG fell back to its own defaults — black fill, no
   stroke — so in dark mode the centre node was a solid black rectangle with no
   text and no border, and no connector line appeared. **This is the same failure
   mode as `bg-surface-inverse`**, documented in §5, repeated in a new file.
   Colour now comes from `text-*` with `fill="currentColor"`, as `DelphiMark`
   always did, and a test refuses `fill-`/`stroke-` with a semantic token.
5. Dead space above the arc in **even** panels: with no seat at the apex, a fixed
   vertical radius leaves the highest ones below the margin. The assertion only
   ran with five jurors — the case that already worked.
6. The verdict pushed below the fold, because `w-full` let the SVG grow to
   768×502 and the conclusion fell under a scroll nobody knows is there.

**The lesson is the ordering.** Every assertion in that script was written *after*
the eye found the defect. They cannot find this class of problem; they keep it
from coming back. A screen without a browser pass is not verified.

And one of those assertions was itself wrong: "the arc surrounds the node",
requiring the outer seats to sit beyond the node's width. In a shallow arc — the
mark's — they sit *above* it. Replaced with the true constraint: no seat overlaps
the node, checked for 1, 2, 3, 5 and 7 jurors.

The script also verifies **the same box the component draws**. It had 480×320
while the component had 520×340, and nothing flagged the divergence — verifying a
composition you do not ship is not verifying.

---

## 14. Running the study from the interface

### The premise that fell, and the one that held

The boundary was "`generate/judge/analyze` live in the CLI, because the GGUF
fingerprint only exists where the command runs". Half of it fell: **the server is
the person's machine**, so the fingerprint happens in the same place either way.

What did not change: the CLI is the *only* implementation of the pipeline.
`study_api` is a launcher — it builds the command and relays the output.
Reimplementing `generate` in the server would give the same artefact two
producers, with two error paths, and the one that diverged would be the one
nobody runs.

### The command has one owner, and it used to be a guess

`panorama.ts` hardcoded `delphi generate --profile profiles/delphi --quick`.
Anyone with `profiles/my-study` was told to run a profile that does not exist on
their disk, and found out in the terminal after pasting. `GET /api/study/plan`
derives from the real profile, and each step carries what it costs — GPU minutes,
money, or nothing. A generic "ok?" would ask permission for three different
things at once, and the second would show up on the invoice.

### The profile arrives by NAME, matched exactly

This is the platform's most dangerous surface: an HTTP route that spawns a
process. Running on localhost helps and is not enough — any page open in the
browser can POST to localhost.

There is no `root / name` anywhere in the module. The name is matched against the
directories that exist, so traversal is impossible **by construction** rather
than by validation: validation forgets a case, exact matching has no case to
forget. `argv` is always a list; `shell=True` would turn any argument into code.

The shell detector reads the **AST**, not the text. The substring version went red
on the very docstring explaining why `shell=True` is absent — a detector that
matches the explanation creates an incentive not to explain — and it would have
approved `shell = True` with spaces. A meta-test with five poisons proves it
bites.

---

## 15. The router decides BEFORE, and the screen says which mode is on

The Relay has two moments, and they do not measure the same thing:

- **`before`** — the judge reads the message and predicts, then only the chosen
  model generates. It is the only mode where escalating also saves the local
  generation, and it is what the word *routing* describes.
- **`after`** — the local answers and the judge scores *that answer*. A
  measurement rather than a prediction, and the rule `SlmConfidencePolicy`
  applies over the frozen run — so it is the mode that matches the study's
  deferral curve.

**`before` is the default, and the trade-off is stated rather than hidden.** The
old default was `after`, on the argument that it is the mode that measures. The
argument still holds, and the default was still wrong: whoever opens a screen
called Routing expects a router deciding where to send. Seeing the answer arrive
first and the decision second contradicts the name of the screen, and no caption
undoes that. The cost — the live screen no longer corresponds to the chart by
default — is one click away and stated in each mode's hint.

### One line with two defects

The caption under the composer read "The local model answers every turn". True in
`after`, **false** in `before`. And it was hardcoded in English *inside the
component*, bypassing the dictionary, so it never translated — English in the
middle of a Portuguese screen. Both invisible: the sentence is right half the
time, and the language is only wrong for whoever switches.

### Two absences are not one absence

`_remoto` distinguishes "the profile declares no `remote`" from "it declares one
and the credential is missing" — and its own docstring says collapsing them
"sends the person looking in the wrong place". The code collapsed them anyway:
the reason was computed in `api.py` and thrown away, because `rodar_turno` had no
parameter to receive it.

Found by running: on this machine the judge works through
`ANTHROPIC_FOUNDRY_API_KEY` while the profile's remote asks for `anthropic`,
which needs `ANTHROPIC_API_KEY`. Two credential paths for the same vendor, and
the screen said only "no remote target is available" — which reads as "the
profile has no remote". The two need opposite fixes.

---

## 16. The MVP path is a test

`tests/test_caminho_do_mvp.py` builds the real application — the same
`create_app` that `uv run delphi` uses — and walks every step of the path:
configure Ollama, pick a model, set a credential, see where the key is born,
chat, see the router, compose the study command, read the runs, label by hand,
see the judge.

It exists for a failure the unit tests cannot see: **a route nobody mounts**.
Each piece passes its own file — the jury router has fifteen tests — and the app
boots without it because someone dropped an `include_router`, renamed a prefix,
or changed `create_app`'s signature. The symptom only appears with the server up
and somebody clicking, which is always in the middle of a demonstration.

Adding a route to that list also inherits the credential sweep, instead of
depending on someone remembering to write the test.
