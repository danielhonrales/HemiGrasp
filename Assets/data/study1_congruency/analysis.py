"""
Psychophysics analysis: physical size x visual multiplier matching study
- 12 participants, within-subject
- Binary response: congruent (1=yes match, 0=no match)
- GLMM with random effects per participant
"""

import os
import glob
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.cm as cm
from scipy.optimize import curve_fit
from scipy import stats
import warnings
warnings.filterwarnings("ignore")

# ── Optional: statsmodels for GLMM ──────────────────────────────────────────
try:
    import statsmodels.formula.api as smf
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False
    print("statsmodels not found. Install with: pip install statsmodels")

# ── Optional: pymer4 (wraps R's lme4) ────────────────────────────────────────
try:
    from pymer4.models import Lmer
    HAS_PYMER4 = True
except ImportError:
    HAS_PYMER4 = False


# =============================================================================
# 1. LOAD DATA
# =============================================================================

def load_all_participants(base_dir="p_sheets"):
    pattern = os.path.join(base_dir, "p*", "p*_conditions.csv")
    files = sorted(glob.glob(pattern))

    if not files:
        raise FileNotFoundError(
            f"No files found matching {pattern}\n"
            "Check that base_dir points to your p_sheets folder."
        )

    dfs = []
    for f in files:
        df = pd.read_csv(f)
        dfs.append(df)
        print(f"  Loaded {f}  ({len(df)} trials)")

    data = pd.concat(dfs, ignore_index=True)
    print(f"\nTotal trials loaded: {len(data)}")
    return data


def prepare_data(data):
    data = data.copy()

    data["pid"]          = data["pid"].astype(str)
    data["physicalSize"] = data["physicalSize"].astype(float)
    data["visualSize"]   = data["visualSize"].astype(float)

    nan_counts = data.groupby("pid")["congruent"].apply(lambda s: s.isna().sum())
    excluded_pids = nan_counts[nan_counts > 0.5 * data.groupby("pid").size().max()].index
    if len(excluded_pids) > 0:
        print(f"Excluding participants with mostly missing 'congruent' data: {list(excluded_pids)}")
        data = data[~data["pid"].isin(excluded_pids)]

    n_missing = data["congruent"].isna().sum()
    if n_missing > 0:
        print(f"Dropping {n_missing} row(s) with missing 'congruent' values")
        data = data.dropna(subset=["congruent"])

    data["congruent"]    = data["congruent"].astype(int)
    data["log_ratio"]    = np.log(data["visualSize"] / 100.0)
    data["visual_c"]     = (data["visualSize"]  - data["visualSize"].mean())  / data["visualSize"].std()
    data["physical_c"]   = (data["physicalSize"] - data["physicalSize"].mean()) / data["physicalSize"].std()
    data["physicalSize_cat"] = pd.Categorical(
        data["physicalSize"],
        categories=sorted(data["physicalSize"].unique()),
        ordered=True
    )
    return data


# =============================================================================
# 2. DESCRIPTIVE STATS
# =============================================================================

def descriptive_stats(data):
    print("\n" + "="*60)
    print("DESCRIPTIVE STATISTICS")
    print("="*60)
    print(f"Participants : {data['pid'].nunique()}")
    print(f"Physical sizes: {sorted(data['physicalSize'].unique())}")
    print(f"Visual sizes  : {sorted(data['visualSize'].unique())}")
    print(f"Trials per participant: {data.groupby('pid').size().values}")
    print(f"Overall 'yes' rate: {data['congruent'].mean():.3f}")

    cell_rates = (
        data.groupby(["physicalSize", "visualSize"])["congruent"]
        .agg(["mean", "count"])
        .rename(columns={"mean": "p_yes", "count": "n"})
        .reset_index()
    )
    print("\nResponse rates (first 10 rows):")
    print(cell_rates.head(10).to_string(index=False))
    return cell_rates


# =============================================================================
# 3. PSYCHOMETRIC CURVE FITTING (per physical size, group-level)
# =============================================================================

def bell_curve(x, pse, width, peak):
    return peak * np.exp(-((x - pse) ** 2) / (2 * width ** 2))


