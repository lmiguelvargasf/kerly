"use client";

import type { FormEvent } from "react";
import { useState } from "react";
import { z } from "zod";
import { useLocation } from "@/hooks/useLocation";
import { restCreateMealProfile } from "@/lib/restClient";

const WEIGHT_UNITS = ["lbs", "kg"] as const;
const HEIGHT_UNITS = ["ft", "cm"] as const;
const ACTIVITY_LEVELS = ["sedentary", "light", "moderate", "high"] as const;
const ACTIVITY_LEVEL_OPTIONS = [
  {
    value: "sedentary",
    label: "Sedentary (little or no exercise)",
  },
  {
    value: "light",
    label: "Light (exercise 1-3 days/week)",
  },
  {
    value: "moderate",
    label: "Moderate (exercise 4-5 days/week)",
  },
  {
    value: "high",
    label: "High (exercise 6-7 days/week)",
  },
] as const;

const ACTIVITY_CHEVRON_ICON = (
  <svg
    className="h-4 w-4 fill-current"
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    aria-hidden="true"
  >
    <title>Chevron</title>
    <path d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" />
  </svg>
);

type UnitWeight = (typeof WEIGHT_UNITS)[number];
type UnitHeight = (typeof HEIGHT_UNITS)[number];
type ActivityLevel = (typeof ACTIVITY_LEVELS)[number];

type SubmissionStatus = {
  type: "success" | "error";
  message: string;
};

type MealProfileInput = {
  weight: number;
  weightUnit: UnitWeight;
  height: number;
  heightUnit: UnitHeight;
  activityLevel: ActivityLevel;
  latitude: number;
  longitude: number;
};

const mealProfileSchema = z.object({
  weight: z
    .number()
    .positive("Weight must be greater than 0.")
    .refine(Number.isFinite, "Weight must be a valid number."),
  weightUnit: z.enum(WEIGHT_UNITS),
  height: z
    .number()
    .positive("Height must be greater than 0.")
    .refine(Number.isFinite, "Height must be a valid number."),
  heightUnit: z.enum(HEIGHT_UNITS),
  activityLevel: z.enum(ACTIVITY_LEVELS),
});

const useMealProfileSubmit = () => {
  const [isLoading, setIsLoading] = useState(false);
  const [notification, setNotification] = useState<SubmissionStatus | null>(
    null,
  );

  const submitProfile = async (payload: MealProfileInput) => {
    const parsedPayload = mealProfileSchema.safeParse(payload);
    if (!parsedPayload.success) {
      const errorMessage =
        parsedPayload.error.issues[0]?.message ??
        "Please check your inputs and try again.";
      setNotification({ type: "error", message: errorMessage });
      return;
    }

    setIsLoading(true);
    setNotification(null);

    try {
      const data = await restCreateMealProfile(payload);
      setNotification({ type: "success", message: data.message });
    } catch (error) {
      const fallbackMessage =
        error instanceof Error
          ? error.message
          : "Something went wrong. Please try again.";
      setNotification({
        type: "error",
        message: fallbackMessage,
      });
    } finally {
      setIsLoading(false);
    }
  };

  return { isLoading, notification, submitProfile } as const;
};

const useMealProfileForm = () => {
  const [weight, setWeight] = useState("");
  const [weightUnit, setWeightUnit] = useState<UnitWeight>("lbs");
  const [height, setHeight] = useState("");
  const [heightInches, setHeightInches] = useState("");
  const [heightUnit, setHeightUnit] = useState<UnitHeight>("ft");
  const [activityLevel, setActivityLevel] = useState<ActivityLevel>("moderate");

  const setHeightUnitSafe = (unit: UnitHeight) => {
    setHeightUnit(unit);
    if (unit === "cm") {
      setHeightInches("");
    }
  };

  const buildMealProfile = (
    latitude: number,
    longitude: number,
  ): MealProfileInput => {
    const parsedHeight =
      heightUnit === "ft"
        ? parseFloat(height || "0") + parseFloat(heightInches || "0") / 12
        : parseFloat(height || "0");

    return {
      weight: parseFloat(weight || "0"),
      weightUnit,
      height: parsedHeight,
      heightUnit,
      activityLevel,
      latitude,
      longitude,
    };
  };

  return {
    weight,
    setWeight,
    weightUnit,
    setWeightUnit,
    height,
    setHeight,
    heightInches,
    setHeightInches,
    heightUnit,
    setHeightUnit: setHeightUnitSafe,
    activityLevel,
    setActivityLevel,
    buildMealProfile,
  } as const;
};

