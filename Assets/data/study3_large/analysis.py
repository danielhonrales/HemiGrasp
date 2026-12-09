"""
Psychophysics analysis: Study 3 — visual size congruency
Combines study3_small (shrink, 40–60 mm) and study3_large (expand, 80–180 mm)

Design:
  - 12 participants, within-subject
  - Scenarios: one-hand, two-hand
  - Small sub-study: visual 40–60 mm, direction=shrink
  - Large sub-study: visual 80–180 mm, direction=expand
  - Physical device range: 60–80 mm (the gap between sub-studies)
"""

import os
import glob
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit
from scipy import stats
import warnings
warnings.filterwarnings("ignore")

# ── Constants ─────────────────────────────────────────────────────────────────
VERIDICAL_MM = 70    # midpoint of device physical range (60–80 mm)
P_THRESH     = 0.50  # acceptance-range threshold

SCENARIOS = ["one-hand", "two-hand"]

HERE       = os.path.dirname(__file__)
SMALL_DIR  = os.path.join(HERE, "..", "study3_small")
LARGE_DIR  = HERE


# =============================================================================
# 1. LOAD DATA
# =============================================================================

def load_sub_study(base_dir, label):
    pattern = os.path.join(base_dir, "p_sheets", "p*", "p*_conditions.csv")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No CSVs found in {base_dir}")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["sub_study"] = label
    print(f"  [{label}]  {len(files)} participants, {len(df)} trials")
    return df


def load_all(small_dir=SMALL_DIR, large_dir=LARGE_DIR):
    print("Loading data...")
    small = load_sub_study(small_dir, "small")
    large = load_sub_study(large_dir, "large")
    data = pd.concat([small, large], ignore_index=True)
    print(f"  Combined: {len(data)} trials\n")
    return data


def prepare_data(data):
    data = data.copy()
    data["pid"]        = data["pid"].astype(str)
    data["visualSize"] = data["visualSize"].astype(float)
    data["scenario"]   = data["scenario"].astype(str)
    n_miss = data["congruency"].isna().sum()
    if n_miss:
        print(f"  Dropping {n_miss} rows with missing congruency")
        data = data.dropna(subset=["congruency"])
    data["congruency"] = data["congruency"].astype(int)
    return data


# =============================================================================
# 2. DESCRIPTIVE STATS
# =============================================================================

def descriptive_stats(data):
    print("=" * 60)
    print("DESCRIPTIVE STATISTICS")
    print("=" * 60)
    print(f"Participants : {data['pid'].nunique()}")
    print(f"Sub-studies  : {sorted(data['sub_study'].unique())}")
    print(f"Scenarios    : {sorted(data['scenario'].unique())}")
    print(f"Visual sizes : {sorted(data['visualSize'].unique().astype(int).tolist())}")
    print(f"Trials per sub-study:")
    for ss in ["small", "large"]:
        sub = data[data["sub_study"] == ss]
        print(f"  {ss}: {len(sub)} trials  ({sub['pid'].nunique()} participants)")

    print(f"\nOverall P(congruency): {data['congruency'].mean():.3f}")
    for sc in SCENARIOS:
        sub = data[data["scenario"] == sc]
        print(f"  {sc}: {sub['congruency'].mean():.3f}  (n={len(sub)})")

    print("\nP(congruency) by sub-study × scenario × visual size:")
    tbl = (data.groupby(["sub_study", "scenario", "visualSize"])["congruency"]
               .mean().round(3))
    print(tbl.to_string())

    print("\nResponse time (IQR-filtered):")
    for sc in SCENARIOS:
        t = data[data["scenario"] == sc]["time"].dropna()
        q1, q3 = t.quantile(0.25), t.quantile(0.75)
        iqr = q3 - q1
        tf = t[(t >= q1 - 1.5*iqr) & (t <= q3 + 1.5*iqr)]
        print(f"  {sc}: mean={tf.mean():.3f}s  SD={tf.std():.3f}s  n={len(tf)}")


# =============================================================================
# 3. PSYCHOMETRIC CURVE FITTING
# =============================================================================

def bell_curve(x, pse, width, peak):
    return peak * np.exp(-((x - pse)**2) / (2 * width**2))


