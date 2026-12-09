"""
PSE and acceptance band (P >= P_THRESH) across physical sizes.

Produces acceptance_band.png from the group-level bell-curve fits (analysis.py):
  left  - relative visual size (% of physical)
  right - true visual size (radius, mm)

Layout and typography reproduce figure_explorer.html's "Individual panels" view
pixel-for-pixel: everything below is specified in explorer canvas px
(1 px = 1/100 in at the base DPI), with the same paddings, tick offsets,
title/label positions, fonts (system-ui -> Segoe UI) and default sizes
(title 18 px bold, axis labels 16 px, ticks 16 px). The legend sits on one
line in the header strip above the panels.
"""

import io
import contextlib
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import analysis as A

PIDS = range(1, 17)          # participants to include (p1-p16)
P_THRESH = 0.50              # acceptance-band threshold, matches analysis.py
SAVE_SCALE = 4               # output resolution multiplier (4 -> 400 dpi)

# ── Explorer theme (light) ────────────────────────────────────────────────────
INK = '#0d0d0b'
MUTED = '#898781'
GRID = '#ddddd8'
AXIS = '#c0bfba'
FONT = 'Segoe UI'

# ── Explorer typography, in px ───────────────────────────────────────────────
FS_TITLE, FS_LABEL, FS_TICK = 18, 16, 16

# ── Explorer geometry, in px (drawIndividual / drawPanel) ────────────────────
OUTER, HEADER, YLABEL_W, XLABEL_H = 10, 28, 30, 22
GAP = 12 + YLABEL_W          # explorer GAP, plus a y-label column for the right panel
CW, CH = 300, 300            # panel box (explorer: 300 x 235)
PAD = dict(t=44, r=10, b=26, l=52)   # explorer l=42; +10 so "200%" ticks fit

W = YLABEL_W + OUTER + CW + GAP + CW + OUTER
H = HEADER + OUTER + CH + OUTER + XLABEL_H

PX = 0.72                    # px -> pt at 100 dpi


def pt(px):
    return px * PX


def load_fits():
    with contextlib.redirect_stdout(io.StringIO()):
        data = A.prepare_data(A.load_all_participants("p_sheets"))
        data = data[data["pid"].astype(int).isin(PIDS)]
        fits = A.fit_psychometric_curves(data)

    key = {0.50: "50", 0.70: "70", 0.75: "75"}[P_THRESH]
    ps = np.array(sorted(p for p, r in fits.items() if r is not None))
    pse = np.array([fits[p]["pse"] for p in ps])
    lo = np.array([fits[p][f"lower_{key}"] for p in ps])
    hi = np.array([fits[p][f"upper_{key}"] for p in ps])
    xmin = min(fits[p]["x"].min() for p in ps)
    xmax = max(fits[p]["x"].max() for p in ps)
    return ps, pse, lo, hi, (xmin, xmax)


def text_px(fig, x, y, s, size, **kw):
    """Place text at explorer canvas coordinates (origin top-left, baseline y)."""
    kw.setdefault('va', 'baseline')
    return fig.text(x / W, 1 - y / H, s, fontsize=pt(size), color=INK,
                    family=FONT, **kw)


def panel(fig, px, py, title, ylabel):
    """Create one panel box at canvas px (px, py) with explorer paddings."""
    l, t = px + PAD['l'], py + PAD['t']
    w, h = CW - PAD['l'] - PAD['r'], CH - PAD['t'] - PAD['b']
    ax = fig.add_axes([l / W, 1 - (t + h) / H, w / W, h / H])

    ax.set_facecolor('white')
    ax.yaxis.grid(True, color=GRID, lw=pt(0.5))
    ax.set_axisbelow(True)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    for s in ('left', 'bottom'):
        ax.spines[s].set_color(AXIS)
        ax.spines[s].set_linewidth(pt(1))
    # explorer: 3 px tick, label 5 px from the axis
    ax.tick_params(length=pt(3), width=pt(1), color=AXIS, pad=pt(2),
                   labelsize=pt(FS_TICK), labelcolor=INK)

    # Title: bold, left of top margin, baseline at py + 14
    text_px(fig, l + 3, py + 14, title, FS_TITLE, ha='left', fontweight='bold')
    # Y label: rotated, centred on the plot, in the y-label column left of the box
    text_px(fig, px - OUTER - YLABEL_W / 2, t + h / 2, ylabel, FS_LABEL,
            ha='center', rotation=90, rotation_mode='anchor')
    return ax