def fit_psychometric_curves(data):
    cell = (
        data.groupby(["physicalSize", "visualSize"])["congruent"]
        .mean()
        .reset_index()
    )

    results = {}
    phys_sizes = sorted(cell["physicalSize"].unique())

    for ps in phys_sizes:
        sub = cell[cell["physicalSize"] == ps].sort_values("visualSize")
        x = sub["visualSize"].values
        y = sub["congruent"].values

        try:
            p0 = [100.0, 30.0, y.max()]
            bounds = ([x.min(), 1.0, 0.0], [x.max(), 200.0, 1.0])
            popt, pcov = curve_fit(bell_curve, x, y, p0=p0, bounds=bounds, maxfev=5000)
            pse, width, peak = popt
            perr = np.sqrt(np.diag(pcov))

            x_fine = np.linspace(x.min(), x.max(), 10000)
            y_fine = bell_curve(x_fine, pse, width, peak)

            def threshold_crossing(thresh):
                above = x_fine[y_fine >= thresh]
                return (above[0] if len(above) > 0 else np.nan,
                        above[-1] if len(above) > 0 else np.nan)

            l50, u50 = threshold_crossing(0.50)
            l70, u70 = threshold_crossing(0.70)
            l75, u75 = threshold_crossing(0.75)

            results[ps] = {
                "pse": pse, "width": width, "peak": peak,
                "pse_se": perr[0], "width_se": perr[1], "peak_se": perr[2],
                "lower_50": l50, "upper_50": u50,
                "lower_70": l70, "upper_70": u70,
                "lower_75": l75, "upper_75": u75,
                "width_70": u70 - l70,
                "width_75": u75 - l75,
                "bias": pse - 100.0,
                "x": x, "y": y,
                "x_fine": x_fine, "y_fine": y_fine,
            }
            print(f"  phys={ps:5.0f}  PSE={pse:6.1f}  width={width:5.1f}  peak={peak:4.2f}"
                  f"  bias={pse-100:+.1f}  70%-zone=[{l70:.1f}, {u70:.1f}]")

        except RuntimeError as e:
            print(f"  phys={ps}: curve fit failed - {e}")
            results[ps] = None

    return results


def summarise_pse(curve_results):
    rows = []
    for ps, r in curve_results.items():
        if r is None:
            continue
        rows.append({
            "physicalSize": ps,
            "PSE": r["pse"],
            "PSE_SE": r["pse_se"],
            "bias": r["bias"],
            "width_50": r["upper_50"] - r["lower_50"],
            "lower_50": r["lower_50"],
            "upper_50": r["upper_50"],
        })
    df = pd.DataFrame(rows)
    print("\nPSE Summary (veridical = 100):")
    print(df.to_string(index=False))
    return df


# =============================================================================
# 4. PSE LINEAR REGRESSION (does PSE scale with physical size?)
# =============================================================================

def pse_linear_regression(pse_df):
    """
    Tests whether PSE increases linearly with physical size.
    Two questions:
      1. Is the slope significant? (does PSE change with physical size at all?)
      2. Does the slope differ from 0? (is there systematic bias that grows?)
    Uses the 6 group-level PSE values from curve fitting.
    Also runs on individual PSEs if available.
    """
    print("\n" + "="*60)
    print("PSE LINEAR REGRESSION (PSE ~ physicalSize)")
    print("="*60)

    x = pse_df["physicalSize"].values
    y = pse_df["PSE"].values

    slope, intercept, r, p, se = stats.linregress(x, y)

    print(f"  Slope     : {slope:.4f}  (SE={se:.4f})")
    print(f"  Intercept : {intercept:.3f}")
    print(f"  R^2        : {r**2:.4f}")
    print(f"  r         : {r:.4f}")
    print(f"  p-value   : {p:.4f}{'*' if p < 0.05 else ''}")
    print()

    if p < 0.05:
        print(f"  -> Significant: PSE increases by {slope:.2f} units per unit of physical size.")
    else:
        print(f"  -> Not significant: no reliable linear trend of PSE with physical size.")

    # Is slope > 0 one-tailed? (directional hypothesis: larger physical = higher PSE)
    p_one_tailed = p / 2 if slope > 0 else 1 - p / 2
    print(f"  One-tailed p (slope > 0): {p_one_tailed:.4f}{'*' if p_one_tailed < 0.05 else ''}")

    return {"slope": slope, "intercept": intercept, "r": r, "r2": r**2,
            "p": p, "se": se, "p_one_tailed": p_one_tailed}