def fit_psychometric_curves(data):
    """Group-level Gaussian fit per scenario using combined small+large data."""
    print("\n" + "="*60)
    print("GROUP-LEVEL PSYCHOMETRIC CURVES (combined small + large)")
    print("="*60)

    results = {}
    for sc in SCENARIOS:
        sub = (data[data["scenario"] == sc]
               .groupby("visualSize")["congruency"]
               .mean().reset_index().sort_values("visualSize"))
        x = sub["visualSize"].values
        y = sub["congruency"].values

        # Initial guess: peak near max-P point
        mid = x[np.argmax(y)]
        try:
            popt, pcov = curve_fit(
                bell_curve, x, y,
                p0=[mid, 40.0, float(y.max())],
                bounds=([x.min(), 1.0, 0.0], [x.max(), x.max()-x.min(), 1.0]),
                maxfev=10000
            )
            pse, width, peak = popt
            perr = np.sqrt(np.diag(pcov))

            x_fine = np.linspace(x.min() - 5, x.max() + 5, 8000)
            y_fine = bell_curve(x_fine, pse, width, peak)

            def tc(thresh):
                ab = x_fine[y_fine >= thresh]
                return (float(ab[0]) if len(ab) else np.nan,
                        float(ab[-1]) if len(ab) else np.nan)

            l50, u50 = tc(P_THRESH)
            l70, u70 = tc(0.70)
            l75, u75 = tc(0.75)

            results[sc] = dict(pse=pse, width=width, peak=peak,
                               pse_se=perr[0],
                               lower_50=l50, upper_50=u50,
                               lower_70=l70, upper_70=u70,
                               lower_75=l75, upper_75=u75,
                               x=x, y=y,
                               x_fine=x_fine, y_fine=y_fine)
            print(f"  {sc}: PSE={pse:.1f}mm  width={width:.1f}  peak={peak:.3f}"
                  f"  50%-zone=[{l50:.1f}, {u50:.1f}]")
        except RuntimeError as e:
            print(f"  {sc}: fit failed — {e}")
            results[sc] = None

    return results


def fit_psychometric_curves_split(data):
    """Also fit separately per sub-study × scenario for comparison."""
    print("\n" + "="*60)
    print("GROUP-LEVEL CURVES — per sub-study (for reference)")
    print("="*60)
    results = {}
    for ss in ["small", "large"]:
        for sc in SCENARIOS:
            sub = (data[(data["sub_study"] == ss) & (data["scenario"] == sc)]
                   .groupby("visualSize")["congruency"]
                   .mean().reset_index().sort_values("visualSize"))
            x, y = sub["visualSize"].values, sub["congruency"].values
            mid = x[np.argmax(y)]
            try:
                popt, _ = curve_fit(
                    bell_curve, x, y,
                    p0=[mid, 15.0, float(y.max())],
                    bounds=([x.min(), 1.0, 0.0], [x.max(), x.max()-x.min(), 1.0]),
                    maxfev=8000)
                pse, width, peak = popt
                results[(ss, sc)] = dict(pse=pse, width=width, peak=peak, x=x, y=y)
                print(f"  {ss} × {sc}: PSE={pse:.1f}mm  width={width:.1f}  peak={peak:.3f}")
            except RuntimeError as e:
                print(f"  {ss} × {sc}: fit failed — {e}")
                results[(ss, sc)] = None
    return results


# =============================================================================
# 4. INDIVIDUAL PSE FITTING
# =============================================================================

def fit_individual_pses(data):
    rows = []
    for pid in sorted(data["pid"].unique(), key=int):
        for sc in SCENARIOS:
            sub = (data[(data["pid"] == pid) & (data["scenario"] == sc)]
                   .groupby("visualSize")["congruency"]
                   .mean().reset_index().sort_values("visualSize"))
            if len(sub) < 4:
                continue
            x, y = sub["visualSize"].values, sub["congruency"].values
            mid = x[np.argmax(y)]
            try:
                popt, _ = curve_fit(
                    bell_curve, x, y,
                    p0=[mid, 40.0, float(y.max())],
                    bounds=([x.min(), 1.0, 0.0], [x.max(), x.max()-x.min(), 1.0]),
                    maxfev=8000)
                pse, width, peak = popt
                if x.min() < pse < x.max():
                    rows.append({"pid": pid, "scenario": sc,
                                 "PSE": pse, "width": width, "peak": peak})
                else:
                    print(f"  pid={pid} {sc}: PSE={pse:.1f} outside range — skipped")
            except RuntimeError:
                print(f"  pid={pid} {sc}: fit failed")
    return pd.DataFrame(rows)


