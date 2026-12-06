const numberFormat = new Intl.NumberFormat("en-IN");

export function nf(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (digits === 0) return numberFormat.format(Math.round(value));
  return value.toLocaleString("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function pct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function minutes(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(digits)} min`;
}

/** Compact INR for interface labels; the full value is in tooltips/tables. */
export function inr(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (Math.abs(value) >= 1e7) return `₹${(value / 1e7).toFixed(2)} Cr`;
  if (Math.abs(value) >= 1e5) return `₹${(value / 1e5).toFixed(1)} L`;
  if (Math.abs(value) >= 1e3) return `₹${(value / 1e3).toFixed(1)}k`;
  return `₹${Math.round(value)}`;
}

export function clock(startIso: string | null | undefined, minute: number): string {
  if (!startIso) return "—";
  const base = new Date(startIso).getTime();
  if (Number.isNaN(base)) return "—";
  const at = new Date(base + minute * 60_000);
  return `${String(at.getUTCHours()).padStart(2, "0")}:${String(
    at.getUTCMinutes(),
  ).padStart(2, "0")}Z`;
}

export function clockSeconds(
  startIso: string | null | undefined,
  minute: number,
): string {
  const value = clock(startIso, minute);
  if (value === "—") return value;
  const seconds = Math.floor((minute % 1) * 60);
  return `${value.slice(0, -1)}:${String(seconds).padStart(2, "0")}Z`;
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return "—";
  return parsed.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function titleCase(value: string): string {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function facilityLabel(type: string): string {
  return (
    {
      check_in_counter: "Check-in counter",
      security_lane: "Security lane",
      gate: "Gate",
      waiting_area: "Waiting area",
      blocked_upstream: "Blocked upstream",
    }[type] ?? titleCase(type)
  );
}

export function outcomeTone(
  outcome: string,
): "ok" | "warn" | "critical" | "neutral" {
  if (outcome === "boarded") return "ok";
  if (outcome === "late_boarding") return "warn";
  if (outcome === "no_scheduled_flight" || outcome === "no_gate") return "critical";
  if (outcome === "no_seat") return "warn";
  if (outcome === "unresolved" || outcome === "not_processed") return "critical";
  return "neutral";
}

export function secondsLabel(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (value >= 60) return `${(value / 60).toFixed(1)} min`;
  return `${value.toFixed(1)} s`;
}
