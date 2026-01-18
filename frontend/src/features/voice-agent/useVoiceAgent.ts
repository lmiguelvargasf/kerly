"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type ConnectionStatus = "disconnected" | "connecting" | "connected" | "error";

type VoiceAgentState = {
  connectionStatus: ConnectionStatus;
  isListening: boolean;
  isSpeaking: boolean;
  errorMessage: string | null;
  start: () => Promise<void>;
  stop: () => void;
};

const INPUT_SAMPLE_RATE = 16_000;
const OUTPUT_SAMPLE_RATE = 24_000;
const VAD_THRESHOLD = 0.02;
const VAD_SILENCE_MS = 300;
const PROCESSOR_BUFFER_SIZE = 2048;

function buildWebSocketUrl(token: string) {
  const restEndpoint =
    process.env.NEXT_PUBLIC_REST_ENDPOINT ?? "http://localhost:8000/api";
  const restUrl = new URL(restEndpoint);
  const wsProtocol = restUrl.protocol === "https:" ? "wss:" : "ws:";
  const basePath = restUrl.pathname.replace(/\/api\/?$/, "");
  const wsPath = `${basePath}/ws/chat`.replace(/\/\/+/, "/");
  const wsUrl = new URL(wsPath, `${wsProtocol}//${restUrl.host}`);
  wsUrl.searchParams.set("token", token);
  return wsUrl.toString();
}

function pcm16ToFloat32(buffer: ArrayBuffer) {
  const pcm = new Int16Array(buffer);
  const float32 = new Float32Array(pcm.length);
  for (let i = 0; i < pcm.length; i += 1) {
    float32[i] = pcm[i] / 32768;
  }
  return float32;
}

function float32ToPcm16(samples: Float32Array) {
  const pcm = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i += 1) {
    const sample = Math.max(-1, Math.min(1, samples[i]));
    pcm[i] = sample < 0 ? sample * 32768 : sample * 32767;
  }
  return pcm;
}

function calculateRms(samples: Float32Array) {
  let sum = 0;
  for (let i = 0; i < samples.length; i += 1) {
    sum += samples[i] * samples[i];
  }
  return Math.sqrt(sum / samples.length);
}