def summarise_individual_pses(ind_df):
    if ind_df.empty:
        print("  No individual PSEs to summarise.")
        return pd.DataFrame()

    n_tests  = len(SCENARIOS)
    alpha_b  = 0.05 / n_tests

    print("\n" + "="*60)
    print(f"INDIVIDUAL PSE ANALYSIS  (vs veridical = {VERIDICAL_MM}mm)")
    print("="*60)
    print(f"  Bonferroni threshold: p < {alpha_b:.4f}  (0.05 / {n_tests})\n")

    rows = []
    for sc in SCENARIOS:
        pses = ind_df[ind_df["scenario"] == sc]["PSE"].dropna()
        n = len(pses)
        if n < 2:
            print(f"  {sc}: too few fits (n={n})")
            continue
        mean, std = pses.mean(), pses.std(ddof=1)
        se = std / np.sqrt(n)
        t, p = stats.ttest_1samp(pses, popmean=VERIDICAL_MM)
        d = (mean - VERIDICAL_MM) / std
        sig = "*" if p < alpha_b else ("†" if p < 0.05 else "")
        rows.append(dict(scenario=sc, n=n, PSE_mean=mean, PSE_std=std, PSE_se=se,
                         bias_mm=mean - VERIDICAL_MM, t=t, p=p,
                         p_bonf=min(p * n_tests, 1.0), cohen_d=d, sig=sig))

    df = pd.DataFrame(rows)
    print(df[["scenario","n","PSE_mean","PSE_std","PSE_se",
              "bias_mm","t","p","p_bonf","cohen_d","sig"]].to_string(index=False))

    # Paired t-test: one-hand vs two-hand
    oh = ind_df[ind_df["scenario"] == "one-hand"][["pid","PSE"]].rename(columns={"PSE":"PSE_oh"})
    th = ind_df[ind_df["scenario"] == "two-hand"][["pid","PSE"]].rename(columns={"PSE":"PSE_th"})
    merged = pd.merge(oh, th, on="pid")
    if len(merged) >= 3:
        diff = merged["PSE_oh"] - merged["PSE_th"]
        t_p, p_p = stats.ttest_rel(merged["PSE_oh"], merged["PSE_th"])
        d_p = diff.mean() / diff.std(ddof=1)
        print(f"\n  Paired t-test (one-hand vs two-hand):  n={len(merged)}")
        print(f"    mean diff = {diff.mean():.1f}mm  SD = {diff.std():.1f}mm")
        print(f"    t = {t_p:.3f}  p = {p_p:.4f}{'  *' if p_p < 0.05 else ''}  d = {d_p:.3f}")

    return df


# =============================================================================
# 5. TIME ANALYSIS
# =============================================================================

def time_analysis(data):
    print("\n" + "="*60)
    print("RESPONSE TIME ANALYSIS")
    print("="*60)
    for sc in SCENARIOS:
        sub = data[data["scenario"] == sc].copy()
        t = sub["time"].dropna()
        q1, q3 = t.quantile(0.25), t.quantile(0.75)
        iqr = q3 - q1
        sub_f = sub[(sub["time"] >= q1 - 1.5*iqr) & (sub["time"] <= q3 + 1.5*iqr)]
        print(f"\n  {sc}  (n={len(sub_f)}):")
        print("  " + sub_f.groupby("visualSize")["time"].mean().round(3).to_string().replace("\n","\n  "))

    oh_rt = data[data["scenario"]=="one-hand"].groupby("pid")["time"].median()
    th_rt = data[data["scenario"]=="two-hand"].groupby("pid")["time"].median()
    common = oh_rt.index.intersection(th_rt.index)
    if len(common) >= 3:
        t_rt, p_rt = stats.ttest_rel(oh_rt[common], th_rt[common])
        print(f"\n  Paired t-test (median RT):  t={t_rt:.3f}  p={p_rt:.4f}"
              f"{'  *' if p_rt < 0.05 else ''}")
        print(f"    one-hand={oh_rt.mean():.3f}s  two-hand={th_rt.mean():.3f}s")


# =============================================================================
# 6. HAND DISTANCE ANALYSIS (two-hand only)
# =============================================================================

