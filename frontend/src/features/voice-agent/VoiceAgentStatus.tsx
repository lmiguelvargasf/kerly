type VoiceAgentStatusProps = {
  connectionStatus: "disconnected" | "connecting" | "connected" | "error";
  isListening: boolean;
  isSpeaking: boolean;
};

const connectionLabels: Record<
  VoiceAgentStatusProps["connectionStatus"],
  string
> = {
  disconnected: "Disconnected",
  connecting: "Connecting",
  connected: "Connected",
  error: "Error",
};

const connectionStyles: Record<
  VoiceAgentStatusProps["connectionStatus"],
  string
> = {
  disconnected:
    "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-200",
  connecting:
    "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-200",
  connected:
    "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-200",
  error: "bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-200",
};

export function VoiceAgentStatus({
  connectionStatus,
  isListening,
  isSpeaking,
}: VoiceAgentStatusProps) {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-white/10 bg-white/80 p-4 text-sm text-slate-900 shadow-sm backdrop-blur dark:bg-slate-950/60 dark:text-slate-100">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500 dark:text-slate-300">
          Connection
        </span>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${
            connectionStyles[connectionStatus]
          }`}
        >
          {connectionLabels[connectionStatus]}
        </span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500 dark:text-slate-300">
          Listening
        </span>
        <span className="text-sm font-medium">
          {isListening ? "Listening..." : "Idle"}
        </span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-500 dark:text-slate-300">
          Agent
        </span>
        <span className="text-sm font-medium">
          {isSpeaking ? "Agent Speaking" : "Quiet"}
        </span>
      </div>
    </div>
  );
}
