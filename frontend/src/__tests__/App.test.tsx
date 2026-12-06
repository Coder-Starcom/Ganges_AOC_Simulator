import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import type { ScenarioSummary } from "../types";

const SCENARIO: ScenarioSummary = {
  scenario_id: "ideal_morning",
  name: "05:30 - The First Wave",
  description: "Synthetic dawn scenario.",
  playable: true,
  kind: "flow_and_flights",
  simulation: {
    start_time: "2026-06-01T05:30:00+00:00",
    duration_hours: 8,
    time_step_minutes: 5,
  },
  duration_minutes: 480,
  random_seed: 731,
  demand_intensity: 1.6,
  starting_capital_inr: 25_000_000,
  facility_units: { check_in_counter: 3, security_lane: 1, gate: 5 },
  route_count: 10,
  overrides_supported: { facility_units: true },
};

function respond(body: unknown): Promise<Response> {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

beforeEach(() => {
  window.location.hash = "#/overview";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/health")) return respond({ status: "ok" });
      if (url.includes("/api/research/scenarios")) return respond([SCENARIO]);
      if (url.includes("/api/research/runs")) return respond([]);
      if (url.includes("/api/research/experiments")) return respond([]);
      return respond({ detail: "not found" });
    }),
  );
});

describe("research workstation shell", () => {
  it("shows all seven workspaces and an honest empty state", async () => {
    render(<App />);
    expect(await screen.findByText("No completed runs yet")).toBeInTheDocument();
    for (const label of [
      "Overview",
      "Digital twin",
      "Scenarios",
      "Experiments",
      "Optimisation",
      "Results",
      "Documentation",
    ]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }
    expect(screen.getByText("API connected")).toBeInTheDocument();
  });

  it("has no live pause control because runs are batch-completed", async () => {
    render(<App />);
    await screen.findByText("No completed runs yet");
    expect(screen.queryByLabelText(/pause live/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/live simulation/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /play replay/i })).not.toBeInTheDocument();
  });

  it("navigates to the digital twin workspace without a run", async () => {
    render(<App />);
    await screen.findByText("No completed runs yet");
    fireEvent.click(screen.getByRole("button", { name: "Digital twin" }));
    const empty = await screen.findAllByText("No run loaded");
    expect(empty.length).toBeGreaterThan(0);
    expect(screen.getAllByText("Airport digital twin").length).toBeGreaterThan(0);
  });

  it("surfaces scenario controls backed by the API", async () => {
    render(<App />);
    await screen.findByText("No completed runs yet");
    fireEvent.click(screen.getByRole("button", { name: "Scenarios" }));
    expect(await screen.findByText("Run configuration")).toBeInTheDocument();
    expect(screen.getByText("05:30 - The First Wave")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run this scenario" })).toBeInTheDocument();
  });
});