def distance_analysis(data):
    th = data[(data["scenario"] == "two-hand")].copy()
    th = th.dropna(subset=["distance"])
    th["distance_mm"] = th["distance"] * 1000

    print("\n" + "="*60)
    print("HAND DISTANCE ANALYSIS (two-hand only)")
    print("="*60)
    print(f"  Trials with distance data: {len(th)} of {(data['scenario']=='two-hand').sum()}")
    print(f"  Overall mean: {th['distance_mm'].mean():.1f} ± {th['distance_mm'].std():.1f} mm\n")

    # Distance by sub-study to highlight the flat/scaling difference
    for ss in ["small", "large"]:
        sub = th[th["sub_study"] == ss]
        print(f"  [{ss}] mean={sub['distance_mm'].mean():.1f}mm  SD={sub['distance_mm'].std():.1f}mm  n={len(sub)}")

    # Overall correlation: distance ~ visual size
    r_all, p_all = stats.pearsonr(th["visualSize"], th["distance_mm"])
    print(f"\n  Pearson r(visualSize, distance_mm) [combined]: r={r_all:.3f}  p={p_all:.4f}{'  *' if p_all < 0.05 else ''}")

    # Per sub-study
    for ss, label in [("large", "large only (80–180mm)")]:
        sub = th[th["sub_study"] == ss]
        r_, p_ = stats.pearsonr(sub["visualSize"], sub["distance_mm"])
        slope, intercept, *_ = stats.linregress(sub["visualSize"], sub["distance_mm"])
        print(f"  Pearson r [{label}]: r={r_:.3f}  p={p_:.4f}{'  *' if p_ < 0.05 else ''}"
              f"  slope={slope:.2f} mm/mm")

    # Per-participant slopes (large sub-study where scaling is present)
    large_th = th[th["sub_study"] == "large"]
    print(f"\n  Per-participant slopes (large sub-study, distance_mm ~ visualSize):")
    slopes = []
    for pid in sorted(large_th["pid"].unique(), key=int):
        sub = large_th[large_th["pid"] == pid]
        if len(sub) < 4:
            continue
        s, ic, r_, p_, _ = stats.linregress(sub["visualSize"], sub["distance_mm"])
        slopes.append(s)
        print(f"    pid={pid}  slope={s:.3f} mm/mm  r={r_:.3f}  p={p_:.4f}{'  *' if p_ < 0.05 else ''}")

    slopes = np.array(slopes)
    t_s, p_s = stats.ttest_1samp(slopes, popmean=0)
    d_s = slopes.mean() / slopes.std(ddof=1)
    print(f"\n  One-sample t-test (slopes vs 0):  n={len(slopes)}")
    print(f"    mean slope = {slopes.mean():.3f} ± {slopes.std():.3f} mm/mm")
    print(f"    t = {t_s:.3f}  p = {p_s:.4f}{'  *' if p_s < 0.05 else ''}  d = {d_s:.3f}")

    return th


def plot_distance(th_df, save_path):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # Left: distance by visual size (mean ± SEM), split by sub-study
    ax = axes[0]
    for ss, col, label in [("small", "#9ecae1", "Small (40–60mm, shrink)"),
                            ("large", "#eb6834", "Large (80–180mm, expand)")]:
        sub = th_df[th_df["sub_study"] == ss]
        by_size = sub.groupby("visualSize")["distance_mm"].agg(["mean", "sem"])
        ax.plot(by_size.index, by_size["mean"], "o-", color=col, lw=2, label=label)
        ax.fill_between(by_size.index,
                        by_size["mean"] - by_size["sem"],
                        by_size["mean"] + by_size["sem"],
                        alpha=0.18, color=col)
    ax.axvspan(60, 80, alpha=0.07, color="gray", label="Device range (60–80mm)")
    ax.set_xlabel("Visual size (mm)")
    ax.set_ylabel("Hand distance (mm)")
    ax.set_title("Hand distance by visual size (two-hand)")
    ax.legend(fontsize=9); ax.grid(True, alpha=0.2)

    # Right: per-participant regression lines (large sub-study)
    ax = axes[1]
    large = th_df[th_df["sub_study"] == "large"]
    for pid in sorted(large["pid"].unique(), key=int):
        sub = large[large["pid"] == pid]
        if len(sub) < 4:
            continue
        s, ic, *_ = stats.linregress(sub["visualSize"], sub["distance_mm"])
        x_r = np.array([80, 180])
        ax.plot(x_r, s * x_r + ic, lw=1, alpha=0.45, color="#eb6834")
    by_sz = large.groupby("visualSize")["distance_mm"].mean()
    ax.plot(by_sz.index, by_sz.values, "o-", color="#c0392b", lw=2.5, label="Group mean")
    ax.set_xlabel("Visual size (mm)")
    ax.set_ylabel("Hand distance (mm)")
    ax.set_title("Per-participant distance scaling (large sub-study)")
    ax.legend(fontsize=9); ax.grid(True, alpha=0.2)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