def pse_regression_individual(ind_pse_df):
    """
    Same regression but using individual PSEs — one data point per
    participant x physical size. More statistical power than 6 group means,
    and lets you account for participant as a random effect.
    """
    if ind_pse_df.empty:
        return

    print("\n" + "="*60)
    print("PSE LINEAR REGRESSION - individual level")
    print("="*60)

    # Simple OLS across all individual PSEs
    x = ind_pse_df["physicalSize"].values
    y = ind_pse_df["PSE"].values
    slope, intercept, r, p, se = stats.linregress(x, y)
    print(f"  OLS (ignoring participant structure)")
    print(f"  Slope={slope:.4f}  R^2={r**2:.4f}  p={p:.4f}{'*' if p < 0.05 else ''}")

    # Per-participant slopes — are they consistently positive?
    print(f"\n  Per-participant slopes:")
    slopes = []
    for pid in sorted(ind_pse_df["pid"].unique()):
        sub = ind_pse_df[ind_pse_df["pid"] == pid]
        if len(sub) < 3:
            continue
        s, ic, r_, p_, se_ = stats.linregress(sub["physicalSize"], sub["PSE"])
        slopes.append(s)
        print(f"    pid={pid}  slope={s:.3f}  p={p_:.3f}{'*' if p_ < 0.05 else ''}")

    slopes = np.array(slopes)
    t, p_group = stats.ttest_1samp(slopes, popmean=0)
    print(f"\n  One-sample t-test: are individual slopes different from 0?")
    print(f"  Mean slope={slopes.mean():.4f} +/- {slopes.std():.4f}")
    print(f"  t={t:.3f}  p={p_group:.4f}{'*' if p_group < 0.05 else ''}")
    print(f"  -> {'Slopes are consistently > 0: PSE grows with physical size.' if p_group < 0.05 and slopes.mean() > 0 else 'No consistent slope across participants.'}")


def _aic_ols(y, y_hat, k):
    """AIC for an OLS fit with k mean parameters (+1 for residual variance)."""
    n = len(y)
    rss = np.sum((y - y_hat) ** 2)
    return n * np.log(rss / n) + 2 * (k + 1)


def pse_log_regression(pse_df, lin_result=None):
    """
    Logarithmic model: PSE = a + b * ln(physicalSize).
    Uses the 6 group-level PSEs. Compared against the linear fit via R^2 and AIC
    (same number of parameters, so the comparison is fair).
    """
    print("\n" + "="*60)
    print("PSE LOGARITHMIC REGRESSION (PSE ~ a + b*ln(physicalSize))")
    print("="*60)

    x = pse_df["physicalSize"].values
    y = pse_df["PSE"].values
    lx = np.log(x)

    slope, intercept, r, p, se = stats.linregress(lx, y)
    aic = _aic_ols(y, intercept + slope * lx, 2)

    print(f"  b (per ln unit): {slope:.4f}  (SE={se:.4f})")
    print(f"  a (intercept)  : {intercept:.3f}")
    print(f"  R^2            : {r**2:.4f}")
    print(f"  p-value        : {p:.4f}{'*' if p < 0.05 else ''}")
    print(f"  AIC            : {aic:.2f}")

    if lin_result is not None:
        aic_lin = _aic_ols(y, lin_result["slope"] * x + lin_result["intercept"], 2)
        d = aic - aic_lin
        print(f"\n  Linear R^2={lin_result['r2']:.4f}  AIC={aic_lin:.2f}")
        print(f"  dAIC (log - linear) = {d:+.2f}  -> {'linear' if d > 0 else 'logarithmic'} fits better"
              f"{' (|dAIC| < 2: essentially equivalent)' if abs(d) < 2 else ''}")

    return {"slope": slope, "intercept": intercept, "r": r, "r2": r**2,
            "p": p, "se": se, "aic": aic}


