import { validateSetupForm, validateLoginForm, validatePasswordChange } from "@/lib/validation";
import { formatKrw, formatPercent, isWeightSum100, sumWeightsHundredths } from "@/lib/format";

describe("setup form validation", () => {
  it("accepts valid input", () => expect(validateSetupForm("admin", "password1", "password1")).toEqual({}));
  it("rejects short username, short password, mismatch", () => {
    const e = validateSetupForm("ab", "short", "other");
    expect(Object.keys(e).sort()).toEqual(["confirmPassword", "password", "username"]);
  });
  it("rejects username over 50 chars", () => expect(validateSetupForm("a".repeat(51), "password1", "password1").username).toBeDefined());
});
describe("login form validation", () => {
  it("requires both", () => expect(Object.keys(validateLoginForm("", ""))).toHaveLength(2));
  it("passes", () => expect(validateLoginForm("a", "b")).toEqual({}));
});
describe("password change validation", () => {
  it("requires current, 8+ new, match", () => expect(Object.keys(validatePasswordChange("", "x", "y"))).toHaveLength(3));
});
describe("weights", () => {
  it("sums exactly to 100 using hundredths", () => {
    expect(isWeightSum100(["33.33", "33.33", "33.34"])).toBe(true);
    expect(isWeightSum100(["0.1", "0.2", "99.7"])).toBe(true);
    expect(isWeightSum100(["50", "49.99"])).toBe(false);
    expect(isWeightSum100(["100", "0"])).toBe(true);
    expect(isWeightSum100([])).toBe(false);
    expect(sumWeightsHundredths(["10.5", "abc"])).toBe(1050);
  });
});
describe("format", () => {
  it("rounds KRW to integer", () => { expect(formatKrw("1234.5")).toBe("1,235"); expect(formatKrw(null)).toBe("0"); });
  it("percent", () => expect(formatPercent("12.3")).toBe("12.30%"));
});
