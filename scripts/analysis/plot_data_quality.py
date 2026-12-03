"""Render rating and monthly-review charts from the SQL CSV exports."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, StrMethodFormatter


SOURCE_STYLES = {
    "datahive": ("DataHive", "#24577F"),
    "mcauley_all_beauty_2023": ("McAuley All_Beauty", "#A74729"),
}


def read_rows(path: Path) -> dict[str, list[dict[str, str]]]:
    groups = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            groups[row["source_dataset"]].append(row)
    if not groups:
        raise ValueError(f"No source rows in {path}")
    return dict(groups)


def plot_ratings(directory: Path) -> None:
    groups = read_rows(directory / "02_rating_distribution.csv")
    paper = "#FCFBFE"
    ink = "#252238"
    muted = "#58546C"
    rating_colors = {"datahive": "#6546C0", "mcauley_all_beauty_2023": "#147873"}
    fig, ax = plt.subplots(figsize=(9.0, 5.25), facecolor=paper)
    ax.set_facecolor(paper)
    fig.subplots_adjust(left=0.13, right=0.95, top=0.69, bottom=0.16)

    bar_height = 0.66 / len(groups)
    for index, (source, rows) in enumerate(groups.items()):
        label, _ = SOURCE_STYLES.get(source, (source, None))
        offset = bar_height * (index - (len(groups) - 1) / 2)
        shares = [float(row["share_pct"]) for row in rows]
        bars = ax.barh(
            [5 - int(row["stars"]) + offset for row in rows],
            shares,
            height=bar_height * 0.82,
            label=f"{label}  ·  {int(rows[0]['source_reviews']):,} reviews",
            color=rating_colors.get(source),
            zorder=3,
        )
        ax.bar_label(bars, labels=[f"{share:.1f}%" for share in shares], padding=5, color=ink, fontsize=10)

    ax.set(xlim=(0, 109), ylim=(4.5, -0.5), xticks=range(0, 101, 20))
    ax.set_yticks(range(5), ["5 stars", "4 stars", "3 stars", "2 stars", "1 star"])
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.tick_params(axis="both", length=0, colors=muted, labelsize=10, pad=8)
    ax.tick_params(axis="y", labelcolor=ink, labelsize=11)
    ax.spines[:].set_visible(False)
    ax.grid(axis="x", color="#E8E4EF", linewidth=0.8)
    ax.set_axisbelow(True)

    fig.text(0.065, 0.925, "Five-star reviews lead both datasets", fontsize=23, weight="bold", color=ink)
    fig.text(0.065, 0.855, "Share of imported reviews at each star rating", fontsize=12, color=muted)
    fig.legend(
        loc="upper left", bbox_to_anchor=(0.06, 0.817), ncols=len(groups),
        frameon=False, labelcolor=ink, fontsize=11, handlelength=1.15,
    )
    fig.text(0.065, 0.052, "Each percentage uses the total reviews in its source.", fontsize=9.5, color=muted)
    fig.savefig(directory / "rating-distribution-by-source.png", dpi=180)
    plt.close(fig)


def plot_monthly(directory: Path) -> None:
    groups = read_rows(directory / "06_monthly_trends.csv")
    fig, axes = plt.subplots(
        len(groups), 1, figsize=(9, 2.1 * len(groups) + 1.1),
        sharex=True, squeeze=False, facecolor="white",
    )
    fig.subplots_adjust(left=.13, right=.94, top=.76, bottom=.19, hspace=.56)
    fig.text(.065, .922, "Coverage over publication time", color="#17283C",
             fontsize=21, weight="bold")
    fig.text(.065, .857, "Monthly counts in the loaded snapshots", color="#45617C", fontsize=11)

    for ax, (source, rows) in zip(axes.flat, groups.items(), strict=True):
        label, color = SOURCE_STYLES.get(source, (source, "#24577F"))
        months = [date.fromisoformat(row["month"]) for row in rows]
        counts = [int(row["reviews"]) for row in rows]
        peak = max(range(len(counts)), key=counts.__getitem__)
        ax.fill_between(months, counts, color=color, alpha=.13)
        ax.plot(months, counts, color=color, linewidth=1.5, zorder=3)
        ax.scatter([months[0], months[-1]], [counts[0], counts[-1]],
                   facecolors="white", edgecolors=color, s=28, zorder=4)
        ax.annotate(f"{months[peak]:%b %Y}  ·  {counts[peak]:,}",
                    (months[peak], counts[peak]), xytext=(-8, 3), textcoords="offset points",
                    ha="right", va="bottom", color=color, fontsize=9, weight="bold")
        ax.set_title(label, loc="left", fontsize=11, color="#17283C", weight="bold")
        ax.set(ylim=(0, max(counts) * 1.25))
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.tick_params(length=0, labelsize=9, colors="#45617C")
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color="#DBE4EE", linewidth=.8)
        ax.set_axisbelow(True)

    axes[-1, 0].xaxis.set_major_locator(mdates.YearLocator(base=4))
    axes[-1, 0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.text(.065, .055, "Separate count scales. Open circles mark the first and last observed months.",
             color="#45617C", fontsize=9)
    fig.savefig(directory / "monthly_review_trends.png", dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the SQL CSV exports")
    args = parser.parse_args()
    plot_ratings(args.directory)
    plot_monthly(args.directory)


if __name__ == "__main__":
    main()
