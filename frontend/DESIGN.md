# Visual language

The companion to this document is [`ARCHITECTURE.md`](ARCHITECTURE.md), which
answers *where do I put this*. Here the question is **what should it look
like**, and the answer is never "whatever looked nice": it is a rule you can
cite in a review.

The base is the `gustavo-frontend` design system — typography, spacing and
elevation scales, the screen archetypes and the mobile traps. This file records
what is **specific to Delphi**, and where it diverges from the system on
purpose.

---

## 1. The premise

This interface exists to read measurements **you have to be able to distrust**.
That is not a figure of speech: half of what the platform reports is about the
instrument itself — the judge errs, and how much it errs is a number on screen
next to the result.

A screen that presents "62% win rate" with the same visual confidence it gives
to "the judge agrees with humans on 71% of cases" is lying through layout. The
visual hierarchy has to carry the epistemic hierarchy.

The two laws below come out of that. They are not style; they are the method
translated into pixels.

---

## 2. First law — colour is epistemic state, never identity

> **Achromatic says what was measured. Chromatic says how much you can trust
> the measurement.**

Delphi is black and white by decision, and the decision has a reason. If model
A were blue and B orange, the interface would have said which one is good
before the experiment did — hue carries valence, and valence applied to
*identity* is exactly the bias the platform exists to measure. A reader who has
already seen the green does not read the confidence interval any more.

So colour is rationed, and what it means is fixed:

| Colour | Means | Where it appears |
|---|---|---|
| **achromatic** (black, white, grey) | **data** — models, runs, counts, text, hashes | everywhere, by default |
| **amber** | the **instrument is degraded** — but the run still counts | high inconsistency, significant position bias, verbosity correlation, α below threshold, dirty git tree |
| **red** | the run **supports no claim** | quick mode, ran on CPU, incomplete manifest, judge unavailable |
| **green** | the endpoint is **decisive** — the CI excludes the null | and nowhere else |
| **grey** | **inconclusive** — the honest default | a CI that crosses the null, a metric that is not estimable |

Three consequences worth writing down:

**Green is rare and expensive.** It appears when the confidence interval does
not contain 0.5, and in no other situation. There is no "everything went fine"
green, no operation-success green. Spending green on "saved successfully"
spends the meaning it needs to have on the one screen that matters.

**Never colour alone.** Every chromatic mark comes with a text label. A
decisive CI says "decisive"; a run on CPU says "CPU". Colour speeds up reading
for someone who already knows what to look for — it is not the channel.

**The accent is near-black.** `ink-600` = `#0E131F`. Brand, primary action,
focus ring and the active navigation item use the action scale the way any
project in the design system would; here it simply has no hue. The system's
"where colour appears" rule still holds — what changes is that in Delphi,
appearing means appearing in black.

Azure (`#3170CF`) is the one exception, and it is **interface chrome only**:
focus ring, links, selection, the streaming cursor. It never touches a number.

It was violet (`#7C56FF`) until the entry screen was built. That screen is a
halftone of white dots on the brand black, and the brand black is a cold
blue-black: `#0E131F` sits at hue 222. Violet sits at 257 — far enough to read
as a second, borrowed identity rather than the same palette seen twice. Azure is
the ink's own hue with chroma added, so the accent is the light in the drawing
instead of a colour imported from outside it.

---

## 3. Second law — shape is identity

With no hue to separate two series, what separates them is **shape**. The
mechanism already exists in `base.css` and every new screen must use it rather
than inventing another:

```html
<div data-model="a"> … </div>
```

The element publishes `--m`, `--m-soft`, `--m-line` and `--m-dash`, and the
children consume them:

| Element | Model A | Model B |
|---|---|---|
| seal | filled | outlined |
| dot (`.dot-model`) | solid | hollow, 2px ring |
| rule (`.rail-model`) | solid | dashed |

Tying dot, rule, cursor and highlight to the **same** variable is what stops
column B from being solid in one component and dashed in another. If a new
component needs to tell A from B, it reads `--m`; it does not pick a grey.

And the reason grey-against-black is not enough: at 375px, with the columns
stacked, grey reads as "secondary text", not as "model B". Shape survives the
stacking; grey density does not.

---

## 4. Numbers

Half of this interface is numbers, and a badly formatted number lies with false
precision. The rules:

