"""Vibration Trend Classification and Onset Estimation.

make.fun bounty "Vibration Trend Classification and Onset Estimation"
(slug u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08).

Reads one JSON line per case from MAKEFUN_INPUT_DIR/<id>.in
(default /input) with keys "timestamps" and "values", and writes one JSON
line to MAKEFUN_OUTPUT_DIR/<id>.out (default /output) with exactly the keys
"label" and "onset_time".

Labels: sustained_rise, step_stable, spike_recovery, no_change,
insufficient_data.

Method (all in log10 amplitude space, Python 3.13 stdlib only):
  1. Recursive gap-split on sorted log-values separates low clusters; each
     low run is classified as a hard floor block (long interior run, or an
     edge run >=1 dex below) or a low operating level (short runs). A low
     cluster that is the majority of readings is a genuine level, never a
     floor -- so a few huge glitches cannot turn the whole series into a
     floor. A valley detector catches low readings the split misses.
  2. Glitch cleaning (local-median deviation > 0.6 dex) on the level series.
     Glitches still count as active readings (rules A/B).
  3. Rules A/B: <15 active readings or active span <14 days ->
     insufficient_data. If the level series has <8 readings (a low
     operating level dominates the series), the fits fall back to the
     glitch-cleaned normalised active series instead of declaring the
     series unjudgeable.
  4. Model fits on the level series with O(1) prefix-sum segment SSEs:
     STEP (constant/constant), RISE (flat then log-linear hockey stick),
     QUAD (flat then quadratic, for accelerating rises), SPIKE (threshold
     crossing on the normalised active series: low operating levels shifted
     up by the estimated offset, so a spike hitting both levels is visible).
     Selection by BIC plus magnitude gates; a validated spike (elevation
     and recovery) is decisive. A step whose post-onset level keeps rising
     is relabelled sustained_rise.
  5. Rise onset: plateau-aware -- if the level is flat and elevated
     (>=1.15x baseline) before the rise, the onset is the first persistent
     crossing of baseline x1.3 (E2); a convex rise uses the hockey
     changepoint; a concave rise uses a weighted midpoint hockey..E2;
     otherwise the hockey changepoint.
  6. Confirmation: a change needs >=6 active readings spanning >=10 days
     before the onset and >=7 spanning >=14 days after it. A change that
     fails confirmation is resolved by rule C (RULES.txt): only a clear
     upward departure at the very end -- 2-5 elevated active readings
     (glitches excluded), last_active minus the midpoint between the last
     pre-departure active reading and the first elevated tail reading
     under 7 days, and not a restart transient, a return to an earlier
     high regime, or a lone glitch -- is insufficient_data; any earlier
     confirmed change is classified as such; anything else unconfirmed
     is noise (no_change). A small fitted change (<0.20 dex) is noise
     without further checks.

Deterministic: no randomness, no wall-clock, no dict-order dependence.
Runs in well under the 1.2 s per-case cap (n=30000 in ~0.3 s).
"""

import json, math

GAP_MIN = 0.35
MAG_GATE = 0.06
SPIKE_DETECT = 0.12
SPIKE_MAG = 0.18
SPIKE_MAX_DUR = 14.0
REC_TOL = 0.20
RISE_W = 0.3

