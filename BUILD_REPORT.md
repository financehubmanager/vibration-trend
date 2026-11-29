# BUILD REPORT — Vibration Trend Classification and Onset Estimation

Bounty: **Vibration Trend Classification and Onset Estimation**
(`u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08`, $20,
closes 2026-12-06T14:00Z). Program/v1, Python 3.13 stdlib only,
10 hidden tests (2 per label), 1.2 s cap per case, deterministic runs.

## 1. Algorithm design

All analysis is in **log10 amplitude** space (the signal spans orders of
magnitude; ratios become additive shifts).

### 1.1 Separating inactive floors and low operating levels

A series mixes three kinds of low readings, and they must be told apart:

- **Hard floor** — an inactive period logging a fixed low floor
  (10–1000× below baseline). Must be excluded from the level series *and*
  from the active count (rules A/B).
- **Low operating level** — the machine running at a recurring lower level
  (e.g. dev-8 alternates ~0.03 / ~0.38 all series long). Must be excluded
  from the level series but **counted as active**.
- **Glitch dip** — 1–2 isolated low readings. Handled by glitch cleaning.

Method: a **recursive gap-split** on sorted log-values (largest gap ≥ 0.35
dex, depth ≤ 3). The low cluster's runs in time order decide its fate:

- all runs short (≤4) → low operating level;
- long runs present and the low cluster is a **minority** → long interior
  runs are hard floor blocks, short runs are the low level; an edge run
  ≥1 dex below is hard, an edge run <1 dex below is a genuine low
  baseline (kept);
- long runs present and the low cluster is a **majority** → genuine level,
  kept (this is the guard that stops a few huge upward glitches at the end
  of a series from turning the whole series into a "floor" — the bug that
  once removed 74 of 81 readings).

A **valley detector** catches low readings the split misses (dev-7: the
post-recovery low drift closed the global gap to 0.24 dex): a reading is
low if it is >0.30 dex below the min of the max of the 5 readings before
and after it (the min protects genuine steps/ramps).

### 1.2 Glitches, active set, rules A/B

The level series is cleaned by local-median deviation (>0.6 dex, 2
passes). Glitches stay in the **active** set (all readings minus hard
floor), per the rules. Rule A (<15 active) or rule B (active span
<14 days) → `insufficient_data`.

### 1.3 Model fits (O(1) prefix-sum segment SSEs)

On the level series, four models are fitted by scanning changepoints
(coarse grid + local refine for large n, full scan otherwise):

| model | shape | params |
|---|---|---|
| STEP | constant / constant | 3 |
| RISE | flat, then log-linear (hockey stick, continuous) | 3 |
| QUAD | flat, then quadratic (accelerating rise) | 3 |
| SPIKE | constant / elevated / constant, via threshold crossing | 5 |

