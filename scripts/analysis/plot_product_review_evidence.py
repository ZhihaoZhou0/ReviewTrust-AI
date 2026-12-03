"""Plot product-level findings from the PostgreSQL evidence export."""

from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


def plot_evidence(path: Path, output: Path) -> None:
    with path.open(newline="", encoding="utf-8") as stream:
        (summary,) = csv.DictReader(stream)
    labels = ["≤ −0.50", "(−0.50, −0.25]", "|Gap| < 0.25", "[+0.25, +0.50)", "≥ +0.50"]
    fields = [
        "below_at_least_half_star", "below_quarter_to_half", "within_quarter_star",
        "above_quarter_to_half", "above_at_least_half_star",
    ]
    counts = [int(summary[field]) for field in fields]
    total = int(summary["at_least_50"])
    if total <= 0 or sum(counts) != total:
        raise ValueError("Rating-gap buckets must partition the eligible product cohort")

    paper, ink, muted = "#FFFFFF", "#012169", "#46566C"
    fig, ax = plt.subplots(figsize=(8.9, 4.7), facecolor=paper)
    fig.subplots_adjust(left=.24, right=.94, top=.75, bottom=.19)
    shares = [count / total for count in counts]
    bars = ax.barh(
        labels, shares, height=.62,
        color=["#637A9F", "#637A9F", ink, "#637A9F", "#637A9F"],
        zorder=3,
    )
    ax.bar_label(
        bars, labels=[f"{count:,}  ·  {share:.1%}" for count, share in zip(counts, shares, strict=True)],
        padding=7, color=ink, fontsize=10, fontfamily="STIXGeneral",
    )
    ax.invert_yaxis()
    ax.set(xlim=(0, .9), xticks=[0, .2, .4, .6, .8])
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1))
    ax.tick_params(length=0, labelsize=10, colors=muted, pad=8)
    for label in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        label.set_fontfamily("STIXGeneral")
    ax.spines[:].set_visible(False)
    ax.grid(axis="x", color="#E1E6ED", linewidth=.8)
    fig.text(.065, .915, "Sample ratings and historical catalog ratings", color=ink, fontsize=20, weight="bold", fontfamily="STIXGeneral")
    fig.text(.065, .827, f"Sample mean minus historical product-page rating  ·  {total:,} DataHive products", color=muted, fontsize=11, fontfamily="STIXGeneral")
    fig.text(.065, .06, "At least 50 distinct source records per product. Each product counts once.", color=muted, fontsize=9, fontfamily="STIXGeneral")
    fig.savefig(output, dpi=190)
    plt.close(fig)


NAVY = "#012169"
SLATE = "#46566C"
ACCENT = "#637A9F"
TRACK = "#E7ECF3"
SERIF = "STIXGeneral"


def evidence_canvas(title, detail, height):
    fig = plt.figure(figsize=(8.6, height), facecolor="white")
    fig.text(.065, .89, title, fontsize=20, weight="bold", color=NAVY, fontfamily=SERIF)
    fig.text(.065, .77, detail, fontsize=11, color=SLATE, fontfamily=SERIF)
    return fig


def draw_rails(fig, rows):
    for label, value, share, top in rows:
        fig.text(.065, top, label, fontsize=12, color=NAVY, fontfamily=SERIF)
        fig.text(.935, top, value, ha="right", fontsize=12, color=NAVY,
                 weight="bold", fontfamily=SERIF)
        ax = fig.add_axes((.065, top - .105, .87, .062))
        ax.barh([0], [1], color=TRACK, height=1)
        ax.barh([0], [share], color=ACCENT, height=1)
        ax.set(xlim=(0, 1), ylim=(-.5, .5))
        ax.set_axis_off()