def pse_log_regression_individual(ind_pse_df):
    """
    Log model on individual PSEs, compared to the linear model on the same data
    (pooled OLS + per-participant fits on ln(physicalSize)).
    """
    if ind_pse_df.empty:
        return None

    print("\n" + "="*60)
    print("PSE LOGARITHMIC REGRESSION - individual level")
    print("="*60)

    x = ind_pse_df["physicalSize"].values
    y = ind_pse_df["PSE"].values
    lx = np.log(x)

    s_log, i_log, r_log, p_log, _ = stats.linregress(lx, y)
    s_lin, i_lin, r_lin, p_lin, _ = stats.linregress(x, y)
    aic_log = _aic_ols(y, i_log + s_log * lx, 2)
    aic_lin = _aic_ols(y, i_lin + s_lin * x, 2)

    print(f"  OLS (ignoring participant structure)")
    print(f"  Log   : b={s_log:.4f}  R^2={r_log**2:.4f}  p={p_log:.4g}  AIC={aic_log:.2f}")
    print(f"  Linear: slope={s_lin:.4f}  R^2={r_lin**2:.4f}  p={p_lin:.4g}  AIC={aic_lin:.2f}")
    d = aic_log - aic_lin
    print(f"  dAIC (log - linear) = {d:+.2f}  -> {'linear' if d > 0 else 'logarithmic'} fits better"
          f"{' (|dAIC| < 2: essentially equivalent)' if abs(d) < 2 else ''}")

    print(f"\n  Per-participant fits (R^2 log vs linear):")
    log_slopes, n_log_better = [], 0
    for pid in sorted(ind_pse_df["pid"].unique()):
        sub = ind_pse_df[ind_pse_df["pid"] == pid]
        if len(sub) < 3:
            continue
        sl, _, rl, _, _ = stats.linregress(np.log(sub["physicalSize"]), sub["PSE"])
        _, _, rn, _, _ = stats.linregress(sub["physicalSize"], sub["PSE"])
        log_slopes.append(sl)
        n_log_better += int(rl**2 > rn**2)
        print(f"    pid={pid}  b={sl:7.3f}  R^2 log={rl**2:.3f}  lin={rn**2:.3f}"
              f"  {'<- log' if rl**2 > rn**2 else ''}")

    log_slopes = np.array(log_slopes)
    t, p_group = stats.ttest_1samp(log_slopes, popmean=0)
    print(f"\n  Log fits better for {n_log_better}/{len(log_slopes)} participants")
    print(f"  Mean b={log_slopes.mean():.4f} +/- {log_slopes.std():.4f}  "
          f"t={t:.3f}  p={p_group:.4g}{'*' if p_group < 0.05 else ''}")

    return {"slope": s_log, "intercept": i_log, "r2": r_log**2, "p": p_log,
            "aic": aic_log, "aic_linear": aic_lin}


# =============================================================================
# 5. INDIVIDUAL PSEs (per participant x physical size)
# =============================================================================

def fit_individual_pses(data):
    rows = []
    for pid in sorted(data["pid"].unique()):
        for ps in sorted(data["physicalSize"].unique()):
            sub = (
                data[(data["pid"] == pid) & (data["physicalSize"] == ps)]
                .groupby("visualSize")["congruent"]
                .mean()
                .reset_index()
                .sort_values("visualSize")
            )
            if len(sub) < 3:
                continue
            x, y = sub["visualSize"].values, sub["congruent"].values
            try:
                popt, _ = curve_fit(bell_curve, x, y,
                                    p0=[100.0, 30.0, y.max()],
                                    bounds=([x.min(), 1.0, 0.0], [x.max(), 200.0, 1.0]),
                                    maxfev=5000)
                rows.append({"pid": pid, "physicalSize": ps,
                             "PSE": popt[0], "width": popt[1], "peak": popt[2]})
            except RuntimeError:
                pass

    df = pd.DataFrame(rows)

    if df.empty:
        print("  Warning: no individual curves converged.")
        return df

    print("\n" + "="*60)
    print("INDIVIDUAL PSE ANALYSIS")
    print("="*60)

    # Bonferroni-corrected threshold
    n_tests = df["physicalSize"].nunique()
    alpha_corrected = 0.05 / n_tests
    print(f"  Bonferroni threshold: p < {alpha_corrected:.4f} (0.05 / {n_tests} tests)")
    print()

    for ps in sorted(df["physicalSize"].unique()):
        pses = df[df["physicalSize"] == ps]["PSE"].dropna()
        if len(pses) < 3:
            continue
        t, p = stats.ttest_1samp(pses, popmean=100.0)
        sig = "*" if p < 0.05 else ""
        sig_corrected = " [Bonf.*]" if p < alpha_corrected else ""
        print(f"  phys={ps:5.0f}  mean PSE={pses.mean():.1f} +/- {pses.std():.1f}"
              f"  t={t:.2f}  p={p:.3f}{sig}{sig_corrected}")

    return df


