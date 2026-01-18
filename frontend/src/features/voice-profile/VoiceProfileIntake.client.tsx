"use client";

import { startTransition, useEffect, useMemo, useRef, useState } from "react";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorMessage } from "@/components/ui/ErrorMessage";
import { Toast } from "@/components/ui/Toast";
import { restSubmitVoiceProfile } from "@/lib/restClient";
import { parseVoiceProfileWithGemini } from "./geminiClient";
import type {
  ActivityLevel,
  FieldKey,
  Goal,
  ParsedProfileResult,
  UserProfile,
  WeightUnit,
} from "./types";
import {
  ACTIVITY_LEVELS,
  buildUserProfile,
  convertFtInToCm,
  GOALS,
  getRangeWarnings,
  HEIGHT_RANGE_CM,
  WEIGHT_RANGE_KG,
} from "./utils";

type Phase =
  | "idle"
  | "recording"
  | "parsing"
  | "review"
  | "submitting"
  | "error";

type FormState = {
  weightValue: string;
  weightUnit: WeightUnit;
  heightUnit: "cm" | "ft";
  heightCm: string;
  heightFt: string;
  heightIn: string;
  activityLevel: ActivityLevel | "";
  goal: Goal | "";
};

const DEFAULT_FORM_STATE: FormState = {
  weightValue: "",
  weightUnit: "kg",
  heightUnit: "cm",
  heightCm: "",
  heightFt: "",
  heightIn: "",
  activityLevel: "",
  goal: "",
};

const RECORDING_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
];

const getSupportedMimeType = () =>
  RECORDING_MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) ??
  "";

const statusCopy: Record<Phase, string> = {
  idle: "Tap to record your details.",
  recording: "Recording… Speak clearly.",
  parsing: "Parsing with Gemini…",
  review: "Review and confirm your profile.",
  submitting: "Sending to backend…",
  error: "Something went wrong.",
};

const toNumberString = (value: number | null) =>
  value === null ? "" : String(value);

