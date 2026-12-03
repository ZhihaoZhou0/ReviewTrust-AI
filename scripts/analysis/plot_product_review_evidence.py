"""Plot per-product rating differences from the PostgreSQL evidence export."""

from __future__ import annotations

import argparse
import csv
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot_evidence(args.csv, args.output)


if __name__ == "__main__":
    main()
