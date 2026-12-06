import type {
  Agent,
  Aircraft,
  FacilityPlacement,
  TwinEvent,
  TwinPayload,
} from "../types";

export const PHASE = {
  walk: 0,
  queue: 1,
  service: 2,
  wait: 3,
  board: 4,
  blocked: 5,
} as const;

export const PHASE_LABEL: Record<number, string> = {
  0: "Walking",
  1: "In queue",
  2: "In service",
  3: "Waiting",
  4: "Boarding",
  5: "Blocked upstream",
};

export interface AgentSample {
  agent: Agent;
  x: number;
  y: number;
  z: number;
  phase: number;
}

export interface AgentGroup {
  key: string;
  count: number;
  x: number;
  y: number;
  z: number;
  phase: number;
  members: AgentSample[];
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value));
}

export function sampleAgent(agent: Agent, minute: number): AgentSample | null {
  const points = agent.points;
  if (!points.length) return null;
  if (minute < points[0][0] - 1e-6) return null;
  if (agent.boarded_at !== null && minute >= agent.boarded_at + 0.08) return null;
  let low = 0;
  let high = points.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (points[middle][0] <= minute) low = middle;
    else high = middle - 1;
  }
  const current = points[low];
  const next = points[Math.min(low + 1, points.length - 1)];
  const span = next[0] - current[0];
  const fraction = span > 1e-9 ? clamp((minute - current[0]) / span, 0, 1) : 0;
  return {
    agent,
    x: current[1] + (next[1] - current[1]) * fraction,
    y: current[2] + (next[2] - current[2]) * fraction,
    z: current[3] + (next[3] - current[3]) * fraction,
    phase: current[4],
  };
}

export function sampleAgents(twin: TwinPayload, minute: number): AgentSample[] {
  const samples: AgentSample[] = [];
  for (const agent of twin.agents) {
    const sample = sampleAgent(agent, minute);
    if (sample) samples.push(sample);
  }
  return samples;
}

/**
 * Visual grouping only. Every rendered group is built from real passenger
 * samples and its count is the exact sum of the passengers it represents.
 * Grouping never changes a metric or a track.
 */
export function groupSamples(
  samples: AgentSample[],
  factor: number,
): AgentGroup[] {
  const size = Math.max(1, Math.round(factor));
  if (size === 1) {
    return samples.map((sample) => ({
      key: sample.agent.id,
      count: sample.agent.count,
      x: sample.x,
      y: sample.y,
      z: sample.z,
      phase: sample.phase,
      members: [sample],
    }));
  }
  const cellSize = 2.6;
  const buckets = new Map<string, AgentSample[]>();
  for (const sample of samples) {
    const key = `${sample.phase}:${Math.floor(sample.x / cellSize)}:${Math.floor(
      sample.z / cellSize,
    )}`;
    const bucket = buckets.get(key);
    if (bucket) bucket.push(sample);
    else buckets.set(key, [sample]);
  }
  const groups: AgentGroup[] = [];
  for (const [key, bucket] of buckets) {
    for (let index = 0; index < bucket.length; index += size) {
      const members = bucket.slice(index, index + size);
      const count = members.reduce((sum, row) => sum + row.agent.count, 0);
      const x = members.reduce((sum, row) => sum + row.x, 0) / members.length;
      const y = members.reduce((sum, row) => sum + row.y, 0) / members.length;
      const z = members.reduce((sum, row) => sum + row.z, 0) / members.length;
      groups.push({
        key: `${key}:${index}`,
        count,
        x,
        y,
        z,
        phase: members[0].phase,
        members,
      });
    }
  }
  return groups;
}

export function seriesAt(
  twin: TwinPayload,
  key: string,
  minute: number,
): number | null {
  const times = twin.series.times;
  const values = twin.series.series[key];
  if (!values || !times.length) return null;
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (times[middle] <= minute) low = middle;
    else high = middle - 1;
  }
  const value = values[low];
  return value === null || value === undefined ? null : value;
}

export function aircraftActive(aircraft: Aircraft, minute: number): boolean {
  return minute >= aircraft.visible_from && minute < aircraft.visible_to;
}