def summarise_individual_pses(ind_pse_df):
    """
    Mean ± SD of per-participant PSEs. Normality of each group is checked
    with Shapiro-Wilk before the one-sample t-test vs veridical (100);
    groups that fail normality (p < .05) are flagged.
    """
    if ind_pse_df.empty:
        return pd.DataFrame()

    n_tests = ind_pse_df["physicalSize"].nunique()
    alpha_bonf = 0.05 / n_tests

    rows = []
    for ps in sorted(ind_pse_df["physicalSize"].unique()):
        pses = ind_pse_df[ind_pse_df["physicalSize"] == ps]["PSE"].dropna()
        n = len(pses)
        if n < 2:
            continue
        mean = pses.mean()
        std = pses.std(ddof=1)
        se = std / np.sqrt(n)

        if n >= 3:
            sw_w, sw_p = stats.shapiro(pses)
        else:
            sw_w, sw_p = np.nan, np.nan

        t, p = stats.ttest_1samp(pses, popmean=100.0)
        rows.append({
            "physicalSize": ps,
            "PSE_mean": mean,
            "PSE_std": std,
            "PSE_se": se,
            "n": n,
            "bias": mean - 100.0,
            "shapiro_W": sw_w,
            "shapiro_p": sw_p,
            "normal": ("yes" if sw_p >= 0.05 else "NO") if not np.isnan(sw_p) else "n/a",
            "t": t,
            "p": p,
            "p_bonf": min(p * n_tests, 1.0),
            "sig": "*" if p < alpha_bonf else ("†" if p < 0.05 else ""),
        })

    df = pd.DataFrame(rows)
    print("\n" + "="*60)
    print("INDIVIDUAL PSE SUMMARY (mean ± SD per physical size)")
    print(f"Bonferroni: α = 0.05/{n_tests} = {alpha_bonf:.4f}  (* = Bonf. sig, † = p<0.05 uncorrected)")
    print("Shapiro-Wilk: normal = 'yes' if p >= .05 (fails to reject normality)")
    print("="*60)
    print(df[["physicalSize", "PSE_mean", "PSE_std", "PSE_se", "n",
              "bias", "shapiro_W", "shapiro_p", "normal",
              "t", "p", "p_bonf", "sig"]].to_string(index=False))

    n_nonnormal = (df["normal"] == "NO").sum()
    if n_nonnormal > 0:
        print(f"\n  Warning: {n_nonnormal} group(s) deviate from normality (Shapiro-Wilk p<.05) — "
              "t-test results for these groups should be interpreted with caution.")

    return df


# =============================================================================
# 6. GLMM
# =============================================================================

def run_glmm_statsmodels(data):
    if not HAS_STATSMODELS:
        return None

    print("\n" + "="*60)
    print("GLMM - statsmodels (random intercept)")
    print("="*60)

    from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

    data = data.copy()
    data["physicalSize_str"] = "p" + data["physicalSize"].astype(int).astype(str)

    formula = "congruent ~ visual_c * C(physicalSize_str)"
    random = {"pid": "0 + C(pid)"}

    try:
        model = BinomialBayesMixedGLM.from_formula(formula, random, data=data)
        result = model.fit_map()
        print(result.summary())
        return result
    except Exception as e:
        print(f"  statsmodels GLMM failed: {e}")
        return None


