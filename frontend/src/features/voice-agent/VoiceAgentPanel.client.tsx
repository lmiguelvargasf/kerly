"use client";

import { ErrorMessage } from "@/components/ui";
import { useVoiceAgent } from "./useVoiceAgent";
import { VoiceAgentStatus } from "./VoiceAgentStatus";

export function VoiceAgentPanel() {
  const {
    connectionStatus,
    isListening,
    isSpeaking,
    errorMessage,
    start,
    stop,
  } = useVoiceAgent();

  const isConnected = connectionStatus === "connected";
  const isConnecting = connectionStatus === "connecting";

  return (
    <section className="space-y-6 rounded-3xl border border-white/10 bg-slate-950/70 p-6 text-white shadow-xl">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.3em] text-emerald-300">
          Voice Agent
        </p>
        <h1 className="text-2xl font-semibold">Talk through your plan</h1>
        <p className="text-sm text-slate-200">
          Speak naturally and the agent will ask for your weight, height,
          activity level, and goal.
        </p>
      </div>

      <VoiceAgentStatus
        connectionStatus={connectionStatus}
        isListening={isListening}
        isSpeaking={isSpeaking}
      />

      {errorMessage ? <ErrorMessage message={errorMessage} /> : null}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => void start()}
          disabled={isConnected || isConnecting}
          className="rounded-full bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-900 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-emerald-500/40"
        >
          {isConnecting ? "Connecting..." : "Start listening"}
        </button>
        <button
          type="button"
          onClick={stop}
          disabled={!isConnected && !isConnecting}
          className="rounded-full border border-white/20 px-4 py-2 text-sm font-semibold text-white transition hover:border-white/40 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Stop
        </button>
      </div>

      <div className="text-xs text-slate-400">
        Tip: use headphones to avoid feedback while the agent is speaking.
      </div>
    </section>
  );
}