| Quantity | Format | Example |
|---|---|---|
| Proportion (win rate, coverage) | percentage; **precision follows n** | `62%` with n<100, `61.7%` with n≥100 |
| Coefficient (α, κ, τ_b, Cliff's δ, lift) | 2 decimals, explicit sign when it can be negative | `−0.08`, `0.71` |
| p-value | 3 decimals; below that, `p < 0.001` | `p = 0.034` |
| Count | integer | `24` |
| git SHA | 7 characters, mono, full text in `title` | `abc1234` |
| SHA-256 | 12 characters, mono, full text in `title` | `9f2a1b3c4d5e` |

**Precision follows n** is the least obvious rule and the most important. A win
rate computed over 24 pairs does not support `62.5%` — the third digit is
sampling noise typeset as if it were a measurement. Showing `62%` is not
imprecision, it is honesty about the resolution of the experiment.

**Every number that gets compared carries `tabular-nums`.** Table column, KPI
stack, both sides of an interval. Without it the digits dance line to line and
the vertical comparison, which is why the table exists, stops working.

**`—` for absent, and never `0`.** The distinction runs through the whole
platform: `null` is "not measured", `0` is "measured and came out zero", and
`false` is "ran on CPU". In `analyze.py` that decides whether latency is
suppressed and for which reason. A component that renders `null` as `0` erases
the difference — and erases it exactly where it matters.

**An interval is written as an interval**, never as three loose numbers:
`62% [48–75]`. The point and the bounds are one object; separating them invites
citing the point without the interval, which is the habit the platform exists
to fight.

---

## 5. The signature components

Three components carry the platform's thesis. They are why this interface is
not a CRUD.

### `IntervalBar` — the interval bar

The most important component in the product. It draws a CI over a 0…1 track,
with the **null line at 0.5** marked.

```
   0        0.25        0.5        0.75         1
   ├──────────┼──────────┼──────────┼──────────┤
                         ╎   ▐████●████▌
                         ╎   48%  62%   75%
                        null
```

What it makes immediate and no table does: **does the interval cross the null
line?** That is the question that decides whether there is a result at all, and
it becomes a spatial relationship instead of a mental comparison between two
decimals.

Rules:

- **Domain fixed at 0…1**, always. Auto-scaling would compress the axis and
  make a wide interval look narrow — the chart would lie in favour of the
  result.
- **Decisive** (does not cross the null): solid bar, green mark, label
  "decisive".
- **Inconclusive**: hatched bar, grey, label "crosses the null".
- **Observed and corrected stacked**, when there is a gold set. The
  judge-error correction shows up as a shift and a widening — which is the
  platform's whole argument, visible at a glance.

### `StageRail` — how far the run got

Four steps — frozen, generated, judged, analyzed — with the reached one filled.
The stage is derived from disk, not from a stored state field, and the rail
inherits that honesty: a run stalled at judging **looks** stalled.

### `OrderTable` — the 3×3 swap matrix

The two presentation orders crossed. The diagonal is agreement, the rest is
inconsistency. Without this table, "inconsistency rate: 12%" is a number nobody
can audit; with it, you can see where the 12% came from.

---

## 6. The three states, written out

Every asynchronous piece of content has all three, and the `Resource<T>` type
from `useResource` enforces it:

| State | Component | Rule |
|---|---|---|
| loading | `Skeleton` | in the **shape of the real box** — never a centred spinner |
| empty | `EmptyState` | with an action, and the icon in a solid tile; never loose light grey |
| error | `ErrorState` | with the server message and the `retry` the `Resource` carries |

The empty state of this platform almost always has a **command line** action,
not a button — "run `delphi analyze --run <id>`". Showing it as a copyable
command is more useful than a button the interface cannot honour.

---

## 7. Movement, and what it is allowed to say

Four libraries draw movement here — a dotted orb, a border beam, liquid metal
and a liquid drop. They arrive through **one** door, `shared/ui/Efeitos.tsx`,
and a test fails if a screen imports one of them directly. The wrapper answers
what the library cannot know: which theme the *Delphi* is in (the class on
`<html>`, never `prefers-color-scheme`), whether the effect sits on the page or
on an **inverted** surface — the composer, the black action, the running step —
and whether the reader asked for less motion.

The rules, and each one is a line you can cite in a review:

**Movement says "this is happening now" — never "this is good".** The orb marks
a process underway, and the verb it animates is the verb of the work: the judge
*solves*, the local model *composes*, the remote is a *connection*. The beam
says a box is working. Neither says anything about the answer.

**The orb does not replace the `Skeleton`.** §6 still holds: content arriving is
a skeleton in the shape of the real box. The orb is for a process with no box
yet — a tool running, a model generating, a juror deliberating.

**Effects stay achromatic.** The beam ships rainbow by default and the metal
ships iridescent; here the beam is `mono` and the metal is `silver`. The first
law does not get an exception because the exception is pretty: a coloured beam
around the composer would be saying something about an answer that has not
arrived.

**One metal per region.** It is the loudest thing in this interface, and two of
them side by side split the same glance. The halo is switched off wherever the
ring sits against another surface — the light spills outside the button by
design, and on the composer it reads as a smudge.

**Nothing overshoots, still.** `motion.css` governs: the drop under the segmented
control travels without wobble, and the metal freezes under
`prefers-reduced-motion`.

---

## 8. Anti-patterns, by name

Beyond the ones in the design system's table, these are Delphi's own:

| Mistake | Correction |
|---|---|
| Hue distinguishing model A from model B | shape: `data-model` + `.dot-model` / `.rail-model` |
| Green on "saved successfully" | green is only a decisive CI; operation success is achromatic |
| `null` rendered as `0` or `0%` | `—`, and a `title` saying why it was not measured |
| A point with no interval | `62% [48–75]`, always together |
| More decimals than n supports | precision follows n |
| A chart axis with auto scale | fixed 0…1 domain |
| A full 64-character hash on screen | 12 characters + `title`, and `min-w-0` on the container |
| A layout class travelling as a prop (`rail`) | `PageContainer` |
| `text-gray-500` as a "warning" colour | amber has meaning; grey is the absence of state |
| A class naming the CSS variable (`bg-surface-inverse`) | the axis is already in the prefix: `bg-inverse` |