def run_glmm_pymer4(data):
    if not HAS_PYMER4:
        print("\npymer4 not available. Install with: pip install pymer4")
        return None

    print("\n" + "="*60)
    print("GLMM - pymer4 / lme4 (random intercept + slope)")
    print("="*60)

    formula = "congruent ~ visual_c * physical_c + (1 + visual_c | pid)"
    model = Lmer(formula, data=data, family="binomial")

    try:
        result = model.fit()
        print(result)
    except Exception as e:
        print(f"  Full model failed ({e}), trying random intercept only...")
        formula_ri = "congruent ~ visual_c * physical_c + (1 | pid)"
        model = Lmer(formula_ri, data=data, family="binomial")
        result = model.fit()
        print(result)

    return model


# =============================================================================
# 7. PLOTTING
# =============================================================================

def plot_psychometric_curves(curve_results, save_path="psychometric_curves.png",
                              font_title=14, font_label=12, font_tick=11,
                              font_annot=11, font_legend=11):
    import matplotlib.patches as mpatches

    P_THRESH = 0.50
    BLACK = '#0d0d0b'
    MUTED = '#888784'

    phys_sizes = [ps for ps, r in curve_results.items() if r is not None]
    n = len(phys_sizes)
    ncols = 2
    nrows = int(np.ceil(n / ncols))

    fig, axes = plt.subplots(nrows, ncols, figsize=(12, 5.5 * nrows),
                             sharex=False, sharey=False)
    fig.patch.set_facecolor('white')
    axes = axes.flatten()

    for i, ps in enumerate(phys_sizes):
        r = curve_results[ps]
        ax = axes[i]
        ax.set_facecolor('white')

        # Acceptance band (P >= 0.75)
        lo, hi = r["lower_50"], r["upper_50"]
        if not np.isnan(lo):
            ax.axvspan(lo, hi, alpha=0.14, color=BLACK)

        # Fitted bell curve - solid
        ax.plot(r["x_fine"], r["y_fine"], color=BLACK, lw=1.5)

        # Threshold horizontal guide
        ax.axhline(P_THRESH, color=MUTED, lw=0.75, linestyle='--', alpha=0.55)

        # PSE vertical line - solid
        ax.axvline(r["pse"], color=BLACK, lw=0.9, alpha=0.45)

        # Observed data points
        ax.scatter(r["x"], r["y"], color=BLACK, s=50, zorder=5)

        ax.set_title(f"{ps:.0f} mm",
                     fontsize=font_title, fontweight='bold', loc='left')
        ax.text(r["pse"], 1.02, f"PSE = {r['pse']:.1f}%",
                transform=ax.get_xaxis_transform(),
                ha='center', va='bottom', fontsize=font_annot, color=MUTED,
                clip_on=False)

        ax.set_xlabel("Visual size (%)", fontsize=font_label)
        ax.set_ylabel("P(congruent)", fontsize=font_label)
        ax.set_ylim(-0.02, 1.05)
        ax.set_xlim(40, 210)
        ax.set_xticks([50, 100, 150, 200])
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.tick_params(labelsize=font_tick)

        ax.yaxis.grid(True, linestyle='-', linewidth=0.4, alpha=0.25)
        ax.set_axisbelow(True)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_alpha(0.35)
        ax.spines['bottom'].set_alpha(0.35)

    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)

    band_patch = mpatches.Patch(facecolor=BLACK, alpha=0.14, edgecolor='none',
                                 label=f'Acceptance band  P ≥ {P_THRESH}')
    fig.legend(handles=[band_patch], fontsize=font_legend,
               loc='upper right', bbox_to_anchor=(0.99, 0.99),
               bbox_transform=fig.transFigure, frameon=False)

    plt.tight_layout(pad=0.8, h_pad=1.2, w_pad=1.2, rect=[0, 0, 1, 0.97])
    plt.savefig(save_path, dpi=300, bbox_inches="tight")
    print(f"\nSaved: {save_path}")
    plt.close()


