import { describe, expect, it } from "vitest";
import { clock, inr, minutes, nf, pct, titleCase } from "../format";

describe("research number formatting", () => {
  it("formats counts and percentages", () => {
    expect(nf(1236)).toBe("1,236");
    expect(nf(null)).toBe("—");
    expect(pct(0.2333)).toBe("23.3%");
    expect(pct(null)).toBe("—");
    expect(minutes(11.8)).toBe("11.8 min");
  });

  it("formats synthetic INR compactly", () => {
    expect(inr(2_500_000)).toBe("₹25.0 L");
    expect(inr(20_000_000)).toBe("₹2.00 Cr");
    expect(inr(null)).toBe("—");
  });

  it("uses UTC simulation time", () => {
    expect(clock("2026-06-01T05:30:00+00:00", 90)).toBe("07:00Z");
    expect(clock(null, 10)).toBe("—");
  });

  it("humanises engine identifiers", () => {
    expect(titleCase("late_boarding")).toBe("Late Boarding");
  });
});
