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
    fig, ax = plt.subplots(figsize=(8.2, 4.0), layout="constrained")
    width = 0.76 / len(groups)
    for index, (source, rows) in enumerate(groups.items()):
        label, color = SOURCE_STYLES.get(source, (source, None))
        offset = width * (index - (len(groups) - 1) / 2)
        ax.bar(
            [int(row["stars"]) + offset for row in rows],
            [float(row["share_pct"]) for row in rows],
            width,
            label=f"{label} (n={int(rows[0]['source_reviews']):,})",
            color=color,
            zorder=3,
        )
    ax.set(title="Review ratings by source", xlabel="Stars", ylabel="Share of source reviews", xticks=range(1, 6))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, loc="upper left")
    ax.grid(axis="y", color="#DCE2E7")
    fig.savefig(directory / "rating_distribution.png", dpi=160)
    plt.close(fig)


def plot_monthly(directory: Path) -> None:
    groups = read_rows(directory / "06_monthly_trends.csv")
    fig, axes = plt.subplots(
        len(groups), 1, figsize=(8.2, 2.35 * len(groups) + 0.55),
        sharex=True, squeeze=False, layout="constrained",
    )
    fig.suptitle("Monthly review counts by publication date", fontsize=14, fontweight="bold")
    for ax, (source, rows) in zip(axes.flat, groups.items(), strict=True):
        label, color = SOURCE_STYLES.get(source, (source, None))
        months = [date.fromisoformat(row["month"]) for row in rows]
        counts = [int(row["reviews"]) for row in rows]
        ax.plot(months, counts, color=color, linewidth=1.4)
        ax.scatter(
            [months[0], months[-1]], [counts[0], counts[-1]],
            facecolors="white", edgecolors=color, s=24, zorder=3,
        )
        ax.set_title(label, loc="left", fontsize=11)
        ax.set(ylabel="Reviews", ylim=(0, None))
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.grid(axis="y", color="#DCE2E7")
    axes[-1, 0].xaxis.set_major_locator(mdates.YearLocator(base=2))
    axes[-1, 0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[-1, 0].set_xlabel("Publication year · open circles mark boundary months · panel scales differ")
    fig.savefig(directory / "monthly_review_trends.png", dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the SQL CSV exports")
    args = parser.parse_args()
    plot_ratings(args.directory)
    plot_monthly(args.directory)


if __name__ == "__main__":
    main()