export function useVoiceAgent(): VoiceAgentState {
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionStatus>("disconnected");
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const inputContextRef = useRef<AudioContext | null>(null);
  const outputContextRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const inputSourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const playbackNodesRef = useRef<AudioBufferSourceNode[]>([]);
  const playbackTimeRef = useRef(0);
  const speechActiveRef = useRef(false);
  const lastSpeechMsRef = useRef(0);
  const isAgentSpeakingRef = useRef(false);

  const updateSpeakingState = useCallback((value: boolean) => {
    isAgentSpeakingRef.current = value;
    setIsSpeaking(value);
  }, []);

  const stopPlayback = useCallback(() => {
    for (const node of playbackNodesRef.current) {
      try {
        node.stop();
      } catch {
        // ignore stop errors
      }
    }
    playbackNodesRef.current = [];
    if (outputContextRef.current) {
      playbackTimeRef.current = outputContextRef.current.currentTime;
    } else {
      playbackTimeRef.current = 0;
    }
    updateSpeakingState(false);
  }, [updateSpeakingState]);

  const handleIncomingAudio = useCallback(
    async (buffer: ArrayBuffer) => {
      const outputContext = outputContextRef.current;
      if (!outputContext) {
        return;
      }
      if (outputContext.state === "suspended") {
        await outputContext.resume();
      }
      const float32 = pcm16ToFloat32(buffer);
      const audioBuffer = outputContext.createBuffer(
        1,
        float32.length,
        OUTPUT_SAMPLE_RATE,
      );
      audioBuffer.getChannelData(0).set(float32);
      const source = outputContext.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(outputContext.destination);
      const startAt = Math.max(
        playbackTimeRef.current,
        outputContext.currentTime,
      );
      source.start(startAt);
      playbackTimeRef.current = startAt + audioBuffer.duration;
      playbackNodesRef.current.push(source);
      updateSpeakingState(true);

      source.onended = () => {
        playbackNodesRef.current = playbackNodesRef.current.filter(
          (node) => node !== source,
        );
        if (playbackNodesRef.current.length === 0) {
          updateSpeakingState(false);
        }
      };
    },
    [updateSpeakingState],
  );

  const sendClientMessage = useCallback((payload: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    ws.send(JSON.stringify(payload));
  }, []);

  const handleSpeechStart = useCallback(() => {
    if (speechActiveRef.current) {
      return;
    }
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    speechActiveRef.current = true;
    if (isAgentSpeakingRef.current) {
      stopPlayback();
      sendClientMessage({ type: "control", action: "clear_buffer" });
      return;
    }
    sendClientMessage({ type: "vad", event: "start" });
  }, [sendClientMessage, stopPlayback]);

  const handleSpeechEnd = useCallback(() => {
    if (!speechActiveRef.current) {
      return;
    }
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      speechActiveRef.current = false;
      return;
    }
    speechActiveRef.current = false;
    sendClientMessage({ type: "vad", event: "end" });
  }, [sendClientMessage]);

  const setupAudio = useCallback(async () => {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        sampleRate: INPUT_SAMPLE_RATE,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });

    const inputContext = new AudioContext({ sampleRate: INPUT_SAMPLE_RATE });
    const outputContext = new AudioContext({ sampleRate: OUTPUT_SAMPLE_RATE });
    const source = inputContext.createMediaStreamSource(stream);
    const processor = inputContext.createScriptProcessor(
      PROCESSOR_BUFFER_SIZE,
      1,
      1,
    );

    processor.onaudioprocess = (event) => {
      const inputData = event.inputBuffer.getChannelData(0);
      const rms = calculateRms(inputData);
      const now = performance.now();
      if (rms > VAD_THRESHOLD) {
        lastSpeechMsRef.current = now;
        handleSpeechStart();
      } else if (
        speechActiveRef.current &&
        now - lastSpeechMsRef.current > VAD_SILENCE_MS
      ) {
        handleSpeechEnd();
      }

      if (!speechActiveRef.current) {
        return;
      }
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        return;
      }
      const pcm16 = float32ToPcm16(inputData);
      ws.send(pcm16.buffer);
    };

    source.connect(processor);
    processor.connect(inputContext.destination);

    mediaStreamRef.current = stream;
    inputContextRef.current = inputContext;
    outputContextRef.current = outputContext;
    processorRef.current = processor;
    inputSourceRef.current = source;
    setIsListening(true);
  }, [handleSpeechEnd, handleSpeechStart]);

  const cleanupAudio = useCallback(() => {
    processorRef.current?.disconnect();
    inputSourceRef.current?.disconnect();
    processorRef.current = null;
    inputSourceRef.current = null;

    if (mediaStreamRef.current) {
      for (const track of mediaStreamRef.current.getTracks()) {
        track.stop();
      }
      mediaStreamRef.current = null;
    }

    if (inputContextRef.current) {
      void inputContextRef.current.close();
      inputContextRef.current = null;
    }
    if (outputContextRef.current) {
      void outputContextRef.current.close();
      outputContextRef.current = null;
    }

    stopPlayback();
    setIsListening(false);
    speechActiveRef.current = false;
  }, [stopPlayback]);

  const stop = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
    cleanupAudio();
    setConnectionStatus("disconnected");
  }, [cleanupAudio]);

  const start = useCallback(async () => {
    if (connectionStatus === "connecting" || connectionStatus === "connected") {
      return;
    }
    setErrorMessage(null);
    setConnectionStatus("connecting");

    const token = localStorage.getItem("token");
    if (!token) {
      setErrorMessage("Missing authentication token.");
      setConnectionStatus("error");
      return;
    }

    await setupAudio();

    const ws = new WebSocket(buildWebSocketUrl(token));
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      setConnectionStatus("connected");
    };

    ws.onerror = () => {
      setErrorMessage("WebSocket connection error.");
      setConnectionStatus("error");
    };

    ws.onclose = () => {
      setConnectionStatus("disconnected");
      cleanupAudio();
    };

    ws.onmessage = (event) => {
      if (typeof event.data === "string") {
        const payload = _parseJsonMessage(event.data);
        if (payload?.type === "control" && payload.action === "clear_buffer") {
          stopPlayback();
        }
        if (payload?.type === "error" && typeof payload.message === "string") {
          setErrorMessage(payload.message);
          setConnectionStatus("error");
        }
        return;
      }
      if (event.data instanceof ArrayBuffer) {
        void handleIncomingAudio(event.data);
      }
    };
  }, [
    cleanupAudio,
    connectionStatus,
    handleIncomingAudio,
    setupAudio,
    stopPlayback,
  ]);

  useEffect(() => () => stop(), [stop]);

  return {
    connectionStatus,
    isListening,
    isSpeaking,
    errorMessage,
    start,
    stop,
  };
}

function _parseJsonMessage(text: string) {
  try {
    const payload = JSON.parse(text);
    return typeof payload === "object" && payload !== null ? payload : null;
  } catch {
    return null;
  }
}
