"""Repeatable end-to-end smoke test against a running API.

Start the API first, then:
    .venv/Scripts/python.exe scripts/smoke_game.py --base-url http://127.0.0.1:8000

Prints each observed value so the run is auditable. Exits non-zero on a mismatch.
"""

from __future__ import annotations

import argparse
import sys

import httpx


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"SMOKE FAILED: {message}")
    print(f"  ok  {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--scenario", default="flight_normal")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
        print(f"1. Start scenario {args.scenario!r} at {args.base_url}")
        health = client.get("/api/health")
        check(health.status_code == 200 and health.json()["status"] == "ok", "API health")
        created = client.post("/api/games", json={"scenario_id": args.scenario})
        check(created.status_code == 201, "game created")
        game = created.json()
        game_id = game["game_id"]
        base = f"/api/games/{game_id}"

        print("2. Inspect facilities and budget")
        check(game["status"] == "ready", f"initial status is {game['status']}")
        check(game["economy"]["available_budget"] > 0, f"budget {game['economy']['available_budget']}")
        units = {row["facility_type"]: row["units"] for row in game["facilities"]}
        check(len(units) >= 4, f"facility types: {sorted(units)}")
        check(units["check_in_counter"] >= 1, f"check-in counters: {units['check_in_counter']}")

        print("3. Preview and build one security lane")
        preview = client.post(
            f"{base}/actions/preview",
            json={"facility_type": "security_lane", "units": 1},
        ).json()
        check(preview["valid"] is True, f"preview capex {preview['capex']}")
        before_budget = game["economy"]["available_budget"]
        built = client.post(
            f"{base}/construct", json={"facility_type": "security_lane", "units": 1}
        )
        check(built.status_code == 200, "construction accepted")
        after = built.json()
        check(
            after["economy"]["available_budget"] < before_budget,
            f"budget reduced to {after['economy']['available_budget']}",
        )
        lanes = next(
            row for row in after["facilities"] if row["facility_type"] == "security_lane"
        )
        check(lanes["units"] == units["security_lane"] + 1, f"security lanes: {lanes['units']}")

        print("4. Run the simulation")
        started = client.post(f"{base}/simulate", json={"action": "start"})
        check(started.status_code == 200, "simulation started")
        running = started.json()
        check(running["status"] == "running", "status running")
        metrics = running["metrics"]
        check(metrics is not None, "metrics present")

        print("5. Observe queues, waits and metrics")
        check(running["bottleneck"] is not None, f"bottleneck: {running['bottleneck']['area']}")
        flow = metrics["flow"]
        check(flow["passengers"]["admitted_to_processing"] > 0, "passengers admitted")
        print(
            "  check-in mean {:.3f} min, security mean {:.3f} min, unresolved {}".format(
                flow["waiting_times_minutes"]["check_in"]["mean"],
                flow["waiting_times_minutes"]["security"]["mean"],
                flow["passengers"]["unresolved_at_horizon"],
            )
        )
        advanced = client.post(
            f"{base}/simulate", json={"action": "advance", "minutes": 120}
        ).json()
        check(advanced["clock_minutes"] == 120, f"clock {advanced['clock_minutes']}")
        check(advanced["playback"]["arrived"] > 0, f"playback arrived {advanced['playback']['arrived']}")

        print("6. Inspect flights, gates and boarding")
        flights = metrics["flights"]
        check(flights["scheduled_flights"] > 0, f"scheduled {flights['scheduled_flights']}")
        check(
            flights["gates"]["allocated_flights"] > 0,
            f"gated {flights['gates']['allocated_flights']}",
        )
        check(flights["boarded"] > 0, f"boarded {flights['boarded']}")
        print(
            "  outcomes: "
            + ", ".join(f"{key}={value}" for key, value in flights["outcomes"].items())
        )

        print("7. Reset and confirm the initial state")
        reset = client.post(f"{base}/simulate", json={"action": "reset"}).json()
        check(reset["status"] == "ready", "status ready")
        check(reset["metrics"] is None, "run metrics cleared")
        check(reset["economy"] == game["economy"], "budget restored")
        check(reset["facilities"] == game["facilities"], "facilities restored")
        check(reset["clock_minutes"] == 0, "clock reset")

    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
