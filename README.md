# Delphi — LLM Oracle

An **LLM oracle platform**: it tests general models — local or remote — to
**evaluate, compare and improve** them.

LLM-as-a-judge is where it starts, not what it is. The first question it answers
is *"which model is better"*, with a number **that carries an error bar**, having
measured how wrong the judge itself is before believing it. The questions after
that are *where* it is better, *how much* of the work can stay on the cheap local
model, and *what to feed back into training*.

The difference from a testing framework fits in one sentence: **here the judge is
a measuring instrument with a known error.** QA tools hand back "model B won
62%". This one hands back "62% [48–75], corrected for a judge that agrees with
humans on 87% of cases and favours the first position on 5% of them" — and then
hands you the preference pairs, weighted by that measured error.

It was born to measure the effect of *data augmentation* on a Qwen3-4B fine-tune,
but the core knows nothing about that study: domain, rubric, cases and jurors all
live in a declarative profile.

### Running it with an agent

If you use Claude Code or a similar agent, the repository ships the instruction
layer for it: **`.claude/skills/rodar-delphi/SKILL.md`**. Point the agent at the
repo and ask it to bring Delphi up — the skill carries the prerequisites, the
ladder of what each step unlocks, what costs money, and when it must stop and ask
you.

You do not need to know what `uv`, Ollama or GGUF are to get to a running screen.

---

## Start here

Preparing a live presentation? Use the Portuguese
**[PoC runbook](docs/POC-AO-VIVO.md)** before spending GPU time or API calls.

