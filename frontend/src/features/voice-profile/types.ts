export type WeightUnit = "kg" | "lb";
export type HeightUnit = "cm" | "ft";
export type ActivityLevel = "sedentary" | "light" | "moderate" | "high";
export type Goal = "lose" | "maintain" | "gain";
export type FieldKey = "weight" | "height" | "activity_level" | "goal";

export type UserProfile = {
  weight: { value: number; unit: WeightUnit };
  height: { value_cm: number };
  activity_level: ActivityLevel;
  goal: Goal;
};

export type ParsedProfileResult = {
  weight: { value: number; unit: WeightUnit } | null;
  height: { value_cm: number } | null;
  activity_level: ActivityLevel | null;
  goal: Goal | null;
  confidence: number;
  missing_fields: FieldKey[];
};
