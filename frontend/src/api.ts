import type {
  Experiment,
  OptimisationJob,
  RunSummary,
  ScenarioDetail,
  ScenarioSummary,
  TwinPayload,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(
      "Cannot reach the research API. Check that the backend is running.",
      0,
    );
  }
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (body?.detail) detail = JSON.stringify(body.detail);
    } catch {
      /* keep the status text */
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export interface RunRequest {
  scenario_id: string;
  seed?: number;
  demand_intensity?: number;
  starting_capital_inr?: number;
  facility_units?: Record<string, number>;
  check_in_cv?: number;
  security_cv?: number;
  label?: string;
}

export interface OptimisationRequest {
  scenario_id: string;
  seed?: number;
  demand_intensity?: number;
  facility_units?: Record<string, number>;
  budget_override?: number;
  beam_width?: number;
  max_depth?: number;
  search_seed?: number;
  evaluation_seeds?: number[];
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  scenarios: () => request<ScenarioSummary[]>("/api/research/scenarios"),
  scenario: (id: string) =>
    request<ScenarioDetail>(`/api/research/scenarios/${encodeURIComponent(id)}`),
  runs: () => request<RunSummary[]>("/api/research/runs"),
  run: (id: string) =>
    request<RunSummary>(`/api/research/runs/${encodeURIComponent(id)}`),
  twin: (id: string) =>
    request<TwinPayload>(`/api/research/runs/${encodeURIComponent(id)}/twin`),
  createRun: (payload: RunRequest) =>
    post<RunSummary>("/api/research/runs", payload),
  experiments: () => request<Experiment[]>("/api/research/experiments"),
  experiment: (id: string) =>
    request<Experiment>(`/api/research/experiments/${encodeURIComponent(id)}`),
  optimisationJobs: () =>
    request<OptimisationJob[]>("/api/research/optimisations"),
  optimisationJob: (id: string) =>
    request<OptimisationJob>(
      `/api/research/optimisations/${encodeURIComponent(id)}`,
    ),
  createOptimisation: (payload: OptimisationRequest) =>
    post<OptimisationJob>("/api/research/optimisations", payload),
  materialise: (id: string) =>
    post<RunSummary>(
      `/api/research/optimisations/${encodeURIComponent(id)}/materialise`,
      {},
    ),
  runExportUrl: (id: string, format: "csv" | "json") =>
    `/api/research/runs/${encodeURIComponent(id)}/export?format=${format}`,
  experimentExportUrl: (id: string, format: "csv" | "json") =>
    `/api/research/experiments/${encodeURIComponent(id)}/export?format=${format}`,
};
