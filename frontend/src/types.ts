export type GameStatus = "ready" | "running" | "paused" | "completed";

export type ColumnValue = string | number;

export interface Economy {
  currency: string;
  starting_capital: number;
  capital_spent: number;
  operating_cost_accrued: number;
  operating_minutes: number;
  available_budget: number;
}

export interface ScenarioInfo {
  id: string;
  name: string;
  description: string;
  airport_code: string;
  airport_name: string;
  start_time: string;
  duration_hours: number;
}

export interface FacilityRow {
  facility_type: string;
  display_name: string;
  units: number;
  facility_ids: string[];
  capacity: number;
  capacity_unit: string;
  capacity_kind: string;
  capacity_per_unit: number;
  operating_cost_per_hour: number;
  construction_cost_per_unit: number;
  upgrade_supported: boolean;
  upgrade_cost: number;
}

export interface CatalogRow {
  facility_type: string;
  display_name: string;
  description: string;
  capacity_kind: string;
  capacity_unit: string;
  capacity_per_unit: number;
  construction_cost_per_unit: number;
  operating_cost_per_hour_per_unit: number;
  max_units: number;
  upgrade_supported: boolean;
  upgrade_cost: number;
  max_capacity_per_unit: number;
  prerequisite: string | null;
}

export interface FacilityMetric {
  units: number;
  capacity_per_hour: number;
  busy_channel_minutes: number;
  available_channel_minutes: number;
  utilisation: number | null;
}

export interface WaitMetric {
  count: number;
  mean: number | null;
  median: number | null;
  p95: number | null;
  max: number | null;
}

export interface FlightRow {
  flight_id: string;
  destination: string;
  scheduled_departure: string;
  gate_id: string | null;
  seat_capacity: number;
  eligible: number;
  boarded: number;
  load_factor: number | null;
  status: string;
  boarding_minutes_before_departure: number | null;
  still_processing_at_close: number;
}

export interface GateSummary {
  allocated_flights: number;
  unallocated_flights: string[];
  gate_count: number;
  gate_ids: string[];
  utilisation: number | null;
  conflict_count: number;
}

export interface Metrics {
  flow: {
    passengers: Record<string, number>;
    completion_rates: Record<string, number>;
    waiting_times_minutes: Record<string, WaitMetric>;
    facilities: Record<string, FacilityMetric>;
    queues: Record<string, { max_length: number; mean_length: number; final_length: number }>;
    waiting_area: {
      capacity: number;
      occupancy_at_horizon: number;
      max_occupancy: number;
      blocking_events: number;
      blocked_at_horizon: number;
      capacity_violations: number;
    };
    capacities: Record<string, number>;
  };
  flights: {
    gates: GateSummary;
    flight_rows: FlightRow[];
    load_factor: number | null;
    seats_offered: number;
    boarded: number;
    outcomes: Record<string, number>;
    scheduled_flights: number;
    boarding: {
      flights_with_passengers: number;
      flights_without_passengers: number;
      last_boarded_at: string | null;
    };
  };
  end_to_end: Record<string, number>;
  costs: Record<string, number | string>;
  flow_fingerprint: string;
  boarding_fingerprint: string;
}

export interface Bottleneck {
  area: string;
  reason: string;
  metric: string | null;
  value: number;
}

export interface Playback {
  arrived: number;
  post_security: number;
  boarded: number;
  in_processing: number;
}

export interface GameSnapshot {
  game_id: string;
  scenario: ScenarioInfo;
  status: GameStatus;
  clock_minutes: number;
  economy: Economy;
  facilities: FacilityRow[];
  catalog: CatalogRow[];
  metrics: Metrics | null;
  bottleneck: Bottleneck | null;
  playback: Playback;
  baseline: {
    economy: Economy;
    capacity_by_type: Record<string, number>;
    facilities: FacilityRow[];
  };
  actions_log: Array<{ action: string; [key: string]: unknown }>;
}

export interface ScenarioFlight {
  flight_id: string;
  destination: string;
  scheduled_departure: string;
  seat_capacity: number;
}

export interface ScenarioFacilitySeed {
  facility_type: string;
  units: number;
}

export interface ScenarioListItem {
  id: string;
  name: string;
  description: string;
  airport_code: string | null;
  duration_hours: number;
  starting_capital_inr?: number | null;
  initial_facilities?: ScenarioFacilitySeed[];
  flights?: ScenarioFlight[];
}

export interface PreviewResult {
  valid: boolean;
  error: string | null;
  facility_type: string;
  units: number;
  capex: number;
  available_budget: number;
  available_budget_after: number | null;
  operating_cost_per_hour_after?: number;
}
