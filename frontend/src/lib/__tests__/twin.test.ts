import { describe, expect, it } from "vitest";
import {
  aircraftStatus,
  groupSamples,
  sampleAgent,
  sampleAgents,
  seriesAt,
  type AgentSample,
} from "../twin";
import type { Agent, Aircraft, TwinPayload } from "../../types";

function makeAgent(overrides: Partial<Agent> = {}): Agent {
  return {
    id: "PAX-1",
    count: 1,
    category: "leisure",
    destination: "BLR",
    baggage: true,
    outcome: "boarded",
    boarded_at: 10,
    gate: "GATE-01",
    stages: [],
    points: [
      [0, 0, 0, 0, 0],
      [10, 10, 0, 20, 0],
    ],
    ...overrides,
  };
}

describe("passenger replay interpolation", () => {
  it("interpolates between recorded keyframes", () => {
    const sample = sampleAgent(makeAgent(), 5);
    expect(sample).not.toBeNull();
    expect(sample?.x).toBe(5);
    expect(sample?.z).toBe(10);
    expect(sample?.phase).toBe(0);
  });

  it("does not show a passenger before the first recorded point", () => {
    expect(sampleAgent(makeAgent(), -0.1)).toBeNull();
  });

  it("hides a passenger once boarding is recorded", () => {
    expect(sampleAgent(makeAgent(), 9.5)).not.toBeNull();
    expect(sampleAgent(makeAgent(), 10.1)).toBeNull();
  });

  it("samples every visible passenger", () => {
    const twin = {
      agents: [
        makeAgent({ id: "A" }),
        makeAgent({ id: "B" }),
        makeAgent({ id: "C", points: [[100, 0, 0, 0, 0], [110, 0, 0, 0, 0]], boarded_at: null }),
      ],
    } as unknown as TwinPayload;
    const samples = sampleAgents(twin, 5);
    expect(samples.map((row) => row.agent.id)).toEqual(["A", "B"]);
  });
});

describe("visual aggregation", () => {
  function sample(index: number, phase = 1): AgentSample {
    return {
      agent: makeAgent({ id: `PAX-${index}` }),
      x: 0.5,
      y: 0,
      z: 0.5,
      phase,
    };
  }

  it("preserves the exact passenger count when grouping", () => {
    const samples = Array.from({ length: 12 }, (_, index) => sample(index));
    const groups = groupSamples(samples, 5);
    expect(groups).toHaveLength(3);
    expect(groups.reduce((sum, row) => sum + row.count, 0)).toBe(12);
    expect(groups.every((row) => row.count === 5 || row.count === 2)).toBe(true);
    expect(groups.flatMap((row) => row.members)).toHaveLength(12);
  });

  it("keeps 1:1 agents when the factor is one", () => {
    const samples = Array.from({ length: 4 }, (_, index) => sample(index));
    const groups = groupSamples(samples, 1);
    expect(groups).toHaveLength(4);
    expect(groups[0].count).toBe(1);
    expect(groups[0].members[0].agent.id).toBe("PAX-0");
  });

  it("does not merge different phases", () => {
    const groups = groupSamples([sample(1, 1), sample(2, 3)], 5);
    expect(groups).toHaveLength(2);
    expect(new Set(groups.map((row) => row.phase))).toEqual(new Set([1, 3]));
  });
});

describe("series and aircraft state", () => {
  const twin = {
    series: {
      bucket_minutes: 1,
      times: [0, 1, 2],
      series: { in_airport: [5, 7, 9] },
    },
  } as unknown as TwinPayload;

  it("reads the last sampled bucket at or before the timestamp", () => {
    expect(seriesAt(twin, "in_airport", 0)).toBe(5);
    expect(seriesAt(twin, "in_airport", 1.4)).toBe(7);
    expect(seriesAt(twin, "in_airport", 99)).toBe(9);
    expect(seriesAt(twin, "missing", 1)).toBeNull();
  });

  it("derives aircraft status only from recorded windows", () => {
    const aircraft = {
      visible_from: 10,
      visible_to: 40,
      boarding_start: 20,
      boarding_close: 35,
      departure: 40,
    } as unknown as Aircraft;
    expect(aircraftStatus(aircraft, 15)).toBe("At stand");
    expect(aircraftStatus(aircraft, 25)).toBe("Boarding");
    expect(aircraftStatus(aircraft, 37)).toBe("Ready for departure");
    expect(aircraftStatus(aircraft, 41)).toBe("Departed (schedule)");
  });
});
