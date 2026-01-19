"use client";

import type React from "react";
import { useReducer, useState } from "react";
import { z } from "zod";

type UnitWeight = "lbs" | "kg";
type UnitHeight = "ft" | "cm";
type ActivityLevel = "sedentary" | "light" | "moderate" | "high";
type SubmissionNotification = {
  type: "success" | "error";
  message: string;
};

type UserProfilePayload = {
  weight: number;
  weightUnit: UnitWeight;
  height: number;
  heightUnit: UnitHeight;
  activityLevel: ActivityLevel;
};

type UserProfileResponse = {
  message: string;
};

const userProfilePayloadSchema = z.object({
  weight: z.number().finite().positive("Weight must be greater than 0."),
  weightUnit: z.enum(["lbs", "kg"]),
  height: z.number().finite().positive("Height must be greater than 0."),
  heightUnit: z.enum(["ft", "cm"]),
  activityLevel: z.enum(["sedentary", "light", "moderate", "high"]),
});

type UserProfileFormState = {
  weight: string;
  weightUnit: UnitWeight;
  height: string;
  heightInches: string;
  heightUnit: UnitHeight;
  activityLevel: ActivityLevel;
};

type UserProfileFormAction =
  | { type: "setWeight"; value: string }
  | { type: "setWeightUnit"; value: UnitWeight }
  | { type: "setHeight"; value: string }
  | { type: "setHeightInches"; value: string }
  | { type: "setHeightUnit"; value: UnitHeight }
  | { type: "setActivityLevel"; value: ActivityLevel };

const initialFormState: UserProfileFormState = {
  weight: "",
  weightUnit: "lbs",
  height: "",
  heightInches: "",
  heightUnit: "ft",
  activityLevel: "moderate",
};

const userProfileFormReducer = (
  state: UserProfileFormState,
  action: UserProfileFormAction,
): UserProfileFormState => {
  switch (action.type) {
    case "setWeight":
      return { ...state, weight: action.value };
    case "setWeightUnit":
      return { ...state, weightUnit: action.value };
    case "setHeight":
      return { ...state, height: action.value };
    case "setHeightInches":
      return { ...state, heightInches: action.value };
    case "setHeightUnit":
      return {
        ...state,
        heightUnit: action.value,
        heightInches: action.value === "cm" ? "" : state.heightInches,
      };
    case "setActivityLevel":
      return { ...state, activityLevel: action.value };
    default:
      return state;
  }
};

const useUserProfileSubmission = () => {
  const [isLoading, setIsLoading] = useState(false);
  const [notification, setNotification] =
    useState<SubmissionNotification | null>(null);

  const submitProfile = async (payload: UserProfilePayload) => {
    const parsedPayload = userProfilePayloadSchema.safeParse(payload);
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
      // Hardcoded to localhost:8000 to ensure it works without restarting the frontend server
      const baseUrl = "http://localhost:8000/api";
      const cleanBaseUrl = baseUrl.replace(/\/$/, "");
      const response = await fetch(`${cleanBaseUrl}/meals`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          weight: parsedPayload.data.weight,
          weight_unit: parsedPayload.data.weightUnit,
          height: parsedPayload.data.height,
          height_unit: parsedPayload.data.heightUnit,
          activity_level: parsedPayload.data.activityLevel,
        }),
      });

      if (!response.ok) {
        throw new Error("Failed to submit data");
      }

      const data = (await response.json()) as UserProfileResponse;
      setNotification({ type: "success", message: data.message });
    } catch (err) {
      console.error(err);
      setNotification({
        type: "error",
        message: "Something went wrong. Please try again.",
      });
    } finally {
      setIsLoading(false);
    }
  };

  return { isLoading, notification, submitProfile } as const;
};

