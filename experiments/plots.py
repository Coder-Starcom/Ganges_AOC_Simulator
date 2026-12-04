"""Publication-quality plots built only from saved experiment results.

Every figure reads the aggregated summary (and, for the per-seed figure, the
raw run records) written by :mod:`experiments.aggregate`. No value is typed in
by hand, so a figure cannot disagree with the saved results.

Rendering rules
---------------
* The x axis is the demand condition.
* When a configuration has more than one budget condition, each budget gets its
  own panel and service conditions are held at the first one. When it has one
  budget and several service conditions, each service gets a panel. When both
  are single, there is one panel. The complete cross-product remains available
  in ``derived/summary.json`` and ``derived/summary.csv``.
* Error bars and ribbons are the 95% confidence interval of the mean across
  evaluation seeds, computed in the aggregation step.
* Titles state that the data is synthetic, because it is.
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from experiments.config import ExperimentConfig  # noqa: E402

POLICY_LABELS = {
    "no_investment": "No investment",
    "greedy_bottleneck": "Greedy bottleneck",
    "optimiser": "Optimiser",
}
POLICY_COLORS = {
    "no_investment": "#6b7280",
    "greedy_bottleneck": "#d97706",
    "optimiser": "#1d4ed8",
}
DPI = 200


def _style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": DPI,
            "savefig.dpi": DPI,
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.labelsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linewidth": 0.6,
            "legend.frameon": False,
            "legend.fontsize": 8,
            "figure.constrained_layout.use": True,
        }
    )


def _facets(config: ExperimentConfig) -> tuple[str | None, list[str]]:
    if len(config.budget_conditions) > 1:
        return "budget", [condition.id for condition in config.budget_conditions]
    if len(config.service_conditions) > 1:
        return "service", [condition.id for condition in config.service_conditions]
    return None, [config.service_conditions[0].id]


def _group(
    summary: dict,
    demand_id: str,
    budget_id: str,
    service_id: str,
    policy: str,
) -> dict | None:
    for row in summary.get("groups", []):
        if (
            row["demand_condition"]["id"] == demand_id
            and row["budget_condition"]["id"] == budget_id
            and row["service_condition"]["id"] == service_id
            and row["policy"] == policy
        ):
            return row
    return None


def _value(row: dict | None, metric: str, field: str = "mean") -> float | None:
    if row is None:
        return None
    stats = row["metrics"].get(metric, {})
    return stats.get(field)


def _panel_title(config: ExperimentConfig, factor: str | None, facet_id: str) -> str:
    if factor == "budget":
        amount = next(
            item.amount for item in config.budget_conditions if item.id == facet_id
        )
        return f"Budget INR {amount:,.0f}"
    if factor == "service":
        label = next(
            item.label for item in config.service_conditions if item.id == facet_id
        )
        return label
    return ""


def _new_axes(config: ExperimentConfig, n: int, width: float = 7.4, height: float = 3.6):
    fig, axes = plt.subplots(1, n, figsize=(width, height), sharey=True, squeeze=False)
    return fig, list(axes[0])


def _millions(value: float, _pos: int) -> str:
    millions = value / 1e6
    if millions == 0:
        return "0"
    if millions < 1:
        return f"{millions:.2f}".rstrip("0").rstrip(".") + "M"
    return f"{millions:.1f}".rstrip("0").rstrip(".") + "M"


def _save(fig, path: Path, written: list[Path]) -> None:
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    written.append(path)


def _grouped_bars(
    config: ExperimentConfig,
    summary: dict,
    metric: str,
    ylabel: str,
    title: str,
    path: Path,
    written: list[Path],
) -> None:
    factor, facet_ids = _facets(config)
    demands = config.demand_conditions
    policies = [policy for policy in config.policies if policy in POLICY_LABELS]
    if not demands or not policies:
        return
    service_hold = config.service_conditions[0].id
    budget_hold = config.budget_conditions[0].id
    fig, axes = _new_axes(config, len(facet_ids))
    width = 0.8 / max(len(policies), 1)
    x = np.arange(len(demands))
    for axis, facet_id in zip(axes, facet_ids):
        budget_id = facet_id if factor == "budget" else budget_hold
        service_id = facet_id if factor == "service" else service_hold
        for index, policy in enumerate(policies):
            means, errors = [], []
            for demand in demands:
                row = _group(summary, demand.id, budget_id, service_id, policy)
                mean = _value(row, metric)
                error = _value(row, metric, "ci95_half_width")
                means.append(mean if mean is not None else np.nan)
                errors.append(error if error is not None else 0.0)
            axis.bar(
                x + (index - (len(policies) - 1) / 2) * width,
                means,
                width=width,
                yerr=errors,
                capsize=2,
                color=POLICY_COLORS[policy],
                label=POLICY_LABELS[policy],
            )
        axis.set_xticks(x)
        axis.set_xticklabels([demand.id for demand in demands])
        axis.set_xlabel("Demand condition")
        axis.set_title(_panel_title(config, factor, facet_id))
    axes[0].set_ylabel(ylabel)
    axes[0].legend(loc="best")
    fig.suptitle(f"{title} — synthetic simulation data", fontsize=10)
    _save(fig, path, written)


def _objective_vs_demand(
    config: ExperimentConfig,
    summary: dict,
    path: Path,
    written: list[Path],
) -> None:
    factor, facet_ids = _facets(config)
    policies = [policy for policy in config.policies if policy in POLICY_LABELS]
    service_hold = config.service_conditions[0].id
    budget_hold = config.budget_conditions[0].id
    fig, axes = _new_axes(config, len(facet_ids))
    x = np.arange(len(config.demand_conditions))
    for axis, facet_id in zip(axes, facet_ids):
        budget_id = facet_id if factor == "budget" else budget_hold
        service_id = facet_id if factor == "service" else service_hold
        for policy in policies:
            means, errors = [], []
            for demand in config.demand_conditions:
                row = _group(summary, demand.id, budget_id, service_id, policy)
                means.append(_value(row, "objective") or np.nan)
                errors.append(_value(row, "objective", "ci95_half_width") or 0.0)
            axis.errorbar(
                x,
                means,
                yerr=errors,
                marker="o",
                markersize=4,
                linewidth=1.4,
                capsize=2,
                color=POLICY_COLORS[policy],
                label=POLICY_LABELS[policy],
            )
        axis.set_xticks(x)
        axis.set_xticklabels([demand.id for demand in config.demand_conditions])
        axis.set_xlabel("Demand condition")
        axis.set_title(_panel_title(config, factor, facet_id))
    axes[0].set_ylabel("Objective (INR)")
    axes[0].legend(loc="best")
    fig.suptitle("Objective under varying demand — synthetic simulation data", fontsize=10)
    _save(fig, path, written)


def _capex_vs_performance(
    config: ExperimentConfig,
    summary: dict,
    path: Path,
    written: list[Path],
) -> None:
    factor, facet_ids = _facets(config)
    policies = [policy for policy in config.policies if policy in POLICY_LABELS]
    service_hold = config.service_conditions[0].id
    budget_hold = config.budget_conditions[0].id
    markers = {"low": "o", "base": "s", "peak": "^"}
    fig, axes = _new_axes(config, len(facet_ids))
    for axis, facet_id in zip(axes, facet_ids):
        budget_id = facet_id if factor == "budget" else budget_hold
        service_id = facet_id if factor == "service" else service_hold
        for policy in policies:
            for demand in config.demand_conditions:
                row = _group(summary, demand.id, budget_id, service_id, policy)
                capex = _value(row, "capital_expenditure")
                objective = _value(row, "objective")
                if capex is None or objective is None:
                    continue
                axis.errorbar(
                    [capex],
                    [objective],
                    yerr=[_value(row, "objective", "ci95_half_width") or 0.0],
                    linestyle="none",
                    marker=markers.get(demand.id, "o"),
                    markersize=5,
                    capsize=2,
                    color=POLICY_COLORS[policy],
                )
                axis.annotate(
                    demand.id,
                    (capex, objective),
                    textcoords="offset points",
                    xytext=(4, 4),
                    fontsize=6,
                    color="#374151",
                )
        axis.set_xlabel("Capital expenditure (INR)")
        axis.set_title(_panel_title(config, factor, facet_id))
        axis.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(_millions))
    axes[0].set_ylabel("Objective (INR)")
    policy_handles = [
        plt.Line2D([], [], color=POLICY_COLORS[policy], marker="o", linestyle="none",
                   markersize=5, label=POLICY_LABELS[policy])
        for policy in policies
    ]
    demand_handles = [
        plt.Line2D([], [], color="#374151", marker=markers.get(demand.id, "o"),
                   linestyle="none", markersize=5, label=f"Demand: {demand.id}")
        for demand in config.demand_conditions
    ]
    axes[0].legend(handles=policy_handles + demand_handles, loc="best", ncol=2)
    fig.suptitle(
        "Infrastructure investment versus performance — synthetic simulation data",
        fontsize=10,
    )
    _save(fig, path, written)


def _seed_distribution(
    config: ExperimentConfig,
    raw_records: list[dict],
    path: Path,
    written: list[Path],
) -> None:
    factor, facet_ids = _facets(config)
    policies = [policy for policy in config.policies if policy in POLICY_LABELS]
    service_hold = config.service_conditions[0].id
    budget_hold = config.budget_conditions[0].id
    demands = config.demand_conditions
    fig, axes = _new_axes(config, len(facet_ids), height=3.8)
    for axis, facet_id in zip(axes, facet_ids):
        budget_id = facet_id if factor == "budget" else budget_hold
        service_id = facet_id if factor == "service" else service_hold
        positions = []
        data = []
        colors = []
        tick_positions = []
        tick_labels = []
        offset = 0.0
        for demand_index, demand in enumerate(demands):
            for policy_index, policy in enumerate(policies):
                values = [
                    float(record["metrics"]["objective"])
                    for record in raw_records
                    if record.get("status") == "ok"
                    and isinstance(record.get("metrics"), dict)
                    and record.get("policy") == policy
                    and record.get("demand_condition", {}).get("id") == demand.id
                    and record.get("budget_condition", {}).get("id") == budget_id
                    and record.get("service_condition", {}).get("id") == service_id
                    and record["metrics"].get("objective") is not None
                ]
                if not values:
                    continue
                positions.append(demand_index * (len(policies) + 1) + policy_index)
                data.append(values)
                colors.append(POLICY_COLORS[policy])
            tick_positions.append(demand_index * (len(policies) + 1))
            tick_labels.append(demand.id)
        if not data:
            continue
        box = axis.boxplot(
            data,
            positions=positions,
            widths=0.55,
            patch_artist=True,
            showfliers=True,
            medianprops={"color": "#111827", "linewidth": 1.0},
        )
        for patch, color in zip(box["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.55)
        # Overlay every seed value so individual realisations stay visible.
        for position, values, color in zip(positions, data, colors):
            offsets = np.linspace(-0.14, 0.14, len(values)) if len(values) > 1 else [0.0]
            axis.scatter(
                [position + offset for offset in offsets],
                values,
                s=10,
                color=color,
                edgecolor="#111827",
                linewidth=0.3,
                alpha=0.9,
                zorder=3,
            )
        axis.set_xticks(tick_positions)
        axis.set_xticklabels(tick_labels)
        axis.set_xlabel("Demand condition")
        axis.set_title(_panel_title(config, factor, facet_id))
    axes[0].set_ylabel("Objective per seed (INR)")
    handles = [
        plt.Line2D([], [], color=POLICY_COLORS[policy], marker="s", linestyle="none",
                   markersize=6, label=POLICY_LABELS[policy])
        for policy in policies
    ]
    axes[0].legend(handles=handles, loc="best")
    fig.suptitle(
        "Optimisation performance across evaluation seeds — synthetic simulation data",
        fontsize=10,
    )
    _save(fig, path, written)


def generate_all_plots(
    config: ExperimentConfig,
    summary: dict,
    raw_records: list[dict],
    output_dir: str | Path,
) -> list[Path]:
    """Write every figure supported by the available results; return their paths."""
    _style()
    output_dir = Path(output_dir)
    plots_dir = output_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    _grouped_bars(
        config, summary, "mean_wait_minutes",
        "Mean waiting time (min)", "Mean passenger waiting time",
        plots_dir / "waiting_time.png", written,
    )
    _grouped_bars(
        config, summary, "operating_cost_over_horizon",
        "Operating cost (INR)", "Operating cost over the horizon",
        plots_dir / "operating_cost.png", written,
    )
    _grouped_bars(
        config, summary, "boarded",
        "Passengers boarded", "Passenger throughput",
        plots_dir / "throughput.png", written,
    )
    _grouped_bars(
        config, summary, "completion_rate",
        "Completion rate", "Processing completion rate",
        plots_dir / "completion_rate.png", written,
    )
    _objective_vs_demand(config, summary, plots_dir / "objective_vs_demand.png", written)
    _capex_vs_performance(config, summary, plots_dir / "capex_vs_performance.png", written)
    _seed_distribution(config, raw_records, plots_dir / "objective_by_seed.png", written)

    if written:
        index_path = plots_dir / "index.csv"
        with index_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["file", "source"])
            for path in written:
                writer.writerow([path.name, "derived/summary.json + raw/runs.jsonl"])
        written.append(index_path)
    return written