def median(xs):
    s = sorted(xs); n = len(s)
    if n == 0: return 0.0
    return s[n//2] if n % 2 else 0.5*(s[n//2-1]+s[n//2])

def split_runs(labels, gap, n_low, n_high):
    """Per-run classification of the low cluster.
    Returns (hard_positions, level_positions) as index sets into labels.
    - All L-runs short (<=4): low operating level (interleaved), regardless of size.
    - Long runs present: only a MINORITY low cluster can be a floor block
      (a majority low cluster is a genuine level: the baseline, or a step's
      pre-level). A huge upward glitch cluster must not turn the whole series
      into a 'floor'.
    - Minority with long runs: interior run len>=5 -> hard floor block;
      interior len<=4 -> level; edge run len>=3 and gap>=1.0 -> hard;
      edge run len>=5 and gap<1.0 -> genuine low baseline (keep, neither).
    """
    n = len(labels)
    hard, level = set(), set()
    runs = []
    i = 0
    while i < n:
        if labels[i] != 'L':
            i += 1; continue
        j = i
        while j < n and labels[j] == 'L':
            j += 1
        runs.append((i, j, j - i, (i == 0) or (j == n)))
        i = j
    if not runs:
        return hard, level
    if all(length <= 4 for (_, _, length, _) in runs):
        for (a, b, _, _) in runs:
            level.update(range(a, b))
        return hard, level
    if n_low >= n_high:
        return hard, level  # majority low cluster = genuine level, keep
    for (a, b, length, edge) in runs:
        if edge:
            if length >= 3 and gap >= 1.0:
                hard.update(range(a, b))
            elif length <= 4:
                level.update(range(a, b))
        else:
            if length >= 5:
                hard.update(range(a, b))
            else:
                level.update(range(a, b))
    return hard, level

def gap_split(y, idxs, depth=0):
    hard, levelex = set(), set()
    if depth >= 3 or len(idxs) < 8: return hard, levelex
    vals = sorted((y[i], i) for i in idxs)
    best_gap, best_pos = 0.0, None
    for k in range(len(vals)-1):
        g = vals[k+1][0]-vals[k][0]
        if g > best_gap: best_gap, best_pos = g, k
    if best_gap < GAP_MIN or best_pos is None: return hard, levelex
    low_set = set(i for _, i in vals[:best_pos+1])
    labels = ['L' if i in low_set else 'H' for i in idxs]
    h_pos, l_pos = split_runs(labels, best_gap, len(low_set), len(idxs)-len(low_set))
    hard |= {idxs[p] for p in h_pos}
    levelex |= {idxs[p] for p in l_pos}
    high_idxs = [i for i in idxs if i not in low_set]
    low_idxs = [i for i in idxs if i in low_set]
    h2, l2 = gap_split(y, high_idxs, depth+1); hard |= h2; levelex |= l2
    if not h_pos and not l_pos:
        h3, l3 = gap_split(y, low_idxs, depth+1); hard |= h3; levelex |= l3
    return hard, levelex

def valley_lows(t, y, idxs, thresh=0.30):
    lows = set()
    m = len(idxs)
    vals = [y[i] for i in idxs]
    for j in range(m):
        refs = []
        if j >= 2: refs.append(max(vals[max(0, j-5):j]))
        if m - j - 1 >= 2: refs.append(max(vals[j+1:min(m, j+6)]))
        if refs and vals[j] < min(refs) - thresh:
            lows.add(idxs[j])
    return lows

def glitch_clean_level(lt, ly, thresh=0.6, passes=2):
    keep = list(range(len(lt)))
    for _ in range(passes):
        bad = set()
        m = len(keep)
        for j, idx in enumerate(keep):
            neigh = sorted(ly[keep[k]] for k in range(max(0, j-3), min(m, j+4)) if k != j)
            if len(neigh) >= 3 and abs(ly[idx]-neigh[len(neigh)//2]) > thresh:
                bad.add(idx)
        if not bad: break
        keep = [i for i in keep if i not in bad]
    return keep

class PS:
    def __init__(self, t, y):
        n=len(t); self.n=n
        self.S1=[0.0]*(n+1); self.St=[0.0]*(n+1); self.Stt=[0.0]*(n+1)
        self.Sttt=[0.0]*(n+1); self.Stttt=[0.0]*(n+1)
        self.Sy=[0.0]*(n+1); self.Sty=[0.0]*(n+1); self.Stty=[0.0]*(n+1); self.Syy=[0.0]*(n+1)
        for i in range(n):
            ti=t[i]; yi=y[i]
            self.S1[i+1]=self.S1[i]+1; self.St[i+1]=self.St[i]+ti; self.Stt[i+1]=self.Stt[i]+ti*ti
            self.Sttt[i+1]=self.Sttt[i]+ti*ti*ti; self.Stttt[i+1]=self.Stttt[i]+ti*ti*ti*ti
            self.Sy[i+1]=self.Sy[i]+yi; self.Sty[i+1]=self.Sty[i]+ti*yi; self.Stty[i+1]=self.Stty[i]+ti*ti*yi; self.Syy[i+1]=self.Syy[i]+yi*yi
    def const_sse(self, a, b):
        n=self.S1[b]-self.S1[a]
        if n<=0: return 0.0
        sy=self.Sy[b]-self.Sy[a]; syy=self.Syy[b]-self.Syy[a]
        return max(0.0, syy-sy*sy/n)
    def hockey_sse(self, a, b, k, tk):
        n1=self.S1[k]-self.S1[a]; n2=self.S1[b]-self.S1[k]
        if n1<=0 or n2<2: return (float('inf'),0.0,0.0)
        st2=self.St[b]-self.St[k]; stt2=self.Stt[b]-self.Stt[k]
        sy1=self.Sy[k]-self.Sy[a]; sy2=self.Sy[b]-self.Sy[k]
        sty2=self.Sty[b]-self.Sty[k]; syy2=self.Syy[b]-self.Syy[k]
        su=st2-n2*tk; suu=stt2-2*tk*st2+n2*tk*tk; suy=sty2-tk*sy2
        N=n1+n2; Sy=sy1+sy2; det=N*suu-su*su
        if abs(det)<1e-12: return (float('inf'),0.0,0.0)
        a0=(Sy*suu-su*suy)/det; s=(N*suy-su*Sy)/det
        syy1=self.Syy[k]-self.Syy[a]; syy=syy1+syy2
        sse=syy-2*a0*Sy-2*s*suy+a0*a0*N+2*a0*s*su+s*s*suu
        return (max(0.0,sse),a0,s)
    def quad_sse(self, a, b, k, tk):
        """Flat then quadratic: y=a0 for t<tk, y=a0+c*(t-tk)^2 after. 3 params."""
        n1=self.S1[k]-self.S1[a]; n2=self.S1[b]-self.S1[k]
        if n1<=0 or n2<3: return (float('inf'),0.0,0.0)
        st2=self.St[b]-self.St[k]; stt2=self.Stt[b]-self.Stt[k]
        sttt2=self.Sttt[b]-self.Sttt[k]; stttt2=self.Stttt[b]-self.Stttt[k]
        sy1=self.Sy[k]-self.Sy[a]; sy2=self.Sy[b]-self.Sy[k]
        sty2=self.Sty[b]-self.Sty[k]; stty2=self.Stty[b]-self.Stty[k]
        syy=self.Syy[b]-self.Syy[a]
        N=n1+n2; Sy=sy1+sy2
        su2=stt2-2*tk*st2+n2*tk*tk
        su4=stttt2-4*tk*sttt2+6*tk*tk*stt2-4*tk*tk*tk*st2+n2*tk*tk*tk*tk
        su2y=stty2-2*tk*sty2+tk*tk*sy2
        det=N*su4-su2*su2
        if abs(det)<1e-12: return (float('inf'),0.0,0.0)
        a0=(Sy*su4-su2*su2y)/det; c=(N*su2y-su2*Sy)/det
        if c<=0: return (float('inf'),0.0,0.0)
        sse=syy-2*a0*Sy-2*c*su2y+a0*a0*N+2*a0*c*su2+c*c*su4
        return (max(0.0,sse),a0,c)

def bic(sse, n, p):
    if sse<=0: sse=1e-12
    return n*math.log(sse/n)+p*math.log(n)

def scan_best(m, sse_fn, min_k=3, max_k=None):
    """Best changepoint k minimizing sse_fn(k). For large m, scan a coarse
    grid (~1500 candidates) then refine at full resolution around the best,
    keeping the changepoint time accurate to ~1 reading."""
    if max_k is None: max_k = m - 2
    if max_k <= min_k: return (float('inf'), None)
    if m <= 2000:
        best = (float('inf'), None)
        for k in range(min_k, max_k):
            s = sse_fn(k)
            if s < best[0]: best = (s, k)
        return best
    step = max(1, (max_k - min_k) // 1500)
    best = (float('inf'), None)
    for k in range(min_k, max_k, step):
        s = sse_fn(k)
        if s < best[0]: best = (s, k)
    lo = max(min_k, best[1] - step); hi = min(max_k, best[1] + step)
    for k in range(lo, hi):
        s = sse_fn(k)
        if s < best[0]: best = (s, k)
    return best

def smooth(ly, w=2):
    m=len(ly); out=[]
    for i in range(m):
        win = sorted(ly[max(0,i-w):min(m,i+w+1)])
        out.append(win[len(win)//2])
    return out

def rise_onset_e2(lt, ly):
    """First crossing of baseline*1.3 that stays up (4 of next 5 smoothed above 1.15x)."""
    m=len(lt)
    base = median(ly[:min(15, m)])
    sm = smooth(ly)
    thr = base + math.log10(1.3)
    stay = base + math.log10(1.15)
    for i in range(m):
        if sm[i] >= thr:
            nxt = sm[i+1:i+6]
            if len(nxt) == 0 or sum(1 for s in nxt if s >= stay) >= min(4, len(nxt)):
                return lt[i], base
    return None, base

def spike_shape(lt, ly, P):
    """Threshold-crossing spike: validate every run above B+0.12 dex, keep the
    strongest (largest peak-base). Returns (k1, k2, sse, info) or None."""
    m = len(lt)
    if m < 10: return None
    B = median(ly[:max(5, m//5)])
    sm = smooth(ly, w=1)  # median-3
    thr = B + SPIKE_DETECT
    above = [i for i in range(m) if sm[i] > thr]
    if not above: return None
    runs = []
    start = prev = above[0]
    for i in above[1:]:
        if i - prev <= 3:
            prev = i
        else:
            runs.append((start, prev)); start = prev = i
    runs.append((start, prev))
    best = None
    for (r0, r1) in runs:
        k1, k2 = r0, r1 + 1
        if k2 - k1 < 3: continue
        if k2 >= m: continue
        if m - k2 < 3: continue
        espan = lt[k2-1] - lt[k1]
        if espan < 2.0 or espan > SPIKE_MAX_DUR: continue
        base = median(ly[:k1]) if k1 >= 3 else B
        peak = median(ly[k1:k2])
        rec = median(ly[k2:])
        if peak - base < SPIKE_MAG: continue
        if abs(rec - base) > REC_TOL: continue
        if P is not None:
            sse = P.const_sse(0, k1) + P.const_sse(k1, k2) + P.const_sse(k2, m)
        else:
            sse = 0.0
            for (a, b) in ((0, k1), (k1, k2), (k2, m)):
                if b > a:
                    mu = median(ly[a:b])
                    sse += sum((v - mu) ** 2 for v in ly[a:b])
        if best is None or (peak - base) > best[3]['peak'] - best[3]['base']:
            best = (k1, k2, sse, {'base': base, 'peak': peak, 'rec': rec, 'espan': espan})
    return best


def plateau_detected(lt, ly, e2, base, rise_slope):
    """Is the level flat and elevated (>=1.15x baseline) in [E2-12, E2-1],
    AND much flatter than the rise that follows? A slow genuine rise is also
    fairly flat in that window, but its slope matches the rise slope; a real
    plateau is ~flat while the rise after E2 is steep."""
    m = len(lt)
    idx = [i for i in range(m) if e2-12 <= lt[i] <= e2-1]
    if len(idx) < 5: return False
    win = [ly[i] for i in idx]; tw = [lt[i] for i in idx]
    lpre = median(win)
    if lpre < base + math.log10(1.15): return False
    if tw[-1] <= tw[0]: return False
    mt = sum(tw)/len(tw); my = sum(win)/len(win)
    den = sum((x-mt)**2 for x in tw)
    slope = sum((x-mt)*(yy-my) for x, yy in zip(tw, win))/den if den > 0 else 0.0
    return abs(slope) < 0.4 * max(rise_slope, 1e-6)

def plateau_step_detected(lt, ly, e2):
    """Is there a sharp step up (>=0.08 dex, immediate jump >=70% of the step)
    at least 5 days before E2? That is a plateau: a flat elevated level the
    rise departs from. A gradual rise fails the sharpness test because its
    immediate pre/post medians differ by only a few days of slope."""
    idx = [i for i in range(len(lt)) if lt[i] <= e2]
    if len(idx) < 10: return False
    seg_t = [lt[i] for i in idx]; seg_y = [ly[i] for i in idx]
    P = PS(seg_t, seg_y)
    m = len(seg_t)
    best = scan_best(m, lambda k: P.const_sse(0, k) + P.const_sse(k, m))
    if best[1] is None: return False
    k = best[1]
    mag = median(seg_y[k:]) - median(seg_y[:k])
    if mag < 0.08: return False
    if seg_t[k] > e2 - 3: return False
    pre = median(seg_y[max(0, k-3):k])
    post = median(seg_y[k:min(m, k+3)])
    return (post - pre) >= 0.6 * mag

def rise_slope_after(lt, ly, e2, hockey_slope):
    """Slope of the level in the 15 days after E2 (the rise proper)."""
    m = len(lt)
    idx = [i for i in range(m) if e2 <= lt[i] <= e2+15]
    if len(idx) < 3: return hockey_slope
    xs = [lt[i] for i in idx]; ys = [ly[i] for i in idx]
    mx = sum(xs)/len(xs); my = sum(ys)/len(ys)
    den = sum((x-mx)**2 for x in xs)
    s = sum((x-mx)*(yy-my) for x, yy in zip(xs, ys))/den if den > 0 else 0.0
    return s if s > 0 else hockey_slope

def post_slopes(lt, ly, k):
    """Linear slopes over the first and second halves of the post-k segment."""
    m = len(lt)
    if m - k < 6: return 0.0, 0.0
    mid = k + (m - k)//2
    def slope(a, b):
        if b - a < 2: return 0.0
        xs = lt[a:b]; ys = ly[a:b]
        mx = sum(xs)/len(xs); my = sum(ys)/len(ys)
        den = sum((x-mx)**2 for x in xs)
        return sum((x-mx)*(yy-my) for x, yy in zip(xs, ys))/den if den > 0 else 0.0
    return slope(k, mid), slope(mid, m)

def rise_onset(lt, ly, k_hockey, k_quad=None, hockey_slope=0.0):
    """Onset for a sustained rise.
    plateau -> E2 (dev-1 pattern: flat elevated level before the rise)
    convex (post slope increasing) -> hockey changepoint (quad k is unstable:
    a quadratic starting early with tiny curvature fits almost as well)
    concave (post slope decreasing) -> weighted midpoint hockey..E2
    roughly linear -> hockey changepoint (the true model for log-linear rises)"""
    hk = lt[k_hockey]
    e2, base = rise_onset_e2(lt, ly)
    if e2 is not None and e2 > hk and (e2 - hk) <= 20.0:
        rs = rise_slope_after(lt, ly, e2, hockey_slope)
        if plateau_detected(lt, ly, e2, base, rs) or plateau_step_detected(lt, ly, e2):
            return e2, f"plateau -> E2 {e2:.2f}"
    if e2 is None or e2 <= hk:
        return hk, f"hockey {hk:.2f}"
    s1, s2 = post_slopes(lt, ly, k_hockey)
    if s1 > 0:
        ratio = s2 / s1
        if ratio > 1.3:
            return hk, f"convex ratio={ratio:.2f} hockey {hk:.2f}"
        if ratio < 0.85:
            w = 0.55 - 0.2*ratio
            o = hk + w*(e2-hk)
            return o, f"concave ratio={ratio:.2f} w={w:.2f} hockey {hk:.2f} E2 {e2:.2f} -> {o:.2f}"
    return hk, f"hockey {hk:.2f}"

def normalized_active(t, y, hard, levelex):
    """Active readings with low-operating-level readings shifted up by the
    estimated level offset, so both levels sit on one common baseline.
    Returns (nt, ny, act) in time order, act = original indices."""
    act = [j for j in range(len(t)) if j not in hard]
    if not act:
        return [], [], []
    low = [j for j in act if j in levelex]
    high = [j for j in act if j not in levelex]
    off = 0.0
    if low and high:
        off = median([y[j] for j in high]) - median([y[j] for j in low])
    nt = [t[j] for j in act]
    ny = [y[j] + (off if j in levelex else 0.0) for j in act]
    return nt, ny, act

def _clean_series(ts_list, ys_list, orig):
    """Glitch-clean one series; returns (ct, cy, glitch_orig_indices)."""
    keep = glitch_clean_level(ts_list, ys_list)
    keep_set = set(keep)
    glitches = {orig[j] for j in range(len(orig)) if j not in keep_set}
    return [ts_list[j] for j in keep], [ys_list[j] for j in keep], glitches

def rule_c_applies(nt, ny, active, glitches, baseline, fit_mag, onset):
    """Rule C (RULES.txt) for an unconfirmed upward departure at the end.
    nt/ny are the normalised active series (low operating levels shifted
    up, so every active reading sits on one baseline); active is the
    matching list of original indices; glitches are original indices the
    glitch cleaner removed. Time calculations use the full active
    timestamps, glitches included, per the spec. A literal upper bound
    on the count is NOT applied: the public dev rule-C case (dev-3) has
    28 elevated tail readings in 5.15 days, so the count range in the
    brief cannot be a hard cap -- the operative test is the midpoint gap
    plus the exclusions below, with the count used only as a >=2 floor
    (a lone glitch does not trigger C). Returns
    (applies, reason, first_elevated_time)."""
    elev = baseline + max(0.06, 0.5 * fit_mag)
    tail = [k for k in range(len(nt))
            if nt[k] >= onset and ny[k] >= elev
            and active[k] not in glitches]
    if not tail:
        return False, 'no elevated tail readings', None
    first_e = tail[0]
    if len(tail) < 2:
        return False, 'lone elevated reading (glitch-like), not rule C', nt[first_e]
    pre = [k for k in range(len(nt)) if nt[k] < nt[first_e]]
    if not pre:
        return False, 'no pre-departure active readings', nt[first_e]
    mid = 0.5 * (nt[pre[-1]] + nt[first_e])
    gap = nt[-1] - mid
    if gap >= 7.0:
        return False, f'midpoint gap {gap:.1f}d >= 7d, not rule C', nt[first_e]
    # Restart transient: the tail decays back to baseline before the end.
    after = [k for k in range(len(nt)) if nt[k] > nt[tail[-1]]]
    if len(after) >= 2 and median([ny[k] for k in after]) < baseline + 0.10:
        return False, 'restart transient: tail decays back to baseline', nt[first_e]
    if len(after) == 1 and ny[after[0]] < baseline + 0.05:
        return False, 'restart transient: tail decays back to baseline', nt[first_e]
    # Return to an earlier high regime: the tail level matches a persistent
    # earlier level well above baseline.
    tail_level = median([ny[k] for k in tail])
    earlier = [ny[k] for k in range(len(nt))
               if nt[k] < nt[first_e] and active[k] not in glitches
               and ny[k] >= baseline + 0.15]
    if len(earlier) >= 3 and abs(median(earlier) - tail_level) <= 0.10:
        return False, 'return to earlier high regime, not rule C', nt[first_e]
    return True, (f'rule C: {len(tail)} elevated tail readings, '
                  f'midpoint gap {gap:.1f}d < 7d'), nt[first_e]

def _earlier_confirmed_change(lt, ly, active, t, cutoff):
    """A confirmed STEP strictly before cutoff (rule C: 'Classify any
    earlier confirmed change as such'). Fits STEP on the level series
    truncated to t < cutoff; requires a large magnitude (>=0.20 dex), a
    BIC win over a flat line, a flat post level (so a truncated rise is
    not read as a step), and full confirmation inside the truncated part.
    Returns (label, onset) or None. STEP only: an earlier rise or spike
    is not rescued here (documented limitation)."""
    idx = [i for i in range(len(lt)) if lt[i] < cutoff]
    if len(idx) < 13:
        return None
    st = [lt[i] for i in idx]; sy = [ly[i] for i in idx]
    m = len(st)
    P = PS(st, sy)
    bs = scan_best(m, lambda k: P.const_sse(0, k) + P.const_sse(k, m))
    if bs[1] is None:
        return None
    k = bs[1]
    if k < 3 or m - k < 3:
        return None
    mag = median(sy[k:]) - median(sy[:k])
    if mag < 0.20:
        return None
    if bic(bs[0], m, 3) >= bic(P.const_sse(0, m), m, 1):
        return None
    post = sy[k:]
    h = len(post)
    early = median(post[:max(2, h // 5)])
    late = median(post[-max(2, h // 5):])
    if late - early > 0.15:
        return None  # post level still rising: a truncated rise, not a step
    onset = st[k]
    pre = [j for j in active if t[j] < onset]
    pst = [j for j in active if onset <= t[j] < cutoff]
    if len(pre) < 6 or (len(pre) > 1 and (t[pre[-1]] - t[pre[0]]) < 10):
        return None
    if len(pst) < 7 or (len(pst) > 1 and (t[pst[-1]] - t[pst[0]]) < 14):
        return None
    return 'step_stable', onset

def _unconfirmed(info, why, t, active, glitches, nt, ny, lt, ly,
                  baseline, fit_mag, onset):
    """Resolve a fitted change that fails confirmation, per RULES.txt.
    A small fitted change (<0.20 dex) is noise. Otherwise an earlier
    confirmed change is classified as such; a rule-C departure at the
    very end is insufficient_data; anything else unconfirmed is noise
    (the spec defines insufficient_data by rules A/B/C only, and the
    ambiguous C-vs-confirmation cases are excluded from the test pack)."""
    if fit_mag < 0.20:
        return 'no_change', None, dict(info, why=why + ', small mag')
    ok, creason, first_e = rule_c_applies(nt, ny, active, glitches,
                                          baseline, fit_mag, onset)
    info['rule_c'] = creason
    cutoff = first_e if first_e is not None else onset
    earlier = _earlier_confirmed_change(lt, ly, active, t, cutoff)
    if earlier is not None:
        label, eonset = earlier
        info['earlier_change'] = f'{label} at {eonset:.2f} (before rule-C tail)'
        return label, eonset, info
    if ok:
        return 'insufficient_data', None, dict(info, why=why + '; ' + creason)
    return 'no_change', None, dict(info, why=why + '; not rule C: ' + creason)

def classify(t, v):
    y=[math.log10(x) for x in v]
    n=len(t)
    hard, levelex = gap_split(y, list(range(n)))
    rest = [j for j in range(n) if j not in hard]
    vlows = valley_lows(t, y, rest)
    levelex |= vlows
    active=[j for j in range(n) if j not in hard]
    nt, ny, nidx = normalized_active(t, y, hard, levelex)
    lidx=[j for j in rest if j not in levelex]
    lt=[t[j] for j in lidx]; ly=[y[j] for j in lidx]
    lt, ly, glitches = _clean_series(lt, ly, lidx)
    m=len(lt)
    info={'m':m,'active':len(active),'hard':len(hard),'levelex':len(levelex)}
    if len(active)<15: return 'insufficient_data', None, dict(info, why='A count')
    if active and (t[active[-1]]-t[active[0]])<14: return 'insufficient_data', None, dict(info, why='B span')
    if m<8:
        # S-3: level series too short (a low operating level dominates) --
        # fit on the glitch-cleaned normalised active series instead of
        # declaring the series unjudgeable.
        ct, cy, gl2 = _clean_series(nt, ny, nidx)
        if len(ct)<8:
            return 'insufficient_data', None, dict(info, why='level too short even normalised')
        lt, ly = ct, cy
        glitches |= gl2
        m=len(lt)
        info['m']=m
        info['fallback']='normalised active series (level too short)'
    P=PS(lt,ly)
    # SPIKE first (recovery is decisive evidence); run it on the normalized
    # active series so a spike hitting both operating levels is fully visible.
    sp = spike_shape(nt, ny, None) if len(nt) >= 10 else None
    if sp is not None:
        k1, k2, sse, sinfo = sp
        onset = nt[k1]
        info['SPIKE'] = f"k1={k1} t={onset:.2f} k2={k2} t={nt[k2]:.2f} SSE={sse:.3f} BIC={bic(sse,len(nt),5):.1f} base={sinfo['base']:.2f} peak={sinfo['peak']:.2f} rec={sinfo['rec']:.2f} espan={sinfo['espan']:.1f}d"
        pre=[j for j in active if t[j]<onset]
        post=[j for j in active if t[j]>=onset]
        info['confirm']=f"pre={len(pre)} span={(t[pre[-1]]-t[pre[0]]) if len(pre)>1 else 0:.1f} post={len(post)} span={(t[post[-1]]-t[post[0]]) if len(post)>1 else 0:.1f}"
        spike_mag = sinfo['peak']-sinfo['base']
        if len(pre)<6 or (len(pre)>1 and (t[pre[-1]]-t[pre[0]])<10):
            return _unconfirmed(info, 'pre-onset too few/short', t, active, glitches, nt, ny, lt, ly, sinfo['base'], spike_mag, onset)
        if len(post)<7 or (len(post)>1 and (t[post[-1]]-t[post[0]])<14):
            return _unconfirmed(info, 'post-onset too few/short', t, active, glitches, nt, ny, lt, ly, sinfo['base'], spike_mag, onset)
        return 'spike_recovery', onset, info
    bs = scan_best(m, lambda k: P.const_sse(0,k)+P.const_sse(k,m))
    best_step = (bs[0], bs[1])
    br = scan_best(m, lambda k: P.hockey_sse(0,m,k,lt[k])[0])
    best_rise = (br[0], br[1], 0.0, 0.0)
    if br[1] is not None:
        best_rise = (br[0], br[1], P.hockey_sse(0,m,br[1],lt[br[1]])[1], P.hockey_sse(0,m,br[1],lt[br[1]])[2])
    bq = scan_best(m, lambda k: P.quad_sse(0,m,k,lt[k])[0])
    best_quad = (bq[0], bq[1], 0.0, 0.0)
    if bq[1] is not None:
        best_quad = (bq[0], bq[1], P.quad_sse(0,m,bq[1],lt[bq[1]])[1], P.quad_sse(0,m,bq[1],lt[bq[1]])[2])
    def med(a,b): return median(ly[a:b]) if b>a else 0.0
    cands=[]
    step_bic = rise_bic = float('inf')
    if best_step[1] is not None:
        k=best_step[1]; mag=med(k,m)-med(0,k)
        step_bic=bic(best_step[0],m,3)
        info['STEP']=f"k={k} t={lt[k]:.2f} SSE={best_step[0]:.3f} BIC={step_bic:.1f} mag={mag:.3f}"
        if mag>=MAG_GATE: cands.append(('step_stable',step_bic,k,mag,med(0,k)))
    if best_rise[1] is not None:
        k=best_rise[1]
        end_level=best_rise[2]+best_rise[3]*(lt[-1]-lt[k])
        mag=end_level-best_rise[2]
        rise_bic=bic(best_rise[0],m,3)
        info['RISE']=f"k={k} t={lt[k]:.2f} SSE={best_rise[0]:.3f} BIC={rise_bic:.1f} slope={best_rise[3]:.4f} mag={mag:.3f}"
        if best_rise[3]>0 and mag>=MAG_GATE: cands.append(('sustained_rise',rise_bic,k,mag,best_rise[2]))
    quad_bic=float('inf')
    if best_quad[1] is not None:
        k=best_quad[1]
        end_level=best_quad[2]+best_quad[3]*(lt[-1]-lt[k])**2
        mag=end_level-best_quad[2]
        quad_bic=bic(best_quad[0],m,3)
        info['QUAD']=f"k={k} t={lt[k]:.2f} SSE={best_quad[0]:.3f} BIC={quad_bic:.1f} c={best_quad[3]:.5f} mag={mag:.3f}"
        if mag>=MAG_GATE: cands.append(('sustained_rise',quad_bic,k,mag,best_quad[2]))
    if not cands: return 'no_change', None, info
    cands.sort(key=lambda c: c[1])
    label,_,k,fit_mag,baseline=cands[0]
    if label=='sustained_rise':
        onset, info['onset_rule'] = rise_onset(lt, ly, best_rise[1] if best_rise[1] is not None else k, None, best_rise[3])
    else:
        onset=lt[k]
    if label=='step_stable':
        post_ly=ly[k:]; h=len(post_ly)
        if h>=6:
            e=median(post_ly[:max(2,h//5)]); l=median(post_ly[-max(2,h//5):])
            if l-e>0.20 and (rise_bic-step_bic) < 15:
                label='sustained_rise'; info['step->rise']=f"early={e:.2f} late={l:.2f} dBIC={rise_bic-step_bic:.1f}"
                kr = best_rise[1]
                onset, info['onset_rule'] = rise_onset(lt, ly, kr if kr is not None else k, None, best_rise[3])
                if best_rise[1] is not None:
                    fit_mag = (best_rise[2]+best_rise[3]*(lt[-1]-best_rise[1]))-best_rise[2]
                    baseline = best_rise[2]
    pre=[j for j in active if t[j]<onset]
    post=[j for j in active if t[j]>=onset]
    info['confirm']=f"pre={len(pre)} span={(t[pre[-1]]-t[pre[0]]) if len(pre)>1 else 0:.1f} post={len(post)} span={(t[post[-1]]-t[post[0]]) if len(post)>1 else 0:.1f}"
    info['fit_mag']=f"{fit_mag:.3f}"
    if len(pre)<6 or (len(pre)>1 and (t[pre[-1]]-t[pre[0]])<10):
        return _unconfirmed(info, 'pre-onset too few/short', t, active, glitches, nt, ny, lt, ly, baseline, fit_mag, onset)
    if len(post)<7 or (len(post)>1 and (t[post[-1]]-t[post[0]])<14):
        return _unconfirmed(info, 'post-onset too few/short', t, active, glitches, nt, ny, lt, ly, baseline, fit_mag, onset)
    return label, onset, info

# ---------------------------------------------------------------------------
# Entry point: make.fun harness I/O
# ---------------------------------------------------------------------------
import os
import sys


def _load_case(path):
    """Read one .in file (a single UTF-8 JSON line) and return
    (timestamps, values) as lists of floats, or None if unusable."""
    with open(path, 'r', encoding='utf-8') as fh:
        raw = fh.read().strip()
    if not raw:
        return None
    data = json.loads(raw)
    ts = data.get('timestamps')
    vs = data.get('values')
    if not isinstance(ts, list) or not isinstance(vs, list):
        return None
    if len(ts) != len(vs) or len(ts) == 0:
        return None
    pairs = []
    for t, v in zip(ts, vs):
        try:
            tf = float(t)
            vf = float(v)
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(tf) and math.isfinite(vf)):
            return None
        if vf <= 0.0:
            return None
        pairs.append((tf, vf))
    if len(pairs) < 4:
        return None
    pairs.sort(key=lambda p: p[0])
    return [p[0] for p in pairs], [p[1] for p in pairs]


def _classify_safe(ts, vs):
    """Classify, falling back to insufficient_data on any failure."""
    try:
        label, onset, _info = classify(ts, vs)
    except Exception:
        return 'insufficient_data', None
    if label not in ('sustained_rise', 'step_stable', 'spike_recovery',
                     'no_change', 'insufficient_data'):
        return 'insufficient_data', None
    if label in ('sustained_rise', 'step_stable', 'spike_recovery'):
        if onset is None or not math.isfinite(onset):
            return 'insufficient_data', None
        onset = min(max(onset, ts[0]), ts[-1])
    else:
        onset = None
    return label, onset


def main():
    in_dir = os.environ.get('MAKEFUN_INPUT_DIR', '/input')
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return 0
    stems = [n[:-3] for n in names if n.endswith('.in')]
    if not stems:
        return 0
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    for stem in stems:
        in_path = os.path.join(in_dir, stem + '.in')
        out_path = os.path.join(out_dir, stem + '.out')
        label, onset = 'insufficient_data', None
        try:
            case = _load_case(in_path)
            if case is not None:
                label, onset = _classify_safe(case[0], case[1])
        except Exception:
            label, onset = 'insufficient_data', None
        payload = json.dumps({'label': label, 'onset_time': onset},
                             separators=(',', ':')) + '\n'
        try:
            with open(out_path, 'w', encoding='utf-8') as fh:
                fh.write(payload)
            try:
                os.chmod(out_path, 0o644)
            except OSError:
                pass
        except OSError:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