# =============================================================================
# 7. PLOTTING
# =============================================================================

COLORS = {"one-hand": "#2a78d6", "two-hand": "#eb6834"}


def plot_combined_curves(curve_results, save_path):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)

    for ax, sc in zip(axes, SCENARIOS):
        r = curve_results.get(sc)
        if r is None:
            ax.set_title(f"{sc} — fit failed"); continue
        col = COLORS[sc]

        # Shade the device physical gap
        ax.axvspan(60, 80, alpha=0.07, color="gray", label="Device range (60–80mm)")

        ax.scatter(r["x"], r["y"], color=col, s=55, zorder=5, label="Observed")
        ax.plot(r["x_fine"], r["y_fine"], color=col, lw=2, label="Gaussian fit")
        ax.axvline(r["pse"], color=col, lw=1.5, ls="--", alpha=0.8,
                   label=f"PSE = {r['pse']:.1f}mm")
        ax.axvline(VERIDICAL_MM, color="gray", lw=1, ls=":", alpha=0.7,
                   label=f"Veridical ({VERIDICAL_MM}mm)")

        if not np.isnan(r["lower_50"]):
            ax.axvspan(r["lower_50"], r["upper_50"], alpha=0.10, color=col)
        ax.axhline(P_THRESH, color="gray", lw=0.8, ls=":", alpha=0.5)
        ax.set_xlabel("Visual size (mm)")
        ax.set_title(sc, fontsize=12)
        ax.set_ylim(-0.05, 1.05)
        ax.legend(fontsize=8, loc="upper right")
        ax.grid(True, alpha=0.2)

    axes[0].set_ylabel("P(congruent)")
    fig.suptitle("Study 3 — combined psychometric curves (small + large)", fontsize=13, y=1.01)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_split_curves(split_results, save_path):
    """2×2 grid: rows=sub-study, cols=scenario."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharey=True)
    titles = {"small": "Small (40–60mm, shrink)", "large": "Large (80–180mm, expand)"}

    for row, ss in enumerate(["small", "large"]):
        for col_i, sc in enumerate(SCENARIOS):
            ax = axes[row][col_i]
            r = split_results.get((ss, sc))
            color = COLORS[sc]

            if r is not None:
                ax.scatter(r["x"], r["y"], color=color, s=50, zorder=5)
                x_fine = np.linspace(r["x"].min()-2, r["x"].max()+2, 2000)
                y_fine = bell_curve(x_fine, r["pse"], r["width"], r["peak"])
                ax.plot(x_fine, y_fine, color=color, lw=2)
                ax.axvline(r["pse"], color=color, lw=1.5, ls="--", alpha=0.75,
                           label=f"PSE={r['pse']:.1f}mm")
            ax.axhline(P_THRESH, color="gray", lw=0.8, ls=":", alpha=0.5)
            ax.grid(True, alpha=0.2)
            ax.set_ylim(-0.05, 1.05)
            ax.legend(fontsize=9)
            if col_i == 0:
                ax.set_ylabel(f"{titles[ss]}\nP(congruent)")
            ax.set_title(sc if row == 0 else "")
            if row == 1:
                ax.set_xlabel("Visual size (mm)")

    fig.suptitle("Study 3 — individual sub-study curves", fontsize=13)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_pse_summary(ind_summary_df, save_path):
    if ind_summary_df.empty:
        return
    fig, ax = plt.subplots(figsize=(5, 5))
    for i, row in ind_summary_df.iterrows():
        col = COLORS.get(row["scenario"], "black")
        ax.errorbar(i, row["PSE_mean"], yerr=row["PSE_std"],
                    fmt="o", color=col, capsize=6, ms=9, lw=2, label=row["scenario"])
        ax.text(i, row["PSE_mean"] + row["PSE_std"] + 1.5,
                f"{row['PSE_mean']:.1f}mm", ha="center", fontsize=9)
    ax.axhspan(60, 80, alpha=0.08, color="gray", label="Device range")
    ax.axhline(VERIDICAL_MM, color="gray", lw=1.5, ls="--", label=f"Veridical ({VERIDICAL_MM}mm)")
    ax.set_xticks(range(len(ind_summary_df)))
    ax.set_xticklabels(ind_summary_df["scenario"])
    ax.set_ylabel("PSE (mm)")
    ax.set_title("Individual PSE by scenario (mean ± SD)")
    ax.legend(fontsize=9); ax.grid(True, alpha=0.2)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_individual_pses(ind_df, save_path):
    if ind_df.empty:
        return
    fig, ax = plt.subplots(figsize=(6, 5))
    rng = np.random.default_rng(42)
    for i, sc in enumerate(SCENARIOS):
        pses = ind_df[ind_df["scenario"] == sc]["PSE"].values
        jitter = rng.uniform(-0.12, 0.12, len(pses))
        ax.scatter([i + j for j in jitter], pses, alpha=0.55,
                   color=COLORS[sc], s=45, zorder=3)
        ax.plot(i, np.mean(pses), "D", color=COLORS[sc], ms=11, zorder=5,
                markeredgecolor="white", markeredgewidth=1)
    ax.axhspan(60, 80, alpha=0.08, color="gray", label="Device range (60–80mm)")
    ax.axhline(VERIDICAL_MM, color="gray", lw=1.5, ls="--",
               label=f"Veridical ({VERIDICAL_MM}mm)")
    ax.set_xticks(range(len(SCENARIOS)))
    ax.set_xticklabels(SCENARIOS)
    ax.set_ylabel("Individual PSE (mm)")
    ax.set_title("Individual PSEs (diamond = mean)")
    ax.legend(fontsize=9); ax.grid(True, alpha=0.2)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_time_summary(data, save_path):
    fig, ax = plt.subplots(figsize=(10, 4))
    for sc in SCENARIOS:
        sub = data[data["scenario"] == sc].copy()
        t = sub["time"].dropna()
        q1, q3 = t.quantile(0.25), t.quantile(0.75)
        iqr = q3 - q1
        sub_f = sub[(sub["time"] >= q1 - 1.5*iqr) & (sub["time"] <= q3 + 1.5*iqr)]
        by_size = sub_f.groupby("visualSize")["time"].agg(["mean","sem"])
        ax.plot(by_size.index, by_size["mean"], "o-", color=COLORS[sc], lw=2, label=sc)
        ax.fill_between(by_size.index,
                        by_size["mean"] - by_size["sem"],
                        by_size["mean"] + by_size["sem"],
                        alpha=0.15, color=COLORS[sc])
    ax.axvspan(60, 80, alpha=0.07, color="gray", label="Device range")
    ax.set_xlabel("Visual size (mm)")
    ax.set_ylabel("Response time (s)")
    ax.set_title("Response time by visual size (mean ± SEM)")
    ax.legend(); ax.grid(True, alpha=0.2)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


# =============================================================================
# 7. MAIN
# =============================================================================

if __name__ == "__main__":
    data = load_all()
    data = prepare_data(data)

    descriptive_stats(data)

    curve_results  = fit_psychometric_curves(data)
    split_results  = fit_psychometric_curves_split(data)

    print("\nFitting individual PSEs (combined data)...")
    ind_pse_df     = fit_individual_pses(data)
    ind_summary_df = summarise_individual_pses(ind_pse_df)

    time_analysis(data)
    th_df = distance_analysis(data)

    print("\nGenerating plots...")
    plot_combined_curves(curve_results,  os.path.join(LARGE_DIR, "psychometric_curves.png"))
    plot_split_curves(split_results,     os.path.join(LARGE_DIR, "psychometric_curves_split.png"))
    plot_pse_summary(ind_summary_df,     os.path.join(LARGE_DIR, "pse_summary.png"))
    plot_individual_pses(ind_pse_df,     os.path.join(LARGE_DIR, "individual_pses.png"))
    plot_time_summary(data,              os.path.join(LARGE_DIR, "time_summary.png"))
    plot_distance(th_df,                 os.path.join(LARGE_DIR, "distance_summary.png"))

    if not ind_pse_df.empty:
        ind_pse_df.to_csv(os.path.join(LARGE_DIR, "individual_pses.csv"), index=False)
    if not ind_summary_df.empty:
        ind_summary_df.to_csv(os.path.join(LARGE_DIR, "individual_pse_summary.csv"), index=False)

    print("\nDone. Output files in study3_large/:")
    print("  psychometric_curves.png        — combined Gaussian fits per scenario")
    print("  psychometric_curves_split.png  — small/large sub-study fits separately")
    print("  pse_summary.png                — individual PSE means ± SD")
    print("  individual_pses.png            — per-participant PSE scatter")
    print("  time_summary.png               — RT across full visual size range")
    print("  individual_pses.csv / individual_pse_summary.csv")
