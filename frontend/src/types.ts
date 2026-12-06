export type FacilityType =
  | "check_in_counter"
  | "security_lane"
  | "gate"
  | "waiting_area";

export interface ScenarioSummary {
  scenario_id: string;
  name: string;
  description: string;
  playable: boolean;
  kind: "flow_and_flights" | "flow_only" | "flights_only" | "invalid";
  simulation?: {
    start_time: string;
    duration_hours: number;
    time_step_minutes: number;
  };
  duration_minutes?: number;
  random_seed?: number;
  demand_intensity?: number;
  starting_capital_inr?: number | null;
  facility_units?: Record<string, number>;
  route_count?: number;
  airport?: { code: string; name: string } | null;
  service_variability?: Record<string, number>;
  overrides_supported?: Record<string, boolean>;
}

export interface FacilityCatalogEntry {
  display_name: string;
  description: string;
  capacity_unit: string;
  capacity_per_unit: number;
  construction_cost_per_unit: number;
  operating_cost_per_hour_per_unit: number;
  max_units: number;
  upgrade_supported: boolean;
  upgrade_capacity_step: number;
  max_capacity_per_unit: number;
  upgrade_cost: number;
}

export interface FacilityCatalog {
  catalog_version: number;
  currency: string;
  note: string;
  facility_types: Record<FacilityType, FacilityCatalogEntry>;
}

export interface ScenarioDetail extends ScenarioSummary {
  config: Record<string, unknown>;
  facility_catalog: FacilityCatalog;
}

export interface Kpis {
  admitted: number;
  completed_processing: number;
  unresolved: number;
  completion_rate: number | null;
  boarded: number;
  boarded_share_of_admitted: number | null;
  outcomes: Record<string, number>;
  mean_check_in_wait: number | null;
  mean_security_wait: number | null;
  p95_check_in_wait: number | null;
  p95_security_wait: number | null;
  pooled_mean_wait: number | null;
  waiting_passengers: number;
  max_check_in_queue: number;
  max_security_queue: number;
  mean_check_in_queue: number;
  mean_security_queue: number;
  waiting_area_capacity: number;
  waiting_area_occupancy: number;
  waiting_area_max_occupancy: number;
  blocking_events: number;
  flights_scheduled: number;
  flights_operated: number;
  flights_unallocated: number;
  gate_utilisation: number | null;
  gate_conflicts: number;
  seats_offered: number;
  load_factor: number | null;
  operating_cost_per_hour: number;
  capital_spent: number;
  currency: string;
}

export interface RunSummary {
  id: string;
  status: "completed";
  label: string;
  created_at: string;
  scenario_id: string;
  scenario_name: string;
  seed: number;
  config: {
    seed: number;
    demand_intensity: number;
    duration_minutes: number;
    starting_capital_inr: number | null;
    facility_units: Record<string, number>;
    service_variability: Record<string, number>;
    materialised_from_job?: string;
    optimisation_plan?: Record<string, unknown>;
  };
  kpis: Kpis;
  meta: TwinMeta;
  assumptions: Assumptions;
}

export interface TwinMeta {
  scenario_id: string;
  scenario_name: string;
  description: string;
  seed: number;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  airport_code: string;
  airport_name: string;
  flow_fingerprint: string;
  boarding_fingerprint: string;
  passenger_count: number;
  agent_count: number;
  facility_counts: Record<string, number>;
  phases: Record<string, string>;
}

export interface Assumptions {
  spatial: string[];
  aircraft: string[];
  not_modelled: string[];
}

export interface QueueZone {
  centre_x: number;
  origin_z: number;
  columns: number;
  column_spacing: number;
  row_spacing: number;
  max_slots: number;
}

export interface FacilityPlacement {
  facility_id: string;
  facility_type: FacilityType;
  label: string;
  position: [number, number, number];
  capacity: number;
  capacity_unit: string;
  operating_cost_per_hour: number;
  upgrade_level: number;
  queue_zone?: QueueZone;
  door?: [number, number, number];
  stand?: [number, number, number];
  zone_index?: number;
}

export interface TwinLayout {
  units: string;
  site: {
    half_size: number;
    terminal: {
      min_x: number;
      max_x: number;
      min_z: number;
      max_z: number;
      height: number;
    };
    apron: { min_z: number; max_z: number };
  };
  entrance: [number, number, number];
  queue_zones: Record<string, QueueZone>;
  facilities: FacilityPlacement[];
  gates: FacilityPlacement[];
  walkways: Record<string, { kind: string; points: number[][] }>;
  notes: string[];
}

export interface SeriesPayload {
  bucket_minutes: number;
  times: number[];
  series: Record<string, (number | null)[]>;
}

export interface AgentStage {
  stage: string;
  facility: string | null;
  queued_at?: number;
  service_started?: number | null;
  service_completed?: number | null;
  entered_at?: number;
  wait_minutes: number | null;
}

export interface Agent {
  id: string;
  count: number;
  category: string;
  destination: string;
  baggage: boolean;
  outcome: string;
  boarded_at: number | null;
  gate: string | null;
  stages: AgentStage[];
  /** [minute, x, y, z, phase] */
  points: [number, number, number, number, number][];
}

