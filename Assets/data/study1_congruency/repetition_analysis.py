"""
Did participants become more tolerant (accept more size mismatches) over time?

Time is measured two ways (trial order was fully shuffled per participant):
  rep   - k-th presentation of the same physical x visual condition (1-5)
  block - position in the session, 5 blocks of 54 trials

Tolerance = P(yes, "sizes match") for INCONGRUENT visual sizes (visual != 100%).
Mismatch level = steps away from 100% on the tested scale:
  0: 100 | 1: 87.5, 125 | 2: 75, 150 | 3: 67.5, 175 | 4: 50, 200
"""

import io
import contextlib
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
import statsmodels.api as sm

import analysis as A

PIDS = range(1, 17)
LEVEL = {100: 0, 87.5: 1, 125: 1, 75: 2, 150: 2, 67.5: 3, 175: 3, 50: 4, 200: 4}


def load():
    with contextlib.redirect_stdout(io.StringIO()):
        d = A.prepare_data(A.load_all_participants("p_sheets"))
    d = d[d["pid"].astype(int).isin(PIDS)].copy()
    d["pid"] = d["pid"].astype(int)
    d = d.sort_values(["pid", "trial"])
    d["cell"] = d["physicalSize"].astype(int).astype(str) + "_" + d["visualSize"].astype(str)
    d["rep"] = d.groupby(["pid", "cell"]).cumcount() + 1
    d["block"] = d["trial"] // 54 + 1
    d["level"] = d["visualSize"].map(LEVEL)
    d["incong"] = (d["level"] > 0).astype(int)
    return d


def gee(formula, d):
    m = smf.gee(formula, groups="pid", data=d, family=sm.families.Binomial(),
                cov_struct=sm.cov_struct.Exchangeable()).fit()
    return m


def per_participant_slopes(d, time):
    """Per participant: logistic slope of yes ~ time on incongruent trials,
    with condition fixed effects absorbed by centring yes within cell."""
    rows = []
    for pid, s in d[d.incong == 1].groupby("pid"):
        s = s.copy()
        # linear-probability slope of within-cell-centred response on time
        s["y_c"] = s["congruent"] - s.groupby("cell")["congruent"].transform("mean")
        s["t_c"] = s[time] - s.groupby("cell")[time].transform("mean")
        slope = (s["y_c"] * s["t_c"]).sum() / (s["t_c"] ** 2).sum()
        rows.append({"pid": pid, "slope": slope})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    d = load()
    inc = d[d.incong == 1]
    print(f"Participants: {d.pid.nunique()}   trials: {len(d)}   incongruent trials: {len(inc)}")

    # ── Descriptives ─────────────────────────────────────────────────────────
    for time in ("rep", "block"):
        print(f"\nP(yes) by {time}  (mean of participant means; SD across participants)")
        tab = (d.groupby(["pid", time, "incong"])["congruent"].mean()
                .unstack("incong").rename(columns={0: "veridical", 1: "incongruent"}))
        g = tab.groupby(time).agg(["mean", "std"]).round(3)
        print(g.to_string())

        lv = d.groupby(["pid", time, "level"])["congruent"].mean().groupby([time, "level"]).mean()
        print(f"\n  by mismatch level (rows {time}, cols level 0-4):")
        print(lv.unstack("level").round(3).to_string())

    # ── GEE logistic, condition fixed effects, clustered by participant ─────
    # Cells answered identically on every trial (e.g. all "no") carry no
    # information about change over time and cause separation - drop them.
    cell_mean = d.groupby("cell")["congruent"].transform("mean")
    dm = d[(cell_mean > 0) & (cell_mean < 1)]
    dropped = sorted(set(d.cell) - set(dm.cell))
    print("\n" + "=" * 70)
    print("GEE logistic: congruent ~ condition + time, clustered by participant")
    print(f"(cells with no response variance dropped: {dropped})")
    print("=" * 70)

    def report(label, x, time, scale, unit):
        x = x.copy()
        x["t"] = (x[time] - x[time].mean()) / scale
        m = gee("congruent ~ C(cell) + t", x)
        b, p = m.params["t"], m.pvalues["t"]
        lo, hi = m.conf_int().loc["t"]
        print(f"  {label:26s} OR {unit} = {np.exp(b):.3f}  "
              f"[{np.exp(lo):.3f}, {np.exp(hi):.3f}]  p = {p:.4f}")

    for time, scale, unit in (("rep", 1, "per repetition"), ("trial", 54, "per 54 trials")):
        report(f"incongruent, {time}", dm[dm.incong == 1], time, scale, unit)
    print()
    for lv in range(5):
        name = "veridical (100%)" if lv == 0 else f"mismatch level {lv}"
        report(f"{name}, rep", dm[dm.level == lv], "rep", 1, "per repetition")

    # ── Participant-level: slope per person, then test across people ────────
    print("\n" + "=" * 70)
    print("Per-participant slopes (incongruent trials, within-condition)")
    print("=" * 70)
    for time, unit in (("rep", "per repetition"), ("block", "per block")):
        sl = per_participant_slopes(d, time)
        t, p = stats.ttest_1samp(sl.slope, 0)
        w = stats.wilcoxon(sl.slope)
        print(f"  {time:5s}: mean change in P(yes) {unit} = {sl.slope.mean():+.4f} "
              f"(SD {sl.slope.std():.4f});  {int((sl.slope > 0).sum())}/{len(sl)} positive;  "
              f"t({len(sl)-1}) = {t:.2f}, p = {p:.4f};  Wilcoxon p = {w.pvalue:.4f}")
        print("    " + "  ".join(f"p{r.pid}:{r.slope:+.3f}" for r in sl.itertuples()))

    # ── Group acceptance band (P >= 0.5) refit separately per repetition ────
    print("\nGroup acceptance band width (P >= 0.5, % of physical), refit per repetition:")
    rows = []
    for r in range(1, 6):
        with contextlib.redirect_stdout(io.StringIO()):
            fits = A.fit_psychometric_curves(d[d.rep == r])
        rows.append({"rep": r, **{int(ps): f["upper_50"] - f["lower_50"]
                                  for ps, f in fits.items() if f is not None}})
    bw = pd.DataFrame(rows).set_index("rep")
    bw["mean"] = bw.mean(axis=1)
    print(bw.round(1).to_string())
    rho, p = stats.spearmanr(bw.index, bw["mean"])
    print(f"  Spearman rho(rep, mean width) = {rho:.2f}, p = {p:.3f}  (n = 5 points)")

    # ── First vs last repetition, P(yes) on incongruent ─────────────────────
    fr = inc[inc.rep.isin([1, 5])].groupby(["pid", "rep"])["congruent"].mean().unstack()
    t, p = stats.ttest_rel(fr[5], fr[1])
    print(f"\nIncongruent P(yes): rep 1 = {fr[1].mean():.3f}, rep 5 = {fr[5].mean():.3f}, "
          f"paired t({len(fr)-1}) = {t:.2f}, p = {p:.4f}")