export function VoiceProfileIntake() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [timerMs, setTimerMs] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [parsedResult, setParsedResult] = useState<ParsedProfileResult | null>(
    null,
  );
  const [formState, setFormState] = useState<FormState>(
    () => DEFAULT_FORM_STATE,
  );
  const [transcript, setTranscript] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);

  const profile = useMemo<UserProfile | null>(
    () => buildUserProfile(formState),
    [formState],
  );
  const warnings = useMemo(() => getRangeWarnings(profile), [profile]);
  const missingFields =
    parsedResult?.missing_fields && parsedResult.missing_fields.length > 0
      ? parsedResult.missing_fields
      : [];

  useEffect(() => {
    if (phase !== "recording") return undefined;
    const start = Date.now() - timerMs;
    timerRef.current = window.setInterval(() => {
      setTimerMs(Date.now() - start);
    }, 250);
    return () => {
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [phase, timerMs]);

  useEffect(
    () => () => {
      recorderRef.current?.stop();
      streamRef.current?.getTracks().forEach((track) => {
        track.stop();
      });
    },
    [],
  );

  const resetForm = () => {
    setFormState(DEFAULT_FORM_STATE);
    setParsedResult(null);
    setTranscript("");
  };

  const applyParsedResult = (
    data: ParsedProfileResult,
    target: FieldKey | "all",
  ) => {
    setParsedResult(data);

    setFormState((prev) => {
      const next = { ...prev };

      if (target === "all" || target === "weight") {
        if (data.weight) {
          next.weightValue = toNumberString(data.weight.value);
          next.weightUnit = data.weight.unit;
        }
      }

      if (target === "all" || target === "height") {
        if (data.height) {
          next.heightUnit = "cm";
          next.heightCm = toNumberString(data.height.value_cm);
          next.heightFt = "";
          next.heightIn = "";
        }
      }

      if (target === "all" || target === "activity_level") {
        if (data.activity_level) {
          next.activityLevel = data.activity_level;
        }
      }

      if (target === "all" || target === "goal") {
        if (data.goal) {
          next.goal = data.goal;
        }
      }

      return next;
    });
  };

  const handleParse = async (blob: Blob, target: FieldKey | "all") => {
    setPhase("parsing");
    setErrorMessage(null);

    try {
      const data = await parseVoiceProfileWithGemini({
        audio: blob,
        locale: navigator.language,
        transcript: transcript.trim() ? transcript.trim() : undefined,
      });

      startTransition(() => {
        applyParsedResult(data, target);
        setPhase("review");
      });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Parsing failed.";
      setErrorMessage(message);
      setPhase("error");
    }
  };

  const handleStartRecording = async (target: FieldKey | "all") => {
    setErrorMessage(null);
    setTimerMs(0);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const mimeType = getSupportedMimeType();
      const recorder = new MediaRecorder(
        stream,
        mimeType ? { mimeType } : undefined,
      );

      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.addEventListener("dataavailable", (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      });

      recorder.addEventListener("stop", () => {
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        void handleParse(blob, target);
        stream.getTracks().forEach((track) => {
          track.stop();
        });
        streamRef.current = null;
      });

      recorder.start();
      setPhase("recording");
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Microphone access denied.";
      setErrorMessage(message);
      setPhase("error");
    }
  };

  const handleStopRecording = () => {
    recorderRef.current?.stop();
    recorderRef.current = null;
  };

  const handleSubmit = async () => {
    if (!profile) return;
    setPhase("submitting");
    setErrorMessage(null);

    try {
      await restSubmitVoiceProfile(profile);
      setToastMessage("Profile confirmed and sent.");
      setConfirmOpen(false);
      resetForm();
      setPhase("idle");
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Submission failed.";
      setErrorMessage(message);
      setPhase("error");
    }
  };

  const recordingTime = useMemo(() => {
    const seconds = Math.floor(timerMs / 1000);
    return `${seconds}s`;
  }, [timerMs]);

  const canConfirm = Boolean(profile);

  return (
    <div className="min-h-screen bg-linear-to-b from-slate-50 via-white to-slate-100 text-slate-900 dark:from-slate-950 dark:via-slate-900 dark:to-black dark:text-slate-50">
      {toastMessage ? <Toast message={toastMessage} tone="success" /> : null}
      <main className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-5 py-10 sm:px-8">
        <header className="space-y-3 text-center">
          <p className="text-xs font-semibold uppercase tracking-[0.3em] text-slate-500">
            Voice Intake
          </p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Speak your profile
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Tell us your weight, height, activity level, and goal. Gemini will
            extract the data, then you confirm.
          </p>
        </header>

        <section className="rounded-3xl border border-slate-200 bg-white/80 p-6 shadow-sm backdrop-blur dark:border-white/10 dark:bg-white/5">
          <div className="flex flex-col gap-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                  Status
                </p>
                <p
                  className="text-sm text-slate-500 dark:text-slate-400"
                  aria-live="polite"
                >
                  {statusCopy[phase]}
                </p>
              </div>
              <span className="rounded-full border border-slate-200 px-3 py-1 text-xs font-semibold uppercase tracking-[0.2em] text-slate-500 dark:border-white/10 dark:text-slate-300">
                {phase}
              </span>
            </div>

            <div className="flex flex-col items-center gap-4">
              <button
                type="button"
                onClick={() => handleStartRecording("all")}
                disabled={
                  phase === "recording" ||
                  phase === "parsing" ||
                  phase === "submitting"
                }
                className="flex h-16 w-full max-w-xs items-center justify-center rounded-full bg-indigo-600 text-base font-semibold text-white shadow-lg shadow-indigo-500/30 transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {phase === "recording" ? "Recording…" : "Tap to Record"}
              </button>

              {phase === "recording" ? (
                <div className="flex items-center gap-3 text-sm text-slate-500">
                  <span className="inline-flex h-2 w-2 animate-pulse rounded-full bg-red-500" />
                  Recording {recordingTime}
                </div>
              ) : null}

              {phase === "recording" ? (
                <button
                  type="button"
                  onClick={handleStopRecording}
                  className="rounded-full border border-slate-200 px-6 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 dark:border-white/10 dark:text-slate-200 dark:hover:bg-white/10"
                >
                  Stop
                </button>
              ) : null}
            </div>

            <label className="space-y-1 text-sm text-slate-600 dark:text-slate-300">
              Transcript preview (optional)
              <textarea
                value={transcript}
                onChange={(event) => setTranscript(event.target.value)}
                rows={3}
                placeholder="Optional notes to help parsing."
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>

            {errorMessage ? <ErrorMessage message={errorMessage} /> : null}
          </div>
        </section>

        {phase === "review" || phase === "submitting" ? (
          <section className="rounded-3xl border border-slate-200 bg-white/90 p-6 shadow-sm dark:border-white/10 dark:bg-white/5">
            <div className="flex flex-col gap-4">
              <div>
                <h2 className="text-xl font-semibold">Review</h2>
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  Confirm or edit the extracted values.
                </p>
              </div>

              {missingFields.length > 0 ? (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                  Missing: {missingFields.join(", ")}. Please re-record or edit
                  manually.
                </div>
              ) : null}

              <div className="grid gap-4">
                <div className="grid gap-2">
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="weight-value"
                      className="text-sm font-semibold"
                    >
                      Weight
                    </label>
                    <button
                      type="button"
                      onClick={() => handleStartRecording("weight")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Re-record
                    </button>
                  </div>
                  <div className="flex gap-2">
                    <input
                      id="weight-value"
                      type="number"
                      inputMode="decimal"
                      value={formState.weightValue}
                      onChange={(event) =>
                        setFormState((prev) => ({
                          ...prev,
                          weightValue: event.target.value,
                        }))
                      }
                      placeholder={`${WEIGHT_RANGE_KG.min}–${WEIGHT_RANGE_KG.max}`}
                      className="h-12 flex-1 rounded-xl border border-slate-200 px-3 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950"
                    />
                    <select
                      value={formState.weightUnit}
                      onChange={(event) =>
                        setFormState((prev) => ({
                          ...prev,
                          weightUnit: event.target.value as WeightUnit,
                        }))
                      }
                      className="h-12 rounded-xl border border-slate-200 bg-white px-3 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950"
                    >
                      <option value="kg">kg</option>
                      <option value="lb">lb</option>
                    </select>
                  </div>
                </div>

                <div className="grid gap-2">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold">Height</p>
                    <button
                      type="button"
                      onClick={() => handleStartRecording("height")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Re-record
                    </button>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
                    <button
                      type="button"
                      onClick={() =>
                        setFormState((prev) => ({ ...prev, heightUnit: "cm" }))
                      }
                      className={`rounded-full px-3 py-1 ${
                        formState.heightUnit === "cm"
                          ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900"
                          : "border border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
                      }`}
                    >
                      cm
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setFormState((prev) => ({ ...prev, heightUnit: "ft" }))
                      }
                      className={`rounded-full px-3 py-1 ${
                        formState.heightUnit === "ft"
                          ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900"
                          : "border border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
                      }`}
                    >
                      ft/in
                    </button>
                  </div>

                  {formState.heightUnit === "cm" ? (
                    <input
                      aria-label="Height in centimeters"
                      type="number"
                      inputMode="decimal"
                      value={formState.heightCm}
                      onChange={(event) =>
                        setFormState((prev) => ({
                          ...prev,
                          heightCm: event.target.value,
                        }))
                      }
                      placeholder={`${HEIGHT_RANGE_CM.min}–${HEIGHT_RANGE_CM.max}`}
                      className="h-12 rounded-xl border border-slate-200 px-3 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950"
                    />
                  ) : (
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        aria-label="Height in feet"
                        type="number"
                        inputMode="numeric"
                        value={formState.heightFt}
                        onChange={(event) =>
                          setFormState((prev) => ({
                            ...prev,
                            heightFt: event.target.value,
                            heightCm: toNumberString(
                              convertFtInToCm(
                                Number(event.target.value || 0),
                                Number(prev.heightIn || 0),
                              ),
                            ),
                          }))
                        }
                        placeholder="ft"
                        className="h-12 rounded-xl border border-slate-200 px-3 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950"
                      />
                      <input
                        aria-label="Height in inches"
                        type="number"
                        inputMode="numeric"
                        value={formState.heightIn}
                        onChange={(event) =>
                          setFormState((prev) => ({
                            ...prev,
                            heightIn: event.target.value,
                            heightCm: toNumberString(
                              convertFtInToCm(
                                Number(prev.heightFt || 0),
                                Number(event.target.value || 0),
                              ),
                            ),
                          }))
                        }
                        placeholder="in"
                        className="h-12 rounded-xl border border-slate-200 px-3 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-white/10 dark:bg-slate-950"
                      />
                    </div>
                  )}
                </div>

                <div className="grid gap-2">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold">Activity level</p>
                    <button
                      type="button"
                      onClick={() => handleStartRecording("activity_level")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Re-record
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {ACTIVITY_LEVELS.map((level) => (
                      <button
                        key={level}
                        type="button"
                        onClick={() =>
                          setFormState((prev) => ({
                            ...prev,
                            activityLevel: level,
                          }))
                        }
                        className={`h-12 rounded-xl border text-sm font-semibold ${
                          formState.activityLevel === level
                            ? "border-indigo-600 bg-indigo-50 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-200"
                            : "border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
                        }`}
                      >
                        {level}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid gap-2">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold">Goal</p>
                    <button
                      type="button"
                      onClick={() => handleStartRecording("goal")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Re-record
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {GOALS.map((goal) => (
                      <button
                        key={goal}
                        type="button"
                        onClick={() =>
                          setFormState((prev) => ({ ...prev, goal }))
                        }
                        className={`h-12 rounded-xl border text-sm font-semibold ${
                          formState.goal === goal
                            ? "border-emerald-600 bg-emerald-50 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-200"
                            : "border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
                        }`}
                      >
                        {goal}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {warnings.length > 0 ? (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                  {warnings.map((warning) => (
                    <p key={warning.field}>{warning.message}</p>
                  ))}
                </div>
              ) : null}

              <div className="flex flex-col gap-3">
                <button
                  type="button"
                  onClick={() => setConfirmOpen(true)}
                  disabled={!canConfirm || phase === "submitting"}
                  className="h-12 rounded-full bg-slate-900 text-sm font-semibold text-white shadow-lg shadow-slate-900/20 hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200"
                >
                  Confirm and send
                </button>
                <button
                  type="button"
                  onClick={resetForm}
                  className="h-12 rounded-full border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/10"
                >
                  Start over
                </button>
              </div>
            </div>
          </section>
        ) : null}
      </main>

      <ConfirmDialog
        isOpen={confirmOpen}
        title="Send your profile?"
        description="We will send the confirmed profile to the backend."
        confirmLabel="Send"
        cancelLabel="Cancel"
        confirmTone="primary"
        isBusy={phase === "submitting"}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={handleSubmit}
      />
    </div>
  );
}
