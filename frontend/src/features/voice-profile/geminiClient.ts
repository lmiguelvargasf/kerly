import type { ParsedProfileResult } from "./types";
import { validateParsedProfileResult } from "./utils";

const DEFAULT_GEMINI_ENDPOINT =
  "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent";

type GeminiParseInput = {
  audio: Blob;
  locale?: string;
  transcript?: string;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

const readTextFromGeminiResponse = (payload: unknown): string | null => {
  if (!isRecord(payload)) return null;
  const candidates = payload.candidates;
  if (!Array.isArray(candidates) || candidates.length === 0) return null;
  const candidate = candidates[0];
  if (!isRecord(candidate)) return null;
  const content = candidate.content;
  if (!isRecord(content)) return null;
  const parts = content.parts;
  if (!Array.isArray(parts) || parts.length === 0) return null;
  const part = parts[0];
  if (!isRecord(part)) return null;
  const text = part.text;
  return typeof text === "string" ? text : null;
};

const blobToBase64 = async (blob: Blob) => {
  const buffer = await blob.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
};

export async function parseVoiceProfileWithGemini({
  audio,
  locale,
  transcript,
}: GeminiParseInput): Promise<ParsedProfileResult> {
  const apiKey = process.env.NEXT_PUBLIC_GEMINI_API_KEY;
  if (!apiKey) {
    throw new Error("Missing NEXT_PUBLIC_GEMINI_API_KEY.");
  }

  const endpoint =
    process.env.NEXT_PUBLIC_GEMINI_ENDPOINT ?? DEFAULT_GEMINI_ENDPOINT;
  const url = new URL(endpoint);
  if (!url.searchParams.get("key")) {
    url.searchParams.set("key", apiKey);
  }

  const audioBase64 = await blobToBase64(audio);

  const schema = {
    type: "object",
    properties: {
      weight: {
        type: "object",
        nullable: true,
        properties: {
          value: { type: "number", nullable: true },
          unit: { type: "string", nullable: true, enum: ["kg", "lb"] },
        },
      },
      height: {
        type: "object",
        nullable: true,
        properties: {
          value_cm: { type: "number", nullable: true },
        },
      },
      activity_level: {
        type: "string",
        nullable: true,
        enum: ["sedentary", "light", "moderate", "high"],
      },
      goal: {
        type: "string",
        nullable: true,
        enum: ["lose", "maintain", "gain"],
      },
      confidence: { type: "number" },
      missing_fields: {
        type: "array",
        items: {
          type: "string",
          enum: ["weight", "height", "activity_level", "goal"],
        },
      },
    },
  } satisfies Record<string, unknown>;

  const response = await fetch(url.toString(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      systemInstruction: {
        parts: [
          {
            text: "Extract a structured fitness profile. Return only valid JSON. No medical advice.",
          },
        ],
      },
      contents: [
        {
          role: "user",
          parts: [
            {
              inlineData: {
                mimeType: audio.type || "audio/webm",
                data: audioBase64,
              },
            },
            transcript
              ? {
                  text: `Transcript (${locale ?? "en-US"}): ${transcript}`,
                }
              : null,
          ].filter(Boolean),
        },
      ],
      generationConfig: {
        responseMimeType: "application/json",
        responseSchema: schema,
        temperature: 0.2,
      },
    }),
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(
      errorText
        ? `Gemini request failed: ${errorText}`
        : "Gemini request failed.",
    );
  }

  const payload = (await response.json()) as unknown;
  const text = readTextFromGeminiResponse(payload);
  if (!text) {
    throw new Error("Gemini response missing JSON text.");
  }

  const parsed = JSON.parse(text) as unknown;
  const { data, issues } = validateParsedProfileResult(parsed);
  if (!data) {
    const message = issues.map((issue) => issue.message).join(" ");
    throw new Error(message || "Invalid Gemini response.");
  }

  return data;
}
