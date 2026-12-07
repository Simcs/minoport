import { describe, it, expect } from "vitest";
import fc from "fast-check";
import { formatKrw, formatQuantity, parseNumericInput } from "@/lib/format";

describe("P2-06: format / parseNumericInput round-trip (fast-check)", () => {
  it("round-trips non-negative KRW integers through formatKrw and parseNumericInput", () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 1_000_000_000_000 }), (n) => {
        const formatted = formatKrw(n);
        const parsed = parseNumericInput(formatted);
        expect(parsed).toBe(n);
        expect(Number.isFinite(parsed)).toBe(true);
      }),
      { numRuns: 200 }
    );
  });

  it("round-trips decimal quantities up to 6 decimal places without NaN/Infinity", () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 1_000_000_000 }), (scaled) => {
        const val = scaled / 1_000_000;
        const formatted = formatQuantity(val);
        const parsed = parseNumericInput(formatted);
        expect(parsed).not.toBeNull();
        expect(Number.isFinite(parsed)).toBe(true);
        expect(Math.abs((parsed ?? 0) - val)).toBeLessThanOrEqual(1e-6);
      }),
      { numRuns: 200 }
    );
  });

  it("rejects invalid non-numeric inputs cleanly with null", () => {
    fc.assert(
      fc.property(
        fc.constantFrom("", "abc", "--10", "12.34.56", "NaN", "Infinity"),
        (bad) => {
          expect(parseNumericInput(bad)).toBeNull();
        }
      )
    );
  });
});
