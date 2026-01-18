"use client";

export default function VoiceIntakeError({
  error,
}: {
  error: Error & { digest?: string };
}) {
  return (
    <div className="flex min-h-screen items-center justify-center p-8 text-center text-sm text-red-600">
      Something went wrong: {error.message}
    </div>
  );
}
