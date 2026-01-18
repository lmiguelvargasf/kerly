import { VoiceAgentPanel } from "@/features/voice-agent/VoiceAgentPanel.client";

export default function VoiceAgentPage() {
  return (
    <div className="min-h-screen bg-slate-950 px-6 py-12">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-8">
        <VoiceAgentPanel />
      </div>
    </div>
  );
}
