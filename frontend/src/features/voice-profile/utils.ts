import type {
  ActivityLevel,
  FieldKey,
  Goal,
  ParsedProfileResult,
  UserProfile,
  WeightUnit,
} from "./types";

export const ACTIVITY_LEVELS: ActivityLevel[] = [
  "sedentary",
  "light",
  "moderate",
  "high",
];

export const GOALS: Goal[] = ["lose", "maintain", "gain"];
const FIELD_KEYS: FieldKey[] = ["weight", "height", "activity_level", "goal"];

export const WEIGHT_RANGE_KG = { min: 20, max: 300 };
export const HEIGHT_RANGE_CM = { min: 100, max: 230 };

const LB_TO_KG = 0.45359237;
const IN_TO_CM = 2.54;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

const isFiniteNumber = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

const roundTo1 = (value: number) => Math.round(value * 10) / 10;

const isActivityLevel = (value: string): value is ActivityLevel =>
  ACTIVITY_LEVELS.some((level) => level === value);

const isGoal = (value: string): value is Goal =>
  GOALS.some((goal) => goal === value);

const isFieldKey = (value: string): value is FieldKey =>
  FIELD_KEYS.some((key) => key === value);

export type ValidationIssue = {
  field: FieldKey | "root";
  message: string;
  severity: "error" | "warning";
};

export function convertLbToKg(value: number) {
  return roundTo1(value * LB_TO_KG);
}

export function convertKgToLb(value: number) {
  return roundTo1(value / LB_TO_KG);
}

export function convertFtInToCm(feet: number, inches: number) {
  return roundTo1((feet * 12 + inches) * IN_TO_CM);
}

export function getWeightInKg(value: number, unit: WeightUnit) {
  return unit === "kg" ? value : convertLbToKg(value);
}

export function getRangeWarnings(profile: UserProfile | null) {
  if (!profile) return [];

  const issues: ValidationIssue[] = [];
  const weightKg = getWeightInKg(profile.weight.value, profile.weight.unit);
  if (weightKg < WEIGHT_RANGE_KG.min || weightKg > WEIGHT_RANGE_KG.max) {
    issues.push({
      field: "weight",
      message: "Weight seems out of typical range. Please confirm.",
      severity: "warning",
    });
  }

  if (
    profile.height.value_cm < HEIGHT_RANGE_CM.min ||
    profile.height.value_cm > HEIGHT_RANGE_CM.max
  ) {
    issues.push({
      field: "height",
      message: "Height seems out of typical range. Please confirm.",
      severity: "warning",
    });
  }

  return issues;
}

export function buildUserProfile(input: {
  weightValue: string;
  weightUnit: WeightUnit;
  heightUnit: "cm" | "ft";
  heightCm: string;
  heightFt: string;
  heightIn: string;
  activityLevel: ActivityLevel | "";
  goal: Goal | "";
}): UserProfile | null {
  const weightValue = Number(input.weightValue);
  if (!Number.isFinite(weightValue) || weightValue <= 0) return null;

  let heightCmValue = Number(input.heightCm);
  if (input.heightUnit === "ft") {
    const ft = Number(input.heightFt);
    const inches = Number(input.heightIn);
    if (!Number.isFinite(ft) || !Number.isFinite(inches)) return null;
    heightCmValue = convertFtInToCm(ft, inches);
  }

  if (!Number.isFinite(heightCmValue) || heightCmValue <= 0) return null;
  if (!input.activityLevel || !input.goal) return null;

  return {
    weight: { value: weightValue, unit: input.weightUnit },
    height: { value_cm: heightCmValue },
    activity_level: input.activityLevel,
    goal: input.goal,
  };
}

export function validateParsedProfileResult(input: unknown): {
  data: ParsedProfileResult | null;
  issues: ValidationIssue[];
} {
  if (!isRecord(input)) {
    return {
      data: null,
      issues: [
        {
          field: "root",
          message: "Expected object response.",
          severity: "error",
        },
      ],
    };
  }

  const issues: ValidationIssue[] = [];
  const rawWeight = input.weight;
  const rawHeight = input.height;
  const rawActivity = input.activity_level;
  const rawGoal = input.goal;
  const rawConfidence = input.confidence;
  const rawMissing = input.missing_fields;

  let weight: ParsedProfileResult["weight"] = null;
  if (rawWeight !== null && rawWeight !== undefined) {
    if (isRecord(rawWeight)) {
      const value = rawWeight.value;
      const unit = rawWeight.unit;
      if (isFiniteNumber(value) && (unit === "kg" || unit === "lb")) {
        weight = { value, unit };
      } else {
        issues.push({
          field: "weight",
          message: "Invalid weight format.",
          severity: "error",
        });
      }
    } else {
      issues.push({
        field: "weight",
        message: "Weight must be an object.",
        severity: "error",
      });
    }
  }

  let height: ParsedProfileResult["height"] = null;
  if (rawHeight !== null && rawHeight !== undefined) {
    if (isRecord(rawHeight) && isFiniteNumber(rawHeight.value_cm)) {
      height = { value_cm: rawHeight.value_cm };
    } else {
      issues.push({
        field: "height",
        message: "Invalid height format.",
        severity: "error",
      });
    }
  }

  let activity_level: ParsedProfileResult["activity_level"] = null;
  if (rawActivity !== null && rawActivity !== undefined) {
    if (typeof rawActivity === "string" && isActivityLevel(rawActivity)) {
      activity_level = rawActivity;
    } else {
      issues.push({
        field: "activity_level",
        message: "Invalid activity level.",
        severity: "error",
      });
    }
  }

  let goal: ParsedProfileResult["goal"] = null;
  if (rawGoal !== null && rawGoal !== undefined) {
    if (typeof rawGoal === "string" && isGoal(rawGoal)) {
      goal = rawGoal;
    } else {
      issues.push({
        field: "goal",
        message: "Invalid goal.",
        severity: "error",
      });
    }
  }

  const confidence = isFiniteNumber(rawConfidence) ? rawConfidence : 0;
  if (!isFiniteNumber(rawConfidence)) {
    issues.push({
      field: "root",
      message: "Missing or invalid confidence.",
      severity: "warning",
    });
  }

  let missing_fields: FieldKey[] = [];
  if (Array.isArray(rawMissing)) {
    missing_fields = rawMissing.filter(
      (value): value is FieldKey =>
        typeof value === "string" && isFieldKey(value),
    );
  } else {
    issues.push({
      field: "root",
      message: "Missing or invalid missing_fields list.",
      severity: "warning",
    });
  }

  const hasErrors = issues.some((issue) => issue.severity === "error");
  const data: ParsedProfileResult | null = hasErrors
    ? null
    : {
        weight,
        height,
        activity_level,
        goal,
        confidence,
        missing_fields,
      };

  return { data, issues };
}