Selection is by **BIC** plus magnitude gates: step/rise need a level change
≥ 0.06 dex (1.15× — dev-2's 0.039 dex drift is correctly rejected,
dev-4's 0.092 dex step accepted). A step whose post-onset level keeps
rising (late median − early median > 0.20 dex *and* the RISE BIC is within
15 of the STEP BIC) is relabelled `sustained_rise`.

**SPIKE** is detected by threshold crossing, not by SSE splits (the splits
misplaced changepoints on short spikes and gradual recoveries): baseline
B = median of the first 20% of readings; the spike region is a maximal run
(gaps ≤2) of the median-3-smoothed level above B+0.12 dex. It runs on the
**normalised active series** — low-level readings shifted up by the
estimated level offset — so a spike that hits both operating levels is
fully visible (a low level otherwise thins the series and a 3-day spike
can drop below the ≥3-reading gate). A run validates only if: ≥3 elevated
readings, elevated span 2–14 days, peak−base ≥ 0.18 dex, ≥3 recovered
readings, |recovered−base| ≤ 0.20 dex. A validated spike is taken directly
(a step/rise never shows a recovery).

### 1.4 Rise onset (the hard part)

The hockey changepoint is the true model for a log-linear rise but is
biased by shape: pulled **early** by a pre-rise plateau step, **late** by
a convex (accelerating) rise. The estimator is shape-aware:

- **Plateau** — if a flat, elevated level (≥1.15× baseline) precedes the
  rise, use **E2**: the first persistent crossing of baseline×1.3 by the
  median-5-smoothed level. The plateau is detected two ways: (a) the
  pre-E2 window [E2−12, E2−1] is much flatter than the rise after E2
  (slope ratio < 0.4), or (b) a sharp step (≥0.08 dex, immediate jump
  ≥60% of the step) sits ≥3 days before E2. E2 is only trusted when it is
  within 20 days of the hockey changepoint. Dev-1 is exactly this shape
  (plateau ~11–13 for 12 days, then a rise to ~78): hockey alone gives
  31.89, E2 gives 42.02, reference 42.09.
- **Convex** (post-onset slope ratio > 1.3) — hockey changepoint. (The
  QUAD fit's changepoint is *not* used: a quadratic starting early with
  tiny curvature fits almost as well, so its k is unstable, landing
  14–26 days early. QUAD is kept only for label selection.)
- **Concave** (slope ratio < 0.85) — weighted midpoint
  hockey + w·(E2−hockey), w = 0.55 − 0.2·ratio.
- Otherwise — hockey changepoint.

### 1.5 Confirmation (rules C and the confirmation floors)

A change needs ≥6 active readings spanning ≥10 days before the onset and
≥7 spanning ≥14 days after it. If confirmation fails, the fitted
magnitude decides: a **small** fitted change (<0.20 dex) is a spurious
fit (noise) → `no_change`; a **large** one is a real-looking departure at
the very end → `insufficient_data` (rule C). This is what makes dev-3
insufficient (a 1.6 dex rise in the last 5 days) while a noise excursion
at the end of a flat series stays `no_change`.

Any exception or unreadable input → `{"label":"insufficient_data",
"onset_time":null}`. Onset is clamped into the input time range.

## 2. Test results

### 2.1 Public dev cases — 8/8 PASS (reference checker + house scorer)

| case | reference | got | onset (got / ref) |
|---|---|---|---|
| dev-1 | sustained_rise 42.0869 | sustained_rise | 42.02 / 42.09 |
| dev-2 | no_change | no_change | — |
| dev-3 | insufficient_data | insufficient_data | — |
| dev-4 | step_stable 74.088 | step_stable | 74.15 / 74.09 |
| dev-5 | no_change | no_change | — |
| dev-6 | step_stable 50.9925 | step_stable | 51.04 / 50.99 |
| dev-7 | spike_recovery 38.9931 | spike_recovery | 38.99 / 38.99 |
| dev-8 | no_change | no_change | — |

House scorer (`program/scorer/main.ts`): **8/8 passed, score 100**.

### 2.2 Synthetic stress suite (own generator, mimicking the dev cases)

60 cases per seed (12 per label), 4 seeds = 240 cases. Shapes: log-linear,
linear, accelerating, plateau, slowing rises; steps with ramps/overshoot;
spikes of 2.5–7 days; floors, two operating levels, glitches, weekly
cycles, gaps, restart transients; at most 2 stacked effects per case and
no floor/gap over the change region; noise σ 0.01–0.04 dex, random-walk
excursion ≤0.02 dex (matching the dev cases' observed noise).

| label | label correct | onset within ±4 d (change labels) |
|---|---|---|
| sustained_rise | 45/48 (94%) | 23/48 (48%) |
| step_stable | 47/48 (98%) | 46/48 (96%) |
| spike_recovery | 39/48 (81%) | 39/48 (81%) |
| no_change | 40/48 (83%) | — |
| insufficient_data | 48/48 (100%) | — |
| **total** | **219/240 (91%)** | **108/144 (75%)** |

### 2.3 Performance and determinism

Measured through the real `main.py` entry point (including interpreter
startup and JSON parsing):

| case | time |
|---|---|
| dev-1 … dev-8 | 53–78 ms each |
| n=30,000, step | 444 ms |
| n=30,000, rise | ~320 ms classifier (0.32 s) |
| n=30,000, noisy | ~260 ms classifier (0.26 s) |

Cap is 1,200 ms per case. Two runs of the full dev set are **byte-identical**.

Edge cases (all handled, no exceptions): n=4, n=14, n=15 with a <14-day
span, all values equal, single value repeated then a step, values of
1e6 / 1e-6, 2 readings, 1 reading, empty input, malformed JSON.

## 3. Limitations (known)

1. **Rise onset is the weakest part.** On synthetic rises the onset is
   within ±4 days only ~48% of the time. The failure modes are
   systematic: accelerating rises (the early slope is nearly invisible,
   so any estimator lands late) and plateau rises when the level series
   is thinned by a low operating level or the noise is high (the plateau
   step is only ~0.1 dex, so it can hide in the noise). The public dev
   rise (dev-1) is handled exactly, and log-linear rises are handled
   well (11/12 within ±4 days on clean cases), so the risk is
   concentrated in shapes the dev set does not show.
2. **Small changes are ambiguous.** A step or rise of ≲0.1 dex with noise
   σ≈0.04 dex is near the detection floor; the 0.06 dex magnitude gate
   trades false steps (random-walk excursions) against missed small steps.
3. **Spike vs. short glitch cluster.** A 2-reading elevation is
   indistinguishable from a glitch pair, so the spike gate requires ≥3
   elevated readings; a genuine 2-reading spike is missed.
4. **Stacked effects.** Cases with a floor block *and* a low operating
   level *and* a glitch cluster *and* a cycle on top of a change are
   harder than the single-effect cases the dev set shows; the suite caps
   stacking at 2 effects per case.
5. **A ≥10× step from a low baseline** can be mistaken for a floor block
   at the series start (the prefix-run rule uses a 1.0 dex gap threshold);
   the dev steps are ≤4.3×, so this is accepted risk.
6. **Rule-C boundary.** The 0.20 dex magnitude cut between "spurious fit
   → no_change" and "real departure → insufficient_data" is a judgement
   call; a genuine rule-C case with a small magnitude would be called
   `no_change`.