export function aircraftStatus(aircraft: Aircraft, minute: number): string {
  if (aircraft.boarding_start !== null && minute < aircraft.boarding_start) {
    return "At stand";
  }
  if (aircraft.boarding_close !== null && minute < aircraft.boarding_close) {
    return "Boarding";
  }
  if (minute < aircraft.departure) return "Ready for departure";
  return "Departed (schedule)";
}

export interface FacilityRuntime {
  facility: FacilityPlacement;
  queueLength: number | null;
  queueKey: string | null;
  occupant: string | null;
  areaOccupancy: number | null;
  areaCapacity: number | null;
  aircraft: Aircraft | null;
  severity: "ok" | "warn" | "critical";
  utilisation: number | null;
  served: number | null;
}

export function facilityRuntime(
  twin: TwinPayload,
  facilityId: string,
  minute: number,
): FacilityRuntime | null {
  const facility = twin.layout.facilities.find(
    (row) => row.facility_id === facilityId,
  );
  if (!facility) return null;
  const metric = twin.facility_metrics.find(
    (row) => row.facility_id === facilityId,
  );
  const channel = twin.channels.find((row) => row.facility_id === facilityId);
  const occupant =
    channel?.intervals.find((row) => minute >= row[0] && minute < row[1])?.[2] ??
    null;
  const queueKey =
    facility.facility_type === "check_in_counter"
      ? "check_in_queue"
      : facility.facility_type === "security_lane"
        ? "security_queue"
        : null;
  const queueLength = queueKey ? seriesAt(twin, queueKey, minute) : null;
  const areaOccupancy =
    facility.facility_type === "waiting_area"
      ? seriesAt(twin, "waiting_area", minute)
      : null;
  const aircraft =
    facility.facility_type === "gate"
      ? (twin.aircraft.find(
          (row) =>
            row.gate_id === facilityId && aircraftActive(row, minute),
        ) ?? null)
      : null;

  let severity: FacilityRuntime["severity"] = "ok";
  if (facility.facility_type === "waiting_area" && areaOccupancy !== null) {
    const ratio = areaOccupancy / Math.max(1, facility.capacity);
    severity = ratio >= 0.98 ? "critical" : ratio >= 0.8 ? "warn" : "ok";
  } else if (queueLength !== null && facility.capacity_unit === "passengers/hour") {
    const threshold = facility.facility_type === "security_lane" ? 12 : 8;
    severity =
      queueLength >= threshold * 2
        ? "critical"
        : queueLength >= threshold
          ? "warn"
          : "ok";
  }
  return {
    facility,
    queueLength,
    queueKey,
    occupant,
    areaOccupancy,
    areaCapacity:
      facility.facility_type === "waiting_area" ? facility.capacity : null,
    aircraft,
    severity,
    utilisation: metric?.utilisation ?? null,
    served: metric?.served ?? null,
  };
}

export function overallStatus(
  twin: TwinPayload,
  minute: number,
): { label: string; tone: "ok" | "warn" | "critical" } {
  const blocked = seriesAt(twin, "blocked", minute) ?? 0;
  if (blocked > 0) return { label: "Capacity constrained", tone: "critical" };
  const units = twin.meta.facility_counts;
  const checkInQueue = seriesAt(twin, "check_in_queue", minute) ?? 0;
  const securityQueue = seriesAt(twin, "security_queue", minute) ?? 0;
  const checkInWarn = checkInQueue >= 8 * Math.max(1, units.check_in_counter ?? 1);
  const securityWarn =
    securityQueue >= 12 * Math.max(1, units.security_lane ?? 1);
  if (checkInWarn || securityWarn) return { label: "Congested", tone: "warn" };
  return { label: "Nominal", tone: "ok" };
}

export function eventAt(
  events: TwinEvent[],
  minute: number,
): TwinEvent | null {
  let current: TwinEvent | null = null;
  for (const event of events) {
    if (event.t <= minute) current = event;
    else break;
  }
  return current;
}

export const OUTCOME_ORDER = [
  "boarded",
  "late_boarding",
  "no_seat",
  "no_gate",
  "no_scheduled_flight",
  "not_processed",
] as const;

export function outcomeRows(kpis: TwinPayload["kpis"], limit = 6) {
  return Object.entries(kpis.outcomes)
    .filter(([, value]) => value > 0)
    .sort((left, right) => right[1] - left[1])
    .slice(0, limit);
}
