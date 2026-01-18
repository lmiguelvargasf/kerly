import { describe, expect, it } from "vitest";
import {
  convertFtInToCm,
  convertLbToKg,
  validateParsedProfileResult,
} from "./utils";

describe("voice profile utils", () => {
  it("converts lb to kg", () => {
    expect(convertLbToKg(220)).toBeCloseTo(99.8, 1);
  });

  it("converts ft/in to cm", () => {
    expect(convertFtInToCm(5, 9)).toBeCloseTo(175.3, 1);
  });

  it("validates a parsed profile response", () => {
    const { data, issues } = validateParsedProfileResult({
      weight: { value: 70, unit: "kg" },
      height: { value_cm: 175 },
      activity_level: "moderate",
      goal: "lose",
      confidence: 0.92,
      missing_fields: [],
    });

    expect(issues).toHaveLength(0);
    expect(data?.weight?.unit).toBe("kg");
  });
});