export interface Aircraft {
  flight_id: string;
  destination: string;
  gate_id: string;
  gate_position: [number, number, number];
  stand: [number, number, number];
  door: [number, number, number];
  visible_from: number;
  visible_to: number;
  gate_released: number | null;
  departure: number;
  boarding_start: number | null;
  boarding_close: number | null;
  seats: number;
  boarded: number;
  load_factor: number | null;
  status: string;
}

export interface ChannelIntervals {
  facility_id: string;
  intervals: [number, number, string][];
}

export interface FacilityMetric {
  facility_id: string;
  facility_type: FacilityType;
  capacity: number;
  upgrade_level: number;
  operating_cost_per_hour: number;
  served: number;
  busy_minutes: number;
  utilisation: number | null;
}

export interface TwinEvent {
  t: number;
  kind: "info" | "warn" | "critical";
  title: string;
  detail: string;
  metric?: string;
  value?: number;
}

export interface TwinPayload {
  run: RunSummary;
  kpis: Kpis;
  meta: TwinMeta;
  layout: TwinLayout;
  series: SeriesPayload;
  agents: Agent[];
  aircraft: Aircraft[];
  channels: ChannelIntervals[];
  facility_metrics: FacilityMetric[];
  events: TwinEvent[];
  assumptions: Assumptions;
  presentation: {
    engine_is_source_of_truth: boolean;
    positions_are_derived: boolean;
    aggregation_supported: boolean;
    replay_only: boolean;
    notes: string[];
  };
}

export interface MetricStat {
  mean: number | null;
  sd: number | null;
  min: number | null;
  max: number | null;
  ci95_low: number | null;
  ci95_high: number | null;
  n: number;
}

export interface ExperimentGroup {
  policy: "no_investment" | "greedy_bottleneck" | "optimiser";
  demand_condition: { id: string; demand_intensity: number; label: string };
  budget_condition: { id: string; amount: number };
  service_condition: { id: string; label?: string };
  metrics: Record<string, MetricStat>;
  plans?: Record<string, unknown>;
  run_keys?: string[];
  seeds?: number[];
}

export interface ExperimentComparison {
  policy?: string;
  first: string;
  second: string;
  mean_difference: number;
  ci95_low: number;
  ci95_high: number;
  n: number;
  demand_condition_id: string;
  budget_condition_id: string;
  service_condition_id: string;
  excludes_zero: boolean;
}

export interface Experiment {
  experiment_id: string;
  description: string;
  config: Record<string, unknown>;
  status: "completed" | "partial" | "not_run";
  result_available: boolean;
  expected_runs: number | null;
  recorded_runs: number | null;
  successful_runs: number | null;
  failed_runs: number | null;
  groups: ExperimentGroup[];
  comparisons: ExperimentComparison[];
  environment: Record<string, string> | null;
  config_hash: string | null;
}

export interface PolicyRow {
  id: string;
  objective: number;
  feasible: boolean;
  capital_expenditure: number;
  within_budget: boolean;
  mean_wait_minutes: number | null;
  p95_wait_minutes: number | null;
  unresolved_at_horizon: number | null;
  boarded: number | null;
  no_gate_passengers: number | null;
  completion_rate: number | null;
  operating_cost_per_hour: number | null;
}

export interface PlanAction {
  action: "construct" | "upgrade";
  facility_type: string;
  units: number;
}

export interface OptimisationResult {
  scenario_id: string;
  starting_budget: number;
  search_seeds: number[];
  evaluation_seeds: number[];
  objective_config: Record<string, number>;
  solver: {
    method: string;
    beam_width: number;
    max_depth: number;
    evaluated_plans: number;
    runtime_seconds: number;
    global_optimality_claimed: boolean;
    greedy_trace: Record<string, unknown>[];
  };
  recommended: {
    plan: { construct: Record<string, number>; upgrade: Record<string, number> };
    objective: number;
    feasible: boolean;
    metrics_by_seed: Record<string, number | null>[];
    mean_metrics: Record<string, number | null>;
    realised: {
      capex: number;
      within_budget: boolean;
      available_budget_after: number;
      actions: Record<string, unknown>[];
      final_infrastructure: Record<string, unknown> | null;
    };
  };
  baselines: Record<string, unknown>;
  comparison: PolicyRow[];
  plan_actions: PlanAction[];
  constraints: Record<string, unknown>;
  limitations: string[];
  improvement: {
    vs_no_investment_objective: number;
    vs_no_investment_percent: number | null;
    vs_greedy_objective: number;
    claimed: boolean;
    note: string;
  };
}

export interface OptimisationJob {
  id: string;
  kind: "optimisation";
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  elapsed_seconds: number;
  params: {
    scenario_id: string;
    seed: number;
    demand_intensity: number;
    budget_override: number | null;
    beam_width: number;
    max_depth: number;
    search_seeds: number[];
    evaluation_seeds: number[];
  };
  progress: null;
  error: string | null;
  result: OptimisationResult | null;
}
