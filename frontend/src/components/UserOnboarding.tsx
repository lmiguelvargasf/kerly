"use client";

import type React from "react";
import { useState } from "react";

type UnitWeight = "lbs" | "kg";
type UnitHeight = "ft" | "cm";
type ActivityLevel = "sedentary" | "light" | "moderate" | "high";

export const UserOnboarding: React.FC = () => {
  const [weight, setWeight] = useState<string>("");
  const [weightUnit, setWeightUnit] = useState<UnitWeight>("lbs");
  const [height, setHeight] = useState<string>("");
  const [heightInches, setHeightInches] = useState<string>("");
  const [heightUnit, setHeightUnit] = useState<UnitHeight>("ft");
  const [activityLevel, setActivityLevel] = useState<ActivityLevel>("moderate");
  const [isLoading, setIsLoading] = useState(false);
  const [notification, setNotification] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setNotification(null);

    try {
      // Hardcoded to localhost:8000 to ensure it works without restarting the frontend server
      const baseUrl = "http://localhost:8000/api";
      const cleanBaseUrl = baseUrl.replace(/\/$/, "");
      const response = await fetch(`${cleanBaseUrl}/onboarding/submit`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          weight: parseFloat(weight),
          weight_unit: weightUnit,
          height:
            heightUnit === "ft"
              ? parseFloat(height || "0") + parseFloat(heightInches || "0") / 12
              : parseFloat(height || "0"),
          height_unit: heightUnit,
          activity_level: activityLevel,
        }),
      });

      if (!response.ok) {
        throw new Error("Failed to submit data");
      }

      const data = await response.json();
      setNotification({ type: "success", message: data.message });
      // Reset form or keep values? Let's keep them so user sees what they sent.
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

  return (
    <div className="p-6 max-w-md mx-auto bg-white dark:bg-zinc-900 rounded-3xl shadow-2xl border border-zinc-200 dark:border-zinc-800 transition-all duration-300 hover:shadow-zinc-500/10">
      <div className="flex flex-col gap-6">
        <h2 className="text-2xl font-bold bg-gradient-to-r from-emerald-600 to-teal-600 bg-clip-text text-transparent text-center">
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
            className="w-full py-4 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-bold rounded-2xl shadow-lg shadow-emerald-500/30 transition-all duration-200 active:scale-95 disabled:opacity-70 disabled:cursor-not-allowed"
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