export function MealProfileForm() {
  const {
    weight,
    setWeight,
    weightUnit,
    setWeightUnit,
    height,
    setHeight,
    heightInches,
    setHeightInches,
    heightUnit,
    setHeightUnit,
    activityLevel,
    setActivityLevel,
    buildMealProfile,
  } = useMealProfileForm();
  const { isLoading, notification, submitProfile } = useMealProfileSubmit();
  const {
    latitude,
    longitude,
    error: locationError,
    loading: locationLoading,
  } = useLocation();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (latitude === null || longitude === null) return;
    await submitProfile(buildMealProfile(latitude, longitude));
  };

  const isImperialHeight = heightUnit === "ft";
  const isSubmitDisabled =
    isLoading || locationLoading || latitude === null || longitude === null;

  return (
    <div className="p-6 max-w-md mx-auto bg-white dark:bg-zinc-900 rounded-3xl shadow-2xl border border-zinc-200 dark:border-zinc-800 transition-all duration-300 hover:shadow-zinc-500/10">
      <div className="flex flex-col gap-6">
        <h2 className="text-2xl font-bold bg-linear-to-r from-emerald-600 to-teal-600 bg-clip-text text-transparent text-center">
          Let&#39;s personalize your next meal
        </h2>

        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <label
              htmlFor="weight"
              className="text-sm font-semibold text-zinc-600 dark:text-zinc-400 uppercase tracking-wider"
            >
              Weight
            </label>
            <div className="flex rounded-2xl bg-zinc-50 dark:bg-zinc-800/50 p-1 border border-zinc-200 dark:border-zinc-700 focus-within:ring-2 focus-within:ring-emerald-500/50 transition-all">
              <input
                id="weight"
                type="number"
                value={weight}
                onChange={(event) => setWeight(event.target.value)}
                placeholder="0"
                required
                className="flex-1 bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
              />
              <div className="flex gap-1 p-1">
                {WEIGHT_UNITS.map((unit) => (
                  <button
                    key={unit}
                    type="button"
                    onClick={() => setWeightUnit(unit)}
                    className={`px-3 py-1 text-xs font-semibold rounded-xl transition-all ${
                      weightUnit === unit
                        ? "bg-white dark:bg-zinc-700 text-emerald-600 shadow-sm"
                        : "text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-300"
                    }`}
                  >
                    {unit}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="height"
              className="text-sm font-semibold text-zinc-600 dark:text-zinc-400 uppercase tracking-wider"
            >
              Height
            </label>
            <div className="flex rounded-2xl bg-zinc-50 dark:bg-zinc-800/50 p-1 border border-zinc-200 dark:border-zinc-700 focus-within:ring-2 focus-within:ring-emerald-500/50 transition-all">
              <div className="flex-1 flex items-center">
                <input
                  id="height"
                  type="number"
                  value={height}
                  onChange={(event) => setHeight(event.target.value)}
                  placeholder={isImperialHeight ? "ft" : "cm"}
                  required
                  className="w-full bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
                />
                {isImperialHeight ? (
                  <>
                    <span className="text-zinc-400 font-medium select-none">
                      '
                    </span>
                    <input
                      id="heightInches"
                      type="number"
                      value={heightInches}
                      onChange={(event) => setHeightInches(event.target.value)}
                      placeholder="in"
                      min="0"
                      max="11"
                      className="w-20 bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
                    />
                    <span className="text-zinc-400 font-medium select-none pr-2">
                      "
                    </span>
                  </>
                ) : null}
              </div>
              <div className="flex gap-1 p-1">
                {HEIGHT_UNITS.map((unit) => (
                  <button
                    key={unit}
                    type="button"
                    onClick={() => setHeightUnit(unit)}
                    className={`px-3 py-1 text-xs font-semibold rounded-xl transition-all ${
                      heightUnit === unit
                        ? "bg-white dark:bg-zinc-700 text-emerald-600 shadow-sm"
                        : "text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-300"
                    }`}
                  >
                    {unit}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="activityLevel"
              className="text-sm font-semibold text-zinc-600 dark:text-zinc-400 uppercase tracking-wider"
            >
              Activity Level
            </label>
            <div className="relative">
              <select
                id="activityLevel"
                value={activityLevel}
                onChange={(event) =>
                  setActivityLevel(event.target.value as ActivityLevel)
                }
                className="w-full appearance-none rounded-2xl bg-zinc-50 dark:bg-zinc-800/50 border border-zinc-200 dark:border-zinc-700 px-4 py-3 text-zinc-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition-all cursor-pointer"
              >
                {ACTIVITY_LEVEL_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center px-4 text-zinc-500">
                {ACTIVITY_CHEVRON_ICON}
              </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={isSubmitDisabled}
            className="w-full py-4 bg-linear-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-bold rounded-2xl shadow-lg shadow-emerald-500/30 transition-all duration-200 active:scale-95 disabled:opacity-70 disabled:cursor-not-allowed"
          >
            {isLoading
              ? "Saving..."
              : locationLoading
                ? "Acquiring Location..."
                : "Save Profile"}
          </button>
        </form>

        {locationError ? (
          <div
            className="p-4 rounded-2xl text-sm font-medium bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300 border border-amber-200 dark:border-amber-800 animate-in fade-in slide-in-from-bottom-2"
            role="alert"
            aria-live="assertive"
          >
            {locationError}
          </div>
        ) : null}

        {notification ? (
          <div
            className={`p-4 rounded-2xl text-sm font-medium animate-in fade-in slide-in-from-bottom-2 ${
              notification.type === "success"
                ? "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300 border border-green-200 dark:border-green-800"
                : "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300 border border-red-200 dark:border-red-800"
            }`}
          >
            {notification.message}
          </div>
        ) : null}
      </div>
    </div>
  );
}