def plot_low_star_evidence(summary, output):
    listing = int(summary["high_listing_products"])
    listing_low = int(summary["high_listing_with_five_pct_low"])
    sample = int(summary["high_sample_products"])
    sample_low = int(summary["high_sample_with_five_pct_low"])
    cohorts = [
        ("Catalog rating ≥ 4.5", listing_low, listing),
        ("Sample mean ≥ 4.5", sample_low, sample),
    ]
    fig = evidence_canvas("Low-star feedback behind high ratings",
                          "Products with at least 5% one- or two-star review records", 2.8)
    ax = fig.add_axes((.32, .24, .56, .40))
    shares = [count / total for _, count, total in cohorts]
    bars = ax.barh([label for label, _, _ in cohorts], shares, color=(NAVY, ACCENT), height=.5)
    ax.bar_label(
        bars,
        labels=[f"{count:,} of {total:,}  ·  {count / total:.1%}" for _, count, total in cohorts],
        padding=7, color=NAVY, fontsize=11, fontfamily=SERIF,
    )
    ax.invert_yaxis()
    ax.set(xlim=(0, .155), xticks=[0, .05, .10, .15])
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    ax.tick_params(length=0, labelsize=10, colors=SLATE, pad=7)
    for label in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        label.set_fontfamily(SERIF)
    ax.spines[:].set_visible(False)
    ax.grid(axis="x", color=TRACK)
    ax.set_axisbelow(True)
    fig.text(.065, .055, "Cohorts can overlap. Each bar uses its own product denominator.",
             fontsize=10, color=SLATE, fontfamily=SERIF)
    fig.savefig(output, dpi=190)
    plt.close(fig)


def plot_recency_evidence(summary, output):
    total = int(summary["at_least_50"])
    eligible = int(summary["comparable_window_products"])
    lower = int(summary["latest_lower_by_half_star"])
    higher = int(summary["latest_higher_by_half_star"])
    end = date.fromisoformat(summary["snapshot_end"])
    end_label = f"{end:%B} {end.day}, {end.year}"
    fig = evidence_canvas("How much evidence supports a recent comparison?",
                          f"Two adjacent 90-day windows ending {end_label}", 2.8)
    draw_rails(fig, [
        ("Products with at least 20 records in each window",
         f"{eligible:,} of {total:,}  ·  {eligible / total:.1%}", eligible / total, .59),
        ("Half-star change among eligible products",
         f"{lower + higher:,} of {eligible:,}  ·  {(lower + higher) / eligible:.1%}",
         (lower + higher) / eligible, .34),
    ])
    fig.text(.065, .085, f"At least half a star lower for {lower} products and higher for {higher} products.",
             fontsize=10, color=SLATE, fontfamily=SERIF)
    fig.savefig(output, dpi=190)
    plt.close(fig)


def plot_repeat_evidence(summary, output):
    total = int(summary["at_least_50"])
    repeats = int(summary["products_with_repeats"])
    changed = int(summary["repeat_shift_at_least_point_one"])
    shift = float(summary["repeat_shift_p95_stars"])
    fig = evidence_canvas("Exact repeats had little effect on sample means",
                          "Sensitivity of product sample means to one contribution per exact record", 2.8)
    draw_rails(fig, [
        ("Products with exact repeats", f"{repeats:,} of {total:,}  ·  {repeats / total:.1%}",
         repeats / total, .59),
        ("Products with a mean shift of at least 0.10 stars",
         f"{changed:,} of {total:,}  ·  {changed / total:.1%}", changed / total, .34),
    ])
    fig.text(.065, .085, f"The 95th-percentile absolute shift was {shift:.3f} stars.",
             fontsize=10, color=SLATE, fontfamily=SERIF)
    fig.savefig(output, dpi=190)
    plt.close(fig)


def plot_supporting_figures(path: Path, directory: Path) -> None:
    with path.open(newline="", encoding="utf-8") as stream:
        (summary,) = csv.DictReader(stream)
    plot_low_star_evidence(summary, directory / "product-low-star-evidence.png")
    plot_recency_evidence(summary, directory / "product-recency-evidence.png")
    plot_repeat_evidence(summary, directory / "product-exact-repeat-evidence.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--supporting", action="store_true",
        help="also generate the low-star, recency, and exact-repeat figures beside OUTPUT",
    )
    args = parser.parse_args()
    plot_evidence(args.csv, args.output)
    if args.supporting:
        plot_supporting_figures(args.csv, args.output.parent)


if __name__ == "__main__":
    main()
