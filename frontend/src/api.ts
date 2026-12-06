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

/**
 * Normalise the deployment API origin. Render supplies a bare host via
 * `VITE_API_BASE`; local builds leave it empty and use the same origin.
 */
export function resolveApiBase(value: string | undefined): string {
  const raw = (value ?? "").trim();
  if (!raw) return "";
  const withScheme = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
  return withScheme.replace(/\/+$/, "");
}

export const API_BASE = resolveApiBase(import.meta.env.VITE_API_BASE);

export function apiPath(path: string): string {
  return `${API_BASE}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = apiPath(path);
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(
      "Cannot reach the research API. Check that the backend is running and CORS allows this origin.",
      0,
    );
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!response.ok || !contentType.includes("application/json")) {
    if (!contentType.includes("application/json")) {
      const preview = (await response.text()).slice(0, 80).replace(/\s+/g, " ");
      throw new ApiError(
        `Expected JSON from ${url} but received ${contentType || "an unknown content type"}. ` +
          `This usually means the request reached the frontend's static host; ` +
          `set VITE_API_BASE to the API origin. Response starts: ${preview}`,
        response.status,
      );
    }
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
    apiPath(
      `/api/research/runs/${encodeURIComponent(id)}/export?format=${format}`,
    ),
  experimentExportUrl: (id: string, format: "csv" | "json") =>
    apiPath(
      `/api/research/experiments/${encodeURIComponent(id)}/export?format=${format}`,
    ),
};
