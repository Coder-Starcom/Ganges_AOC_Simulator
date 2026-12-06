import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const jsonResponse = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

async function loadApi(base: string | undefined) {
  vi.resetModules();
  vi.stubEnv("VITE_API_BASE", base ?? "");
  return import("../../api");
}

beforeEach(() => {
  vi.unstubAllEnvs();
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe("deployment API base", () => {
  it("normalises full origins, bare hosts and empty values", async () => {
    const { resolveApiBase } = await loadApi(undefined);

    expect(resolveApiBase(undefined)).toBe("");
    expect(resolveApiBase("  ")).toBe("");
    expect(resolveApiBase("https://api.example.com/")).toBe(
      "https://api.example.com",
    );
    expect(resolveApiBase("api.example.com")).toBe("https://api.example.com");
  });

  it("routes requests to VITE_API_BASE instead of the static host", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    const { api } = await loadApi("https://ganges-airport-api.onrender.com/");

    await expect(api.health()).resolves.toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledWith(
      "https://ganges-airport-api.onrender.com/api/health",
      undefined,
    );
  });

  it("prefixes export links with the API origin", async () => {
    const { api } = await loadApi("https://ganges-airport-api.onrender.com");

    expect(api.runExportUrl("run_1", "csv")).toBe(
      "https://ganges-airport-api.onrender.com/api/research/runs/run_1/export?format=csv",
    );
  });

  it("falls back to the same origin when no base is configured", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);
    const { api } = await loadApi(undefined);

    await api.scenarios();
    expect(fetchMock).toHaveBeenCalledWith("/api/research/scenarios", undefined);
  });

  it("reports an HTML static-host response instead of a JSON syntax error", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("<!doctype html><html><body>app</body></html>", {
        status: 200,
        headers: { "Content-Type": "text/html; charset=utf-8" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { api } = await loadApi("https://ganges-airport-web.onrender.com");

    await expect(api.health()).rejects.toThrow(
      /Expected JSON from https:\/\/ganges-airport-web\.onrender\.com\/api\/health but received text\/html/,
    );
  });
});
