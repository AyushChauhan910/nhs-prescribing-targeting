"""The pictures in the README, drawn from results/. Writes docs/img/."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from nhsrx import config  # noqa: E402

OUT = config.ROOT / "docs" / "img"
TABLES = config.ROOT / "results" / "tables"
RESULTS = json.loads((config.ROOT / "results" / "results.json").read_text(encoding="utf-8"))
DEEP, TEAL, ORANGE, GREY, TINT, INK, MUTED = "#0F3D4C", "#0F6E7F", "#D9621E", "#9AA9AE", "#EAF1F2", "#17242A", "#5B6A70"
plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 11, "text.color": INK,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#D5DDE0",
                     "figure.facecolor": "white", "savefig.facecolor": "white"})


def value(key):
    return RESULTS[key]["value"]


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=160)
    plt.close(fig)


def banner():
    groups = pd.read_csv(TABLES / "21_groups_2026_27.csv", index_col="group")
    top = groups.loc["large and climbing", "test_clear_pct"]
    base = 100 * value("test_main_base_rate")
    fig = plt.figure(figsize=(10, 3.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), 1, 1, color=DEEP, transform=ax.transAxes))
    ax.text(0.045, 0.84, "NHS ENGLAND PRESCRIBING DATA", color="#8FC3CC", fontsize=11, weight="bold")
    ax.text(0.045, 0.665, "Which GP practices should a sales team visit?", color="white", fontsize=23, weight="bold")
    for x, number, colour, words in [
            (0.045, f"{top:.1f}%", "#F08A4B", "of large, climbing practices clearly\nincreased the following year*"),
            (0.535, f"{base:.1f}%", GREY, "of all practices did")]:
        ax.text(x, 0.30, number, color=colour, fontsize=50, weight="bold")
        ax.text(x, 0.215, words, color="white", fontsize=11.5, va="top")
    ax.text(0.955, 0.04, "*2025-26, a group defined after the one-time test", color="#8FC3CC", fontsize=8.5,
            ha="right")
    save(fig, "banner.png")


def test_results():
    methods = [("half_year_rise", "Rose most in the last half year"), ("model", "Logistic regression"),
               ("grew_most", "Grew most last year"), ("highest_rate", "Prescribes most now"),
               ("biggest_list", "Biggest practices")]
    shares = [100 * value(f"test_main_measured_{key}_top10_precision") for key, _ in methods]
    base = 100 * value("test_main_base_rate")
    fig, ax = plt.subplots(figsize=(10, 3.5))
    bars = ax.barh([label for _, label in methods], shares, height=0.68,
                   color=[ORANGE, TEAL, GREY, GREY, GREY])
    ax.bar_label(bars, labels=[f"{v:.1f}%" for v in shares], padding=6, fontsize=11, weight="bold",
                 bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.axvline(base, color=INK, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(base + 0.8, 4.62, f"all practices {base:.1f}%", fontsize=9.5, color=MUTED, va="center")
    ax.set_ylim(4.9, -0.5)
    ax.set_xlim(0, 85)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.suptitle("Share of each method's top 10% that clearly increased, November 2025 to October 2026", x=0.01,
                 ha="left", fontsize=12.5, weight="bold", color=DEEP)
    fig.tight_layout()
    save(fig, "test_results.png")


def areas():
    table = pd.read_csv(TABLES / "22_group_areas_2026_27.csv")
    shown = pd.concat([table.head(6), table.tail(4)])
    names = shown["area"].replace({"Bath and North East Somerset, Swindon and Wiltshire":
                                   "Bath, NE Somerset, Swindon, Wiltshire"})
    fig, ax = plt.subplots(figsize=(10, 4.4))
    bars = ax.barh(names, shown["climbing_pct"], height=0.7, color=[TEAL] * 6 + [GREY] * 4)
    ax.bar_label(bars, labels=[f"{v:.1f}%" for v in shown["climbing_pct"]], padding=5, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 33)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.suptitle("Practices in a climbing group: six highest and four lowest of 36 areas (England: 10%)", x=0.01,
                 ha="left", fontsize=12.5, weight="bold", color=DEEP)
    fig.tight_layout()
    save(fig, "areas.png")


def forecast():
    history = pd.read_csv(TABLES / "38_items_per_working_day.csv", index_col="month")["GLP-1 and tirzepatide"]
    history = history[history.index >= 201901]
    ahead = pd.read_csv(TABLES / "36_forecast_2026_27.csv")
    ahead = ahead[ahead["class"] == "GLP-1 and tirzepatide"]
    date = lambda months: pd.to_datetime(months.astype(str), format="%Y%m")
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.fill_between(date(ahead["month"]), ahead["low"] / 1000, ahead["high"] / 1000, color=ORANGE, alpha=0.18,
                    linewidth=0, label="Middle 80% of past errors (too narrow in practice)")
    ax.plot(date(history.index.to_series()), history / 1000, color=DEEP, linewidth=2, label="Actual")
    ax.plot(date(ahead["month"]), ahead["per_day"] / 1000, color=ORANGE, linewidth=2.4, label="Forecast")
    ax.set_ylim(0)
    ax.grid(axis="y", color="#E6ECEE")
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.tick_params(axis="y", colors=MUTED)
    ax.legend(frameon=False, loc="upper left", fontsize=9.5)
    fig.suptitle("GLP-1 and tirzepatide items per working day, England (thousands)", x=0.01, ha="left",
                 fontsize=12.5, weight="bold", color=DEEP)
    fig.tight_layout()
    save(fig, "forecast.png")


if __name__ == "__main__":
    for draw in (banner, test_results, areas, forecast):
        draw()
    print("wrote", *sorted(p.name for p in OUT.glob("*.png")))