def plot_pse_summary(pse_df, reg_result=None, ind_summary_df=None, save_path="pse_summary.png",
                     log_result=None):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # PSE with error bars — prefer individual SD when available
    ax = axes[0]
    if ind_summary_df is not None and not ind_summary_df.empty:
        x = ind_summary_df["physicalSize"].values
        y = ind_summary_df["PSE_mean"].values
        yerr = ind_summary_df["PSE_std"].values
        label = "PSE ± SD (individual fits)"
    else:
        x = pse_df["physicalSize"].values
        y = pse_df["PSE"].values
        yerr = pse_df["PSE_SE"].values * 1.96
        label = "PSE ± 95% CI (group fit)"

    ax.errorbar(x, y, yerr=yerr, fmt="o", color="#2c7bb6",
                capsize=5, lw=2, ms=7, label=label, zorder=3)

    if reg_result is not None:
        x_range = np.linspace(x.min(), x.max(), 100)
        y_fit = reg_result["slope"] * x_range + reg_result["intercept"]
        p_val = reg_result["p"]
        p_str = f"p={p_val:.3f}" if p_val >= 0.001 else "p<0.001"
        ax.plot(x_range, y_fit, color="#d7191c", lw=2, linestyle="--",
                label=f"Linear fit (R²={reg_result['r2']:.2f}, {p_str})")

    if log_result is not None:
        x_range = np.linspace(x.min(), x.max(), 100)
        y_log = log_result["slope"] * np.log(x_range) + log_result["intercept"]
        p_val = log_result["p"]
        p_str = f"p={p_val:.3f}" if p_val >= 0.001 else "p<0.001"
        ax.plot(x_range, y_log, color="#1a9641", lw=2, linestyle="-.",
                label=f"Log fit (R²={log_result['r2']:.2f}, {p_str})")

    ax.axhline(100, color="gray", lw=1.5, linestyle=":", label="Veridical (100)")
    ax.set_xlabel("Physical size")
    ax.set_ylabel("PSE (visual multiplier %)")
    ax.set_title("Point of Subjective Equality")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Acceptance zone width (from group fit)
    ax = axes[1]
    ax.plot(pse_df["physicalSize"], pse_df["width_50"],
            "^-", color="#fdae61", lw=2, ms=7, label="50% zone width")
    ax.set_xlabel("Physical size")
    ax.set_ylabel("Acceptance zone width (visual multiplier units)")
    ax.set_title("Acceptance zone width")
    ax.set_ylim(bottom=0)
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_2d_heatmap(data, save_path="heatmap_2d.png"):
    pivot = (
        data.groupby(["physicalSize", "visualSize"])["congruent"]
        .mean()
        .unstack(level="visualSize")
    )

    fig, ax = plt.subplots(figsize=(11, 6))
    im = ax.imshow(pivot.values, aspect="auto", origin="lower",
                   cmap="RdYlGn", vmin=0, vmax=1)

    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([f"{v:.0f}" for v in pivot.columns], rotation=45)
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([f"{v:.0f}" for v in pivot.index])
    ax.set_xlabel("Visual multiplier (%)")
    ax.set_ylabel("Physical size")
    ax.set_title("P(yes) heatmap — group average")

    for i in range(len(pivot.index)):
        for j in range(len(pivot.columns)):
            val = pivot.values[i, j]
            if not np.isnan(val):
                ax.text(j, i, f"{val:.2f}", ha="center", va="center",
                        fontsize=8, color="black" if 0.3 < val < 0.8 else "white")

    plt.colorbar(im, ax=ax, label="P(yes)")
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


