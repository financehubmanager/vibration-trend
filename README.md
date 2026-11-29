# Vibration Trend Classification and Onset Estimation

[![make.fun · u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/financehubmanager/vibration-trend/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/financehubmanager/vibration-trend/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

Entry for the make.fun bounty **"Vibration Trend Classification and Onset
Estimation"** (slug
`u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08`, $20).
Python 3.13, standard library only, deterministic.

## What it does

Reads one JSON line per case from `MAKEFUN_INPUT_DIR/<id>.in` (default
`/input`) with keys `timestamps` (elapsed days) and `values` (amplitudes),
and writes one JSON line to `MAKEFUN_OUTPUT_DIR/<id>.out` (default `/output`)
with exactly `{"label": ..., "onset_time": ...}`.

Labels: `sustained_rise`, `step_stable`, `spike_recovery`, `no_change`,
`insufficient_data` — following the bouty's rules A/B/C for insufficient
data, including the 15-reading / 14-day active-span floors and the
confirmation requirements (≥6 readings spanning ≥10 days before onset,
≥7 spanning ≥14 days after).

## Run

```sh
python3 main.py
```

## Method (summary)

All analysis is in log10 amplitude space. A recursive gap-split separates
low clusters into hard floor blocks (inactive periods) and low operating
levels; a valley detector catches low readings the split misses. Glitches
are cleaned from the level series but still count as active readings.
Four models are fitted with O(1) prefix-sum segment SSEs — STEP, RISE
(flat + log-linear), QUAD (flat + quadratic, for accelerating rises), and
SPIKE (threshold crossing on the normalised active series) — and selected
by BIC with magnitude gates. Rise onset is plateau-aware (E2 crossing when
a flat elevated level precedes the rise, hockey changepoint for log-linear
rises, weighted midpoint for concave rises). See `BUILD_REPORT.md` for the
full design, test results, runtimes, and limitations.

## Results

- Public dev cases: **8/8 pass** the reference checker; house scorer
  **8/8, score 100**.
- Synthetic stress suite (own generator, 4 seeds × 60 cases): label
  accuracy ~90%; rise-onset within ±4 days in ~50% of rise cases (the
  hardest part — see BUILD_REPORT.md).
- Runtime: 53–78 ms per dev case; 444 ms for a 30,000-reading case
  (cap 1,200 ms). Two runs are byte-identical.