**Prerequisites:** [Ollama](https://ollama.com/download),
[uv](https://docs.astral.sh/uv/) and Python 3.12+. You do **not** need a model
yet — the platform helps you pull one.

```bash
git clone <repo-url> && cd delphi
uv sync

ollama serve      # in one terminal, and leave it open
uv run delphi     # in another
```

Open **http://localhost:8000**. If no model is configured yet, it takes you
straight to the **Models** screen, which is step zero.

The product guide is at `/docs`; Swagger is deliberately isolated at
`/api/docs`. If the root URL shows a table of GET/POST endpoints, you are running
an old or different server process. Stop it, build with
`npm --prefix frontend run build`, and start this checkout with `uv run delphi`.

> The server boots even with an incomplete environment, and that is deliberate.
> It used to refuse to start without valid configuration — but the screen that
> teaches you how to configure it only exists inside the server. The tool
> demanded the problem already be solved before it would help solve it.

### Getting a model running

The **Models** screen accepts three sources, and all three end in the same
place: a `.gguf` file on disk.

| Source | When to use it |
|---|---|
| **Already in Ollama** | you have run `ollama pull` or `ollama create` before |
| **Pull** | you have no model at all — pick a suggestion or type any name from [ollama.com/library](https://ollama.com/library) |
| **`.gguf` file** | you trained your own, or downloaded one from Hugging Face |

The convergence is not a detail: it is the `.gguf` that gives the fingerprint
(SHA-256 + architecture + quantization + template) which makes the result
reproducible. A model pulled from the registry resolves to the real blob inside
`~/.ollama`, so it enters the study with the same provenance as a file placed
by hand.

The screen reads the header **before** accepting, and warns you if the two
seats diverge in architecture or quantization — finding that out here costs one
click, finding it out mid-generation costs the whole battery.

After saving, the running server applies both seats immediately. The Arena and
new conversations use the selection without a restart.

For the short identity-control PoC, choose the same installed model in seats
`a` and `b` and label both as controls. The portable manual template is
[`models.yaml.example`](models.yaml.example); copy it to `models.yaml` and put
the same absolute GGUF path in both entries. `models.yaml` remains local because
its paths are specific to each machine.

---

## What you do with this

Four steps. The first two produce data, the third measures the instrument, and
the fourth puts it together.

```
  ①  GENERATE   each model answers the same battery of cases
                └─ costs GPU and time

  ②  JUDGE      a jury of LLMs compares the answers, pair by pair
                └─ costs API money

  ③  LABEL      you label a sample by hand, blind
                └─ costs your hour — and it is what makes ② trustworthy

  ④  ANALYZE    out comes the number, with an interval, corrected for judge error
                └─ costs nothing, and is recomputable forever
```

### Why step ③ exists

It is the part that confuses people most, and it is the heart of the platform.

Step ② produces a verdict, but what judged was an LLM — and an LLM errs,
prefers the longer answer, and prefers whoever comes first. Without step ③, the
result of the study is one model's opinion about another model, with nobody
having checked whether that opinion is worth anything.

In step ③ you label **the same pairs** by hand, not knowing which model is
which. Comparing your label against the judge's gives its error rate, and step
④ **corrects the result by that rate**. That is the difference between a number
and a measurement.

For the 15-minute PoC, the Study launcher makes this handoff explicit: the
`morada-controle` profile creates only three pairs, and the live script labels
one. If judge credentials are not ready, the launcher can stop after
`generate`; the blind pairs are still available, while paid judging stays
pending.

You do not label everything — a sample is enough. The fraction is declared in
the profile.

### Why they are separate commands

The costs differ, and a single command would force you to pay for all three
just to redo the third. Because analysis only reads disk, you can redo a
statistical cut months later, with no GPU and no API, for free.

---

## Before you spend anything: what happens if I run this now

The **Study** screen answers it **above the button**, before you click: what is
blocked, what is a decision of yours, how big the study is, and how far you can
get today. The gates used to be discovered in series — you clicked, went to the
terminal, took the contamination refusal, fixed it, ran again, took the
preregistration refusal. Each wall cost a trip to the terminal to learn a rule
the platform had known all along.

The terminal answers the same question, through the **same pure function**:

```bash
uv run delphi doctor --profile profiles/my-study
```

It answers, in one shot, everything you would otherwise learn one failed command
at a time — and it prints **the size of the study before you pay for it**:

```
Study: morada  (117 cases)

  x No credential for 3 of 3 jurors: anthropic, gemini, openai   [blocks judge]
      -> Set it in Settings > Keys, or export the environment variable
  ? Contamination will not be checked                     [decide before generate]
      -> --training-ids <file> for a publishable run, or --allow-uncontaminated
  ! 'a' and 'b' are the same model (same digest in Ollama)

  Size of the study
       702 local generations     GPU, which is time
      2106 judge calls           usually costs money
        29 pairs to label        your own work

  Right now:
    generate   ready, once you decide
    judge      blocked
```

Three severities, and the middle one is the point: `x` is **broken** — there is
something to fix. `?` is a **fork** — nothing is broken, and the choice is yours.
`!` means it will run and measure something other than what you meant.

That last one is not hypothetical. Two seats pointing at the same weights form
an **identity control**: with the same seed and sequential generation, expect
identical or near-identical answers, mostly ties, and no systematic preference
for a side or presentation order. It tests whether the instrument invents a
difference; it says nothing about augmentation.

---

## A study, end to end

```bash
# 1. A profile describes the whole study. Start from the reference one.
cp -r profiles/delphi profiles/my-study

# 2. An analysis plan, fixed BEFORE seeing any result.
cp preregistro.example.yaml preregistro.yaml
$EDITOR preregistro.yaml && git add preregistro.yaml && git commit -m "plan"

# 3. Check what is missing, and what it will cost.
uv run delphi doctor --profile profiles/my-study

# 4. Rehearse the interface without GPU or paid API calls.
uv run python scripts/demo_run.py

# 5. Generate for real. Out comes a directory under runs/.
uv run delphi generate --profile profiles/my-study --allow-uncontaminated

# 6. Judge. Needs at least TWO judge keys, of different families.
uv run delphi judge --run runs/<id> --profile profiles/my-study

# 7. Label: open http://localhost:8000/annotate and pick the run.

# 8. Analyze.
uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml

# 9. Export what you learned, as training data.
uv run delphi export --run runs/<id> --as preference > pairs.jsonl
```

**`--run` takes a PATH, not an id** — `runs/2026-08-25T09-14-02--my-study`. The
screen prints `<run-id>` and that misleads.

**A jury of one is refused by construction.** The verdict would come out
`inconsistent` on every pair, because the quorum needs two consistent seats. And
the jurors must be from **different families** — three from the same one is one
juror counted three times, and the agreement would be high by construction
instead of by agreement.

---

## Feeding it back: `delphi export`

Evaluating is half of it. The other half is doing something with what you found.

```bash
uv run delphi export --run runs/<id> --as preference > pairs.jsonl
```

Out comes `{prompt, chosen, rejected, weight}`, one JSON per line — the TRL
format, ready for DPO — plus `--as sft` and `--as kto`.

The `weight` is the part nobody else can give you. A human-labelled pair weighs
`1.0`. A jury pair weighs **the measured Cohen's κ of that judge against the
adjudicated human consensus** — the platform knows how wrong its own synthetic
labels are, so it tells you how much to trust each one. With no gold set the
weight comes out `null`, never a default: `0.5` written to a file becomes
indistinguishable from a measurement.

Every exclusion is counted, with a reason: ties, retests, annotator disagreement,
and verdicts where the jury contradicted itself when the answers swapped places.
Silent exclusion is the failure mode here — whoever exports 200 pairs and gets 40
would train believing they had 200.

> **The volume does not come from Label.** It comes from **Routing**: every
> escalation leaves the local answer, the remote answer and the judgement that
> rejected the local one. That is an on-policy distillation corpus, produced by
> *using* the platform rather than by a separate labelling effort.

The report lives inside the run, and the **Study** screen renders it.

`--quick` marks a run as non-publishable, and the analysis **refuses** to produce
a paper table from it — on purpose. In the current implementation it does not,
by itself, reduce the battery, sample count, swap or jury calls. To rehearse at
lower cost, use the synthetic runs below or a separate small profile with fewer
cases and `n_samples: 1`.

`--allow-uncontaminated` skips the contamination check and marks the run as
exploratory. In a real study, pass `--training-ids treino.txt` with the
identifiers of the conversations that went into training: a case the model has
already seen does not measure generalization, it measures memorization.

### No judge key yet?

You can see the whole platform working from a synthetic run:

```bash
uv run python scripts/demo_run.py
```

It generates four toy runs — one with a strong effect, one inconclusive, one
with no analysis and one in quick mode — covering the four states the screens
know how to draw. The texts are made up, but the report comes out of the real
`analyze`: the intervals and the confusion matrix are production arithmetic.

---

## The screens

Five, and each one answers a question you would actually ask:

| Screen | The question |
|---|---|
| **Models** | *what do I have, and what is it good for* |
| **Arena** | *how do the two behave, side by side* |
| **Routing** | *how much of this can stay on the local model* |
| **Study** | *run the battery, and read the result* |
| **Label** | *my own judgement — and the data that comes out of it* |

Tool configuration is available inside the setup flow. Models may call the
catalog tools when the PostgreSQL catalog is ready; otherwise those tools stay
hidden and the rest of the application remains usable.

Four more screens exist and are reached from inside those five, or by URL:
`/probe` (is this model fit to be a juror?), `/conversations`, `/assets`, and
`/routing/curve` (the escalation curve).

The bar used to have eight items grouped by subsystem. It now has five, grouped
by **what you are trying to do** — which is also the order you do it in.

> A run's report opens with **two things**: the decision in one sentence, and
> where the model wins and loses. The thirty-odd measurements — interval,
> correction, position bias, κ, confusion matrix, swap audit — sit behind *"how
> this was measured"*, collapsed. Auditing is for whoever came to check, not for
> whoever came to decide.

The interface is an **artefact reader**, not a control panel: the pipeline stays
in the CLI because that is where provenance exists. Every run is a URL —
`/runs/<id>` pastes into a chat.

---

## The run: what stays on disk

```
runs/2026-08-24T14-03-11--my-study/
  manifest.json     GGUF hashes, rubric, jurors, git SHA, platform   ┐ publishable
  report.json       the numbers, always recomputable                 ┘
  data/
    cases.jsonl        the battery, copied — not referenced
    samples.jsonl      n generations per (case, model)
    verdicts.jsonl     the verdicts, with the judge's raw answers
    annotations.jsonl  your labels
```

The split is structural, not conventional: **publishing is copying the root**.
`data/` never leaves, because it carries text derived from your dataset — and
the read API respects the same rule, serving only counts out of `data/`.

---

## Storage: conversations and images

A run is a self-sufficient directory, and that does not change. But two things
are **not** runs, and they had nowhere to live: the Arena and Routing
conversations — the exploration that *precedes* a study — and the images that
tools show.

Both now persist, and **you do not have to install anything for that**.

```bash
# Try it. Nothing beyond what was already needed.
uv sync && uv run delphi

# Massive testing, or several processes. Docker, and the screen guides the rest.
docker compose up -d db
uv run delphi          # then configure the database on the Storage screen
```

If you would rather automate it, the environment variable works too, and
`delphi db status` tells you where you stand:

```bash
export DELPHI_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi
uv run delphi db status
```

Port 5433 and not 5432 on purpose: colliding with a PostgreSQL you already have
installed would produce the worst possible error — connecting to the wrong
database and *working*.

Without `DELPHI_DATABASE_URL` the on-disk backend serves and everything works —
that is a supported mode, not a degradation. With a database configured, the same
screens read from PostgreSQL 14 or newer. One `Protocol`, two backends, and the
same test suite runs against both.

**The images stay out of the database in either case.** They are addressed by
content: the bytes live under `assets/sha256/ab/cd/<digest>`, and the database —
when there is one — holds only the row. That is what lets run N prove it showed
the same image as run M, which is the same requirement the GGUF fingerprint
solves for a model. It also means moving to S3 later is swapping one class, not
migrating data.

The rule that matters if something goes wrong: **the backend is chosen by
configuration, never by health.** If you configure a database and it stops
answering, storage becomes unavailable and the screen tells you — it does *not*
quietly fall back to disk. Falling back would leave half your history in each
place with nothing saying which half.

### Property catalog tool

The Morada catalog is an optional PostgreSQL capability. It is never read from
an HTTP request and it has no mock fallback: without a ready database the
catalog-dependent schema is absent from both the Arena and the Ollama request.

After configuring `DELPHI_DATABASE_URL`, import a reviewed CSV by its absolute
path. The command validates and hashes the input before opening the database,
creates a staging snapshot, and promotes it atomically only after the complete
load succeeds.

```powershell
$env:DELPHI_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi"
uv run delphi db migrate
uv run delphi catalog import --csv "C:\absolute\path\to\catalogo_imoveis.csv"
```

On Windows, no extra event-loop configuration is required. Delphi selects the
`SelectorEventLoop` only for the PostgreSQL CLI and API server because Psycopg's
async driver is not compatible with Windows' default Proactor loop.

The import reports its snapshot id, accepted/rejected rows, SHA-256, and source
date range. Reimporting the same file is valid and creates a new active
snapshot; the preceding snapshot becomes retired. A failed promotion leaves the
preceding active snapshot unchanged.

The deployment-owned Morada tool declaration is intentionally local at
`profiles/morada/ferramentas.json` and ignored by Git. This keeps a real client
tool surface out of the versioned source tree. The versioned implementation is
generic: it recognizes catalog-dependent definitions, validates the documented
filter fields (`mode`, `query`, `locations`, `propertyTypes`, `minBedrooms`,
`maxPrice`), and returns at most three normalized results.

---

## Media and tool calls: cataloguing what the model searches

A tool that returns an image is the one place where the battery stops measuring
text generation and starts measuring **retrieval** — and it fails in a way that
looks like success.

### How the model actually searches

In two steps. It asks for a property's catalogue and gets back **text**, one line
per medium:

```
- T: photo, O: 1, C: House front;
- T: photo, O: 2, C: Fitted kitchen;
```

Then it picks the **orders** that answer the customer's question and calls
`present_property(orders=[...])`.

**The category is the search index.** It is the only part of the line that
describes the content, and therefore the only thing the model can decide on. A
category that does not describe — `photo`, `img`, `IMG_2043`, the filename pasted
into the field — **breaks nothing**: the tool answers, the model picks some
order, the round finishes, and the number that comes out measures its luck rather
than its ability to match meaning against an index. It is the expensive defect of
this domain, and the quietest.

That wire format is **byte-for-byte immutable**: the models were fine-tuned
reading exactly that shape, and changing a comma would measure their ability to
read a new format instead of measuring the effect of the training.

### Cataloguing, in three moves

1. **Upload** the image in `/assets`, by drag and drop. It is content-addressed —
   `assets/sha256/ab/cd/<digest>` — which is what lets run N prove it showed the
   same image as run M.
2. **Catalogue** it on the card itself: property, order, type, category.
3. **Curate by property**, at the bottom of `/config/tools`. There you see the
   whole property at once: the thumbnails, the fields, **the literal line the
   model reads**, and the warnings.

Cataloguing one asset in isolation is typing inside an object without seeing it —
you do not know which orders already exist, nor what categories the siblings got.
The per-property view is where that is visible, and the asset screen links
straight to it after a save.

| Warning | What would happen without it |
|---|---|
| **weak category** | the round measures luck. Nothing breaks, nothing errors, and a number comes out |
| **gap in the sequence** | the model reads the orders it is given, and never asks for a missing one |
| **order taken** | saving replaces the line already there, silently |

Moving a medium is a write to the new position followed by a delete of the old
one, in that order — the screen does it for you. Removing it from the catalogue
**does not remove the bytes**: yesterday's conversations still assert that digest,
which is the whole reason the audit trail stores a digest instead of a foreign
key.

---

## The profile

A study describes itself completely **without code**. A new study is a new
directory, not a new `if`.

```
profiles/my-study/
  profile.yaml               models, jurors, parameters, remote target
  contexto.md                the system prompt and the source of the gold answers
  rubrica.yaml               criteria for the pairwise judgment
  rubrica-suficiencia.yaml   criteria for the pointwise judgment (routing)
  bateria.json               the cases
  ferramentas.json           tools and the data behind the mocks
```

The profile hash goes into the manifest: editing one criterion produces a run
that is **distinguishable** from the previous one, rather than two runs that
claim to be the same and are not.

`design` makes the experimental intent explicit. `comparison` expects distinct
weights; `identity_control` requires both seats to resolve to the same weight and
asks whether the instrument invents a preference. The doctor blocks an identity
control with different weights, and `study_design` is recorded in the manifest.

`profiles/delphi/` is the reference profile — **Aurora Fibra**, a fictional
internet provider, with 16 cases (8 objective, 8 conversational).
`profiles/morada/` is also versioned for the fictional Morada PoC, and
`profiles/morada-controle/` is its three-case identity-control rehearsal. Other
profile directories are ignored by default, and no profile containing sensitive
or real client data belongs in the repository.

---

## The judge

### The three families

Every jury seat declares its own provider in the profile:

| Provider | Credential | Switch the model |
|---|---|---|
| Claude | `ANTHROPIC_API_KEY` | `JUDGE_CLAUDE_MODEL` |
| OpenAI | `OPENAI_API_KEY` | `JUDGE_OPENAI_MODEL` |
| Gemini | `GEMINI_API_KEY` | `JUDGE_GEMINI_MODEL` |
| GPT via Microsoft Foundry | `JUDGE_BASE_URL` + `JUDGE_API_KEY` | `JUDGE_MODEL` |
| Claude via Microsoft Foundry | `ANTHROPIC_FOUNDRY_API_KEY` + resource/base URL | `JUDGE_CLAUDE_MODEL` |

This is not vendor convenience. With a single provider, a "jury" is one model
answering N times: perfectly correlated errors, and inter-juror agreement would
come out high by construction rather than by genuine accord. The literature
measures ~2 effectively independent votes in a panel of nine similar judges.

**A missing credential in a seat is an error, not a silent substitution** — a
juror that asked for Gemini and got Claude would judge anyway and lie in the
manifest. And the manifest records the **resolved** model, not the declared
one: a profile that omits the model gets the provider default, and writing
`null` would leave the run saying "I do not know which model judged".

With more than one key in the environment — the common case — precedence
decides and `JUDGE_PROVIDER` has the final word. The available alternative is
**reported**, not silenced. A profile can call that generic transport
`foundry-openai`; it uses `JUDGE_BASE_URL` + `JUDGE_API_KEY` + `JUDGE_MODEL` for
the Foundry GPT deployment. The same variables also support any endpoint that
speaks `chat/completions`, including a local model.

### Bias control

**Every result battery runs in both presentation orders.** It is not
configurable downwards, and the reason fits in a test:

> A judge that always picks whichever came first produces `inconsistent` on
> every pair. **Without the swap, that same judge would hand 100% of the wins
> to whoever happened to occupy the first seat** — a clean and completely false
> result.

The swap yields two different and frequently conflated metrics: the
**inconsistency rate** (what fraction of pairs the two orders disagree on) and
the **directional bias** (whether the first position wins more in aggregate).

The judge becomes an object of measurement, not only an instrument:
verbosity×win correlation, invariance under a language swap, and inter-juror
agreement all go into the report.

---

## Human calibration

A blind-labelled gold set answers three different questions:

| Question | Measure |
|---|---|
| Is the rubric operationalisable? | Krippendorff α between annotators |
| Does the task have a ceiling? | intra-annotator reliability, from the retest |
| How wrong is the judge? | confusion matrix → corrected rate |

The labelling screen is **blind twice over**. As to the model, which is the
obvious one. And as to the **position** — presentation order is randomised per
annotator — which is the forgotten one: humans have position bias too, and
without randomising it, κ inherits that bias and the judge correction points in
the direction of the error.

With two annotators, disagreements go to a **joint adjudication session**,
after both have finished their own queues — never during.

---

## Statistics

The data has three nested levels of variation, and treating them as
independent produces a narrow interval and a false conclusion:

1. **Conversation cluster** — several cases come from the same conversation
2. **Cases within the cluster**
3. **The `n` generations within a case**

One tool handles all three: a **hierarchical bootstrap**, resampling from the
outside in. The judge-error correction happens **inside the loop** — every
iteration resamples the gold set too — so the final interval carries the
uncertainty of the instrument alongside that of the experiment, with no
propagation algebra.

And because reanalysis is free, it demands **preregistration**: the primary
endpoint is fixed before anyone sees the result, and every analysis run is
recorded in the run. Start from
[`preregistro.example.yaml`](preregistro.example.yaml), which explains every
field.

> **Expect wide intervals at first.** A 62/38 difference is not detectable with
> 30 pairs — the hierarchical bootstrap widens because it respects the
> grouping by conversation. An interval that crosses the null with sufficient
> `n` is information, not failure, and the `null_result_acceptable` field of
> the preregistration exists so you can say so without embarrassment.

---

## Local↔remote routing

A module measures whether it is worth sending only the messages that need it to
the remote model — and, more interesting for a study, **whether data
augmentation changes the model's *routability***. A better model escalates
less, and that translates straight into money.

```bash
uv run delphi label  --run <id> --profile <p>   # sufficiency, per message and per model
uv run delphi remote --run <id> --profile <p>   # answers from the remote target
uv run delphi route  --run <id> --profile <p>   # the escalation curve
```

The output is an **escalation curve** — quality against the escalated fraction —
with a confidence band, plus the mandatory baselines: always-local,
always-remote, **random at the same rate**, and the oracle. Random is the one
almost everyone forgets and the most important: if a router does not beat a
coin flip at the same escalation rate, it learned nothing about difficulty — it
only discovered that escalating helps.

> **On the word.** The literature calls this *deferral*, and the code keeps that
> name — `src/delphi/analysis/deferral.py`, the `deferral.json` written inside a
> run, and `GET /api/runs/{id}/deferral`. The interface does not: it is jargon,
> and it does not tell you what the curve answers. On screen the question is
> *how much does this save, and what does it cost in quality*.

`route` calls no backend at all. With answers and labels on disk, every policy
is a selection over a table, and that is what makes it cheap to sweep the whole
budget.

---

## Execution details

### Arena and determinism — read before concluding anything

Measured on an Apple M4 Pro / 24 GB with a Qwen3-4B Q4_K_M:

| Scenario | tok/s per model |
|---|---|
| Solo | 73.0 |
| Concurrent dual | 42.9 / 42.4 |

For dual mode, export this before starting Ollama:

```bash
export OLLAMA_MAX_LOADED_MODELS=2
ollama serve
```

With the **same** model in both columns:

- **Single mode, sequential, same seed** → byte-identical output.
- **Dual mode, same seed** → the columns can diverge.

The divergence does not come from the seed or the configuration: it comes from
contention on the GPU. Two models fighting over the same kernels change the
floating-point reduction order, and the tiny difference amplifies along the
sampling.

For a **live demo**, dual mode is right. To **claim one model is better**, use
the pipeline: it runs in single mode with a fixed seed per sample, and the
variance between generations becomes an error bar instead of a hidden problem.

### CPU warning

If Ollama falls back to CPU, the interface shows a banner and the manifest
records it. On CPU, throughput drops by orders of magnitude, and **the analysis
refuses to report the latency endpoints** of such a run. The report
distinguishes "ran on CPU" from "acceleration not determined" — those are
different reasons to suppress.

### Context

Fixed at **8192** tokens. This project's GGUFs declare
`context_length = 262144`; honouring that would make the runtime try to
allocate about 36 GiB of KV cache **per model** (144 KiB per token).

---

## Development

The interface bundle **is committed** under `frontend/dist/`, on purpose:
someone who only wants to run the platform does not need Node installed. To
work on the frontend:

```bash
npm --prefix frontend install
npm --prefix frontend run dev     # Vite on :5173, proxying /api
npm --prefix frontend run build   # rebuild the bundle before committing
npm --prefix frontend run format  # prettier
```

Without `dist/`, the server has no fallback: it answers by telling you which
command to run. That is deliberate — an earlier version fell back to an old
frontend and served the wrong application without saying so.

The interface design follows one rule: **colour is epistemic state, never
identity.** The models are told apart by shape (filled seal against outlined,
solid rule against hatched), because hue carries valence and would say which
one is good before the experiment does. Green appears in exactly one place —
when the interval excludes the null. It is all written down in
[`frontend/DESIGN.md`](frontend/DESIGN.md) and
[`frontend/ARCHITECTURE.md`](frontend/ARCHITECTURE.md).

### The two packages

```
src/delphi/       the method   — schema, store, protocols, stages, statistics
src/delphi_app/   the machine  — CLI, HTTP server, Ollama adapter, tools
```

`delphi` does not know `delphi_app` exists, and a test reads the AST of the
whole core to guarantee it. That boundary is what makes the core reusable: an
import in the wrong direction would make the framework drag in a web server and
an Ollama client, and the next project that tried to use only the method would
find out too late.

The two are siblings at the top on purpose. Nesting the application as
`delphi.app` would namespace better, but it would weaken the wall: an import
like that inside the core would look local and innocent in a code review.

### Tests

```bash
uv run pytest
```

No test touches GPU, network or clock. Every statistical function has a
*golden test* against a known value, with the arithmetic written out in the
test itself — statistical code without that is a liability: it fails silently
and the failure becomes a published result.

Beyond behavioural tests, the suite checks **claims made by the
documentation**: that the core does not import the application, that the
frontend dependency rules hold, that no screen swallows an error silently, that
no source file is being eaten by `.gitignore`, and that every command and file
cited in this README actually exists.

---

## What this MVP does not claim

The platform is careful about what it asserts, and this section is the same
carefulness applied to the platform itself. Everything below is a real limit, not
a caveat added to look modest.

**Concurrent annotation has no support.** Labels go to
`runs/<id>/data/annotations.jsonl` because the run is the immutable artefact and
publishing is copying the root. Storage in a database does not change that: for
two annotators on two machines you would have to move labelling into the
database, and then `manifest.json` would point at rows that travel separately —
the run would stop being self-sufficient. That is an architectural decision this
MVP does not take, and the escape hatch is exporting the whole state as a
package, which does not exist yet either.

**On-disk listing is O(n).** Without a database, listing conversations reads the
metadata file of every one of them and sorts in memory. For dozens or hundreds this is
irrelevant; at tens of thousands it is not, and the answer is to configure the
database — which is what the variable exists for. The same applies to the asset
catalogue, which reads one sidecar per image.

**A jury of one is a judge.** The live room will convene with a single juror and
say so — `panel_holds: false` — because refusing would block the commonest case.
But a single judge produces no inter-juror agreement, and the number the report
would show for it means nothing.

**Jurors of the same family are one juror counted twice.** The room detects this
and labels it. It does not *prevent* it: you can run a correlated panel
deliberately, and the verdict carries the warning wherever it goes. Nothing
downstream should read that agreement figure as evidence.

**The live room is not the study.** It judges one pair, with the same protocol
the batch uses, so the numbers are comparable in kind. They are not a sample: one
pair says nothing about a model, and the escalation curve and the corrected win
rate come from the CLI pipeline over a whole battery.

**`before` routing is a prediction.** The default Routing mode decides from the
message alone, before generating. It is what routing means and it is what saves
the local generation — and it can be wrong in a way the `after` mode cannot,
because `after` saw the actual answer. **The escalation curve measures `after`.**
Comparing a live `before` session against that chart compares two different
things.

**Calibration exists, but its validity still depends on the study design.**
Human labelling is blind, Rogan–Gladen correction is part of the analysis, and
`src/delphi/selecao_de_juiz.py` enforces disjoint selection and calibration
sets. A real profile still has to supply adequate gold sets: picking the best of
five judges on twenty pairs and reporting agreement on those same pairs biases
κ upward. Without that separation and enough labels, treat agreement figures as
descriptive.

**Cost is not estimated before a batch.** The study launcher says which steps
cost GPU time and which cost money, and it does not predict how much. A number
there would be wrong the week a provider changes its price, and being wrong about
money is the worst place to be wrong.

**The platform records the machine and does not compare machines.** Every run
stores OS, architecture and whether the GPU was used. Nothing reads that back to
warn you that two runs came from different hardware — and tokens/s figures do not
compare across machines.

**Windows is supported and its file permissions are not.** `~/.delphi/credentials.json`
is created at `0600`, which on Windows only toggles the read-only bit. The file is
still outside the repository, so no `git add` can publish it; it is not protected
from other users of the same machine.

---

## What is not here

Neither model weights, nor training data, nor a real study profile. Runs are
also kept out of version control: they contain copies of cases, text generated
about real conversations, and human annotations.

Also absent: authentication and cloud deployment — Delphi is a study instrument,
not production middleware. The Morada catalog is the one real, local tool
execution path; other reference-profile tools remain deterministic mocks.

---

## The name

**Delphi** carries two meanings, and both describe what the platform does.

The first is from software engineering. A **test oracle** is the mechanism that
decides whether a result is right or wrong — the piece that gives the verdict
when there is no obvious answer to compare against. An LLM-as-a-judge is
exactly that: a test oracle for natural-language output, where no string
equality will settle it. The Oracle of Delphi is where the word comes from.

The second is from research methodology. The **Delphi method** is a real
technique for aggregating judgment: a panel of experts issues independent
assessments, which are combined over successive rounds until they converge. It
is literally the jury architecture of this platform — jurors from different
families judge without seeing each other, the verdicts are aggregated, and the
agreement between them is measured rather than assumed.

One name, the two halves of the problem: **who gives the verdict**, and **how
several verdicts become one**.

## License

MIT — see [`LICENSE`](LICENSE).
