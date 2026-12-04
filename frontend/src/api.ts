import type {
  GameSnapshot,
  PreviewResult,
  ScenarioListItem,
} from "./types";

function normaliseHttpBase(value: string): string {
  const trimmed = value.trim().replace(/\/$/, "");
  if (!trimmed) return "";
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
}

const API_BASE = normaliseHttpBase(import.meta.env.VITE_API_BASE ?? "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new Error("Cannot reach the game API. Is the backend running?");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export function listScenarios(): Promise<ScenarioListItem[]> {
  return request("/api/scenarios");
}

export function createGame(scenarioId: string): Promise<GameSnapshot> {
  return request("/api/games", {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId }),
  });
}

export function getSnapshot(gameId: string): Promise<GameSnapshot> {
  return request(`/api/games/${gameId}/snapshot`);
}

export function previewConstruct(
  gameId: string,
  facilityType: string,
  units: number,
): Promise<PreviewResult> {
  return request(`/api/games/${gameId}/actions/preview`, {
    method: "POST",
    body: JSON.stringify({ facility_type: facilityType, units }),
  });
}

export function construct(
  gameId: string,
  facilityType: string,
  units: number,
): Promise<GameSnapshot> {
  return request(`/api/games/${gameId}/construct`, {
    method: "POST",
    body: JSON.stringify({ facility_type: facilityType, units }),
  });
}

export function upgrade(gameId: string, facilityId: string): Promise<GameSnapshot> {
  return request(`/api/games/${gameId}/upgrade`, {
    method: "POST",
    body: JSON.stringify({ facility_id: facilityId }),
  });
}

export function simulate(
  gameId: string,
  action: "start" | "pause" | "resume" | "advance" | "reset",
  minutes = 30,
): Promise<GameSnapshot> {
  return request(`/api/games/${gameId}/simulate`, {
    method: "POST",
    body: JSON.stringify({ action, minutes }),
  });
}

export function websocketUrl(gameId: string): string {
  const configured = import.meta.env.VITE_WS_BASE as string | undefined;
  if (configured) {
    return `${configured.replace(/\/$/, "")}/ws/games/${gameId}`;
  }
  if (API_BASE) {
    const url = new URL(API_BASE);
    const protocol = url.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${url.host}/ws/games/${gameId}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/games/${gameId}`;
}
