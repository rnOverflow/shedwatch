"""Run every strategy in every stress scenario and write results.md and results.json."""

import json
from pathlib import Path
from statistics import median

from shedwatch import runner
from shedwatch.config import KINDS, SCENARIOS, STRATEGIES

# (name in the table, strategy, hard)
VARIANTS = [(name, name, False) for name in STRATEGIES] + [("levels (too hard)", "levels", True)]
STRESS_SCENARIOS = [name for name in SCENARIOS if name != "normal"]


def main(out: Path = Path("."), seeds=(1, 2, 3), normal=10.0, stress=30.0, recovery=10.0) -> None:
    runs = []
    total = len(seeds) * len(STRESS_SCENARIOS) * len(VARIANTS)
    # Seeds outermost, so slow drift of the machine falls on every strategy alike.
    for seed in seeds:
        for scenario in STRESS_SCENARIOS:
            for name, strategy, hard in VARIANTS:
                result = runner.run(strategy, scenario, seed, hard, normal, stress, recovery)
                runs.append({"strategy": strategy, "hard": hard, "scenario": scenario,
                             "seed": seed, **result})
                phases = {"normal": normal, "stress": stress, "recovery": recovery}
                (out / "results.json").write_text(
                    json.dumps({"seeds": list(seeds), "phases": phases, "runs": runs}, indent=1))
                (out / "results.md").write_text(render(runs, seeds, normal, stress, recovery))
                status = "ok" if result["valid"] else "INVALID"
                print(f"{len(runs)}/{total} seed {seed} {scenario} {name}: {status}, "
                      f"lag p99 {result['lag_p99'] * 1000:.0f} ms, "
                      f"max {result['lag_max'] * 1000:.0f} ms"
                      + (f", {result['error']}" if result["error"] else ""), flush=True)


def render(runs: list[dict], seeds, normal: float, stress: float, recovery: float) -> str:
    total = len(seeds) * len(STRESS_SCENARIOS) * len(VARIANTS)
    lines = [
        "# Shedwatch results",
        "",
        "- The service, its capacity and its delays are simulated, and play-first and levels "
        "favour play by rule.",
        f"- Seeds: {', '.join(map(str, seeds))}. Runs done: {len(runs)} of {total}.",
        f"- Each run: {normal:g} s normal, {stress:g} s stress, {recovery:g} s recovery.",
        "- All figures are for the stress phase only, counted by when each request arrived.",
        "- Each figure is the median (min-max) of the valid runs; \"-\" means there is none.",
        "- Play p99 covers successful play requests only.",
        f"- A run is invalid if generator lag p99 is over {runner.MAX_LAG * 1000:g} ms, nothing "
        "was sent, or a task raised. Invalid runs give no figures.",
        "- Worst max lag is the largest dispatch lag in any run of that row, invalid ones included.",
    ]
    header = (["strategy"] + [f"{kind} success %" for kind in KINDS]
              + ["ok/s", "play p99 ms", "invalid runs", "worst max lag ms"])
    for scenario in STRESS_SCENARIOS:
        lines += ["", f"## {scenario}", "", _row(header), _row(["---"] * len(header))]
        for name, strategy, hard in VARIANTS:
            cell = [r for r in runs
                    if (r["scenario"], r["strategy"], r["hard"]) == (scenario, strategy, hard)]
            if not cell:
                continue
            figures = [r["stress"] for r in cell if r["valid"]]
            lines.append(_row(
                [name]
                + [_spread([f["success"][kind] for f in figures], 100, 1) for kind in KINDS]
                + [_spread([f["ok_per_s"] for f in figures]),
                   _spread([f["play_p99"] for f in figures], 1000),
                   f"{len(cell) - len(figures)} of {len(cell)}",
                   f"{max(r['lag_max'] for r in cell) * 1000:.0f}"]))
    return "\n".join(lines) + "\n"


def _spread(values: list, scale: float = 1, places: int = 0) -> str:
    """Median (min-max). Says so when some valid runs had no figure."""
    found = [value * scale for value in values if value is not None]
    if not found:
        return "-"
    mid, low, high = (f"{v:.{places}f}" for v in (median(found), min(found), max(found)))
    partial = f", {len(found)} of {len(values)} runs" if len(found) < len(values) else ""
    return f"{mid} ({low}-{high}){partial}"


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


if __name__ == "__main__":
    main()