const useUserProfileForm = () => {
  const [state, dispatch] = useReducer(
    userProfileFormReducer,
    initialFormState,
  );

  const buildPayload = (): UserProfilePayload => {
    const parsedHeight =
      state.heightUnit === "ft"
        ? parseFloat(state.height || "0") +
          parseFloat(state.heightInches || "0") / 12
        : parseFloat(state.height || "0");

    return {
      weight: parseFloat(state.weight),
      weightUnit: state.weightUnit,
      height: parsedHeight,
      heightUnit: state.heightUnit,
      activityLevel: state.activityLevel,
    };
  };

  return {
    weight: state.weight,
    setWeight: (value: string) => dispatch({ type: "setWeight", value }),
    weightUnit: state.weightUnit,
    setWeightUnit: (value: UnitWeight) =>
      dispatch({ type: "setWeightUnit", value }),
    height: state.height,
    setHeight: (value: string) => dispatch({ type: "setHeight", value }),
    heightInches: state.heightInches,
    setHeightInches: (value: string) =>
      dispatch({ type: "setHeightInches", value }),
    heightUnit: state.heightUnit,
    setHeightUnit: (value: UnitHeight) =>
      dispatch({ type: "setHeightUnit", value }),
    activityLevel: state.activityLevel,
    setActivityLevel: (value: ActivityLevel) =>
      dispatch({ type: "setActivityLevel", value }),
    buildPayload,
  } as const;
};

export const UserProfile: React.FC = () => {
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
    buildPayload,
  } = useUserProfileForm();
  const { isLoading, notification, submitProfile } = useUserProfileSubmission();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitProfile(buildPayload());
  };

  return (
    <div className="p-6 max-w-md mx-auto bg-white dark:bg-zinc-900 rounded-3xl shadow-2xl border border-zinc-200 dark:border-zinc-800 transition-all duration-300 hover:shadow-zinc-500/10">
      <div className="flex flex-col gap-6">
        <h2 className="text-2xl font-bold bg-linear-to-r from-emerald-600 to-teal-600 bg-clip-text text-transparent text-center">
          Let's Get Started
        </h2>

        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Weight Section */}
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
                onChange={(e) => setWeight(e.target.value)}
                placeholder="0"
                required
                className="flex-1 bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
              />
              <div className="flex gap-1 p-1">
                {(["lbs", "kg"] as UnitWeight[]).map((unit) => (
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

          {/* Height Section */}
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
                  onChange={(e) => setHeight(e.target.value)}
                  placeholder={heightUnit === "ft" ? "ft" : "cm"}
                  required
                  className="w-full bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
                />
                {heightUnit === "ft" && (
                  <>
                    <span className="text-zinc-400 font-medium select-none">
                      '
                    </span>
                    <input
                      id="heightInches"
                      type="number"
                      value={heightInches}
                      onChange={(e) => setHeightInches(e.target.value)}
                      placeholder="in"
                      min="0"
                      max="11"
                      className="w-20 bg-transparent border-none focus:ring-0 px-4 py-2 text-zinc-900 dark:text-white placeholder-zinc-400"
                    />
                    <span className="text-zinc-400 font-medium select-none pr-2">
                      "
                    </span>
                  </>
                )}
              </div>
              <div className="flex gap-1 p-1">
                {(["ft", "cm"] as UnitHeight[]).map((unit) => (
                  <button
                    key={unit}
                    type="button"
                    onClick={() => {
                      setHeightUnit(unit);
                      if (unit === "cm") setHeightInches("");
                    }}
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

          {/* Activity Level Section */}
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
                onChange={(e) =>
                  setActivityLevel(e.target.value as ActivityLevel)
                }
                className="w-full appearance-none rounded-2xl bg-zinc-50 dark:bg-zinc-800/50 border border-zinc-200 dark:border-zinc-700 px-4 py-3 text-zinc-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition-all cursor-pointer"
              >
                <option value="sedentary">
                  Sedentary (little or no exercise)
                </option>
                <option value="light">Light (exercise 1-3 days/week)</option>
                <option value="moderate">
                  Moderate (exercise 4-5 days/week)
                </option>
                <option value="high">High (exercise 6-7 days/week)</option>
              </select>
              <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center px-4 text-zinc-500">
                <svg
                  className="h-4 w-4 fill-current"
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 20 20"
                  aria-hidden="true"
                >
                  <title>Chevron</title>
                  <path d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" />
                </svg>
              </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-4 bg-linear-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-bold rounded-2xl shadow-lg shadow-emerald-500/30 transition-all duration-200 active:scale-95 disabled:opacity-70 disabled:cursor-not-allowed"
          >
            {isLoading ? "Saving..." : "Save Profile"}
          </button>
        </form>

        {notification && (
          <div
            className={`p-4 rounded-2xl text-sm font-medium animate-in fade-in slide-in-from-bottom-2 ${
              notification.type === "success"
                ? "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300 border border-green-200 dark:border-green-800"
                : "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300 border border-red-200 dark:border-red-800"
            }`}
          >
            {notification.message}
          </div>
        )}
      </div>
    </div>
  );
};
