"""The manuscript's generated assets must agree with the saved experiment summaries."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PAPER = PROJECT_ROOT / "paper"
GENERATED = PAPER / "generated"
RESULTS = PROJECT_ROOT / "research" / "experiments" / "results"


def macros() -> dict[str, str]:
    text = (GENERATED / "macros.tex").read_text(encoding="utf-8")
    values = {}
    for line in text.splitlines():
        match = re.fullmatch(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def summary(experiment_id: str) -> dict:
    return json.loads(
        (RESULTS / experiment_id / "derived" / "summary.json").read_text(encoding="utf-8")
    )


def cell(main: dict, demand: str, budget: str, policy: str) -> dict:
    for row in main["groups"]:
        if (
            row["demand_condition"]["id"] == demand
            and row["budget_condition"]["id"] == budget
            and row["policy"] == policy
        ):
            return row
    raise AssertionError(f"missing cell {demand}/{budget}/{policy}")


def test_macros_match_saved_summaries():
    values = macros()
    main = summary("main_grid")
    service = summary("service_variability")

    assert values["MainRuns"] == str(main["successful_runs"])
    assert values["ServiceRuns"] == str(service["successful_runs"])

    base_opt = cell(main, "base", "standard", "optimiser")
    assert values["BaseOptObj"] == f"{base_opt['metrics']['objective']['mean']:,.0f}"
    assert values["BaseOptCapex"] == f"{base_opt['metrics']['capital_expenditure']['mean']:,.0f}"
    assert values["BaseOptWait"] == f"{base_opt['metrics']['mean_wait_minutes']['mean']:.2f}"

    peak_greedy = cell(main, "peak", "standard", "greedy_bottleneck")
    assert values["PeakStdGreedyObj"] == f"{peak_greedy['metrics']['objective']['mean']:,.0f}"
    assert values["PeakStdGreedyCapex"] == (
        f"{peak_greedy['metrics']['capital_expenditure']['mean']:,.0f}"
    )

    assert values["MainConfigHash"] == main["config_hash"]
    assert values["ServiceConfigHash"] == service["config_hash"]


def test_generated_table_has_every_cell():
    main = summary("main_grid")
    table = (GENERATED / "main_results.tex").read_text(encoding="utf-8")
    rows = [
        line
        for line in table.splitlines()
        if " & " in line and "Objective (INR)" not in line
    ]
    assert len(rows) == len(main["groups"]) == 18


def test_paper_inputs_and_figures_exist():
    main_tex = (PAPER / "main.tex").read_text(encoding="utf-8")
    for relative in re.findall(r"\\input\{([^}]+)\}", main_tex):
        assert (PAPER / relative).is_file(), relative
    figures = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", main_tex)
    assert len(figures) == 7
    for relative in figures:
        path = PAPER / relative
        assert path.is_file(), relative
        assert path.stat().st_size > 10_000, f"suspiciously small figure: {relative}"


def test_provenance_records_environment_and_hashes():
    text = (GENERATED / "provenance.tex").read_text(encoding="utf-8")
    main = summary("main_grid")
    service = summary("service_variability")
    assert main["config_hash"] in text
    assert service["config_hash"] in text
    assert "python:" in text
    assert "git commit:" in text