def draw(ax, ps, pse, lo, hi, ref, tested=None):
    if tested is not None:
        ax.plot(ps, tested[0], color=MUTED, lw=pt(1), ls=':')
        ax.plot(ps, tested[1], color=MUTED, lw=pt(1), ls=':')
    ax.fill_between(ps, lo, hi, color=INK, alpha=0.12, lw=0)
    ax.plot(ps, lo, color=INK, lw=pt(1.25), alpha=0.55)
    ax.plot(ps, hi, color=INK, lw=pt(1.25), alpha=0.55)
    ax.plot(ref[0], ref[1], color=MUTED, lw=pt(1.25), ls=(0, (4, 3)))
    ax.plot(ps, pse, color=INK, lw=pt(2.5), marker='o', ms=pt(8),
            mec='white', mew=pt(1.5), zorder=5)
    ax.set_xticks(ps)
    ax.set_xlim(ps.min() - 8, ps.max() + 8)


if __name__ == "__main__":
    ps, pse, lo, hi, (xmin, xmax) = load_fits()

    print(f"{'phys':>5} {'PSE%':>7} {'lo%':>7} {'hi%':>7} | {'PSEmm':>7} {'lo mm':>7} {'hi mm':>7}")
    for p, a, b, c in zip(ps, pse, lo, hi):
        print(f"{p:5.0f} {a:7.1f} {b:7.1f} {c:7.1f} | {a*p/100:7.1f} {b*p/100:7.1f} {c*p/100:7.1f}")

    matplotlib.rcParams['font.family'] = FONT
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor('white')

    panels_left = YLABEL_W + OUTER
    panels_top = HEADER + OUTER
    x2 = panels_left + CW + GAP

    # Left: relative visual size
    axL = panel(fig, panels_left, panels_top,
                "Relative visual size", "Relative visual size (%)")
    draw(axL, ps, pse, lo, hi, ref=([0, 200], [100, 100]))
    axL.set_ylim(40, 210)
    axL.set_yticks([50, 100, 150, 200])
    axL.yaxis.set_major_formatter(lambda v, _: f"{v:g}%")

    # Right: true visual size (mm)
    scale = ps / 100.0
    axR = panel(fig, x2, panels_top, "True visual size", "True visual size (mm)")
    draw(axR, ps, pse * scale, lo * scale, hi * scale,
         ref=([0, 200], [0, 200]), tested=(xmin * scale, xmax * scale))
    axR.set_ylim(0, xmax * ps.max() / 100 + 10)
    axR.set_yticks([0, 50, 100, 150, 200, 250])

    # Shared x label: centred over all panels, baseline at H - 5
    panels_w = CW * 2 + GAP
    text_px(fig, panels_left + panels_w / 2, H - 5, "Physical size (mm)", FS_LABEL,
            ha='center')

    # Legend: one line in the header strip, centred over the panels
    handles = [
        Line2D([], [], color=INK, lw=pt(2.5), marker='o', ms=pt(8),
               mec='white', mew=pt(1.5), label='PSE'),
        Patch(facecolor=INK, alpha=0.12, edgecolor='none',
              label=f'P ≥ {P_THRESH:g}'),
        Line2D([], [], color=MUTED, lw=pt(1.25), ls=(0, (4, 3)), label='Veridical'),
        Line2D([], [], color=MUTED, lw=pt(1), ls=':', label='Tested range'),
    ]
    fig.legend(handles=handles, ncol=4, frameon=False,
               prop={'family': FONT, 'size': pt(FS_TICK)},
               loc='center', bbox_to_anchor=((panels_left + panels_w / 2) / W,
                                             1 - (HEADER / 2 + 2) / H),
               borderaxespad=0, borderpad=0, handlelength=1.6,
               handletextpad=0.5, columnspacing=1.6)

    out = "acceptance_band.png"
    fig.savefig(out, dpi=100 * SAVE_SCALE, facecolor='white')
    plt.close(fig)
    print(f"Saved: {out}  ({W * SAVE_SCALE} x {H * SAVE_SCALE} px)")