def plot_individual_pses(ind_df, reg_result=None, save_path="individual_pses.png",
                         log_result=None):
    if ind_df.empty:
        return

    phys_sizes = sorted(ind_df["physicalSize"].unique())

    fig, ax = plt.subplots(figsize=(10, 5))

    for i, ps in enumerate(phys_sizes):
        pses = ind_df[ind_df["physicalSize"] == ps]["PSE"].values
        jitter = np.random.uniform(-0.15, 0.15, len(pses))
        ax.scatter([i + j for j in jitter], pses, alpha=0.5,
                   color="#2c7bb6", s=40, zorder=3)
        ax.plot(i, np.mean(pses), "D", color="#d7191c", ms=10, zorder=5)

    # Overlay regression line in physical size space
    if reg_result is not None:
        x_idx = np.linspace(0, len(phys_sizes) - 1, 100)
        x_phys = np.linspace(phys_sizes[0], phys_sizes[-1], 100)
        y_fit = reg_result["slope"] * x_phys + reg_result["intercept"]
        p_str = f"p={reg_result['p']:.3f}" if reg_result["p"] >= 0.001 else "p<0.001"
        ax.plot(x_idx, y_fit, color="#d7191c", lw=2, linestyle="--",
                label=f"Linear fit (R²={reg_result['r2']:.2f}, {p_str})", zorder=4)

    if log_result is not None:
        x_idx = np.linspace(0, len(phys_sizes) - 1, 100)
        x_phys = np.linspace(phys_sizes[0], phys_sizes[-1], 100)
        y_log = log_result["slope"] * np.log(x_phys) + log_result["intercept"]
        p_str = f"p={log_result['p']:.3f}" if log_result["p"] >= 0.001 else "p<0.001"
        ax.plot(x_idx, y_log, color="#1a9641", lw=2, linestyle="-.",
                label=f"Log fit (R²={log_result['r2']:.2f}, {p_str})", zorder=4)

    ax.axhline(100, color="gray", lw=1.5, linestyle="--", label="Veridical (100)")
    ax.set_xticks(range(len(phys_sizes)))
    ax.set_xticklabels([f"{ps:.0f}" for ps in phys_sizes])
    ax.set_xlabel("Physical size")
    ax.set_ylabel("Individual PSE (visual multiplier %)")
    ax.set_title("Individual PSEs per physical size\n(blue = individual, red diamond = mean)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    print(f"Saved: {save_path}")
    plt.close()


# =============================================================================
# 8. MAIN
# =============================================================================

if __name__ == "__main__":
    OUTPUT_DIR = "."

    print("Loading data...")
    data = load_all_participants(base_dir="p_sheets")
    data = prepare_data(data)

    cell_rates = descriptive_stats(data)

    print("\n" + "="*60)
    print("PSYCHOMETRIC CURVE FITTING (group level)")
    print("="*60)
    curve_results = fit_psychometric_curves(data)
    pse_df = summarise_pse(curve_results)

    # PSE regression (group-level, 6 points)
    reg_result = pse_linear_regression(pse_df)
    log_result = pse_log_regression(pse_df, reg_result)

    # Individual PSEs + t-tests + individual-level regression
    ind_pse_df = fit_individual_pses(data)
    ind_summary_df = summarise_individual_pses(ind_pse_df)
    pse_regression_individual(ind_pse_df)
    pse_log_regression_individual(ind_pse_df)

    # GLMM
    glmm_result = run_glmm_statsmodels(data)
    # glmm_result = run_glmm_pymer4(data)

    print("\nGenerating plots...")
    plot_psychometric_curves(curve_results,
                             os.path.join(OUTPUT_DIR, "psychometric_curves.png"))
    plot_pse_summary(pse_df, reg_result, ind_summary_df,
                     os.path.join(OUTPUT_DIR, "pse_summary.png"),
                     log_result=log_result)
    plot_2d_heatmap(data,
                    os.path.join(OUTPUT_DIR, "heatmap_2d.png"))
    plot_individual_pses(ind_pse_df, reg_result,
                         os.path.join(OUTPUT_DIR, "individual_pses.png"),
                         log_result=log_result)

    pse_df.to_csv(os.path.join(OUTPUT_DIR, "pse_results.csv"), index=False)
    if not ind_summary_df.empty:
        ind_summary_df.to_csv(os.path.join(OUTPUT_DIR, "pse_individual_summary.csv"), index=False)
    print("\nDone. Output files:")
    print("  psychometric_curves.png       - one curve per physical size")
    print("  pse_summary.png               - PSE ± SD (individual fits) with linear + log fits")
    print("  heatmap_2d.png                - full response surface")
    print("  individual_pses.png           - per-participant PSEs with linear + log fits")
    print("  pse_results.csv               - group-level PSE table")
    print("  pse_individual_summary.csv    - mean ± SD per physical size (individual fits)")
