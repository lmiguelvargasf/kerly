import { render, screen } from "@testing-library/react";

import { VoiceAgentStatus } from "./VoiceAgentStatus";

describe("VoiceAgentStatus", () => {
  it("renders connected listening state", () => {
    render(
      <VoiceAgentStatus
        connectionStatus="connected"
        isListening={true}
        isSpeaking={false}
      />,
    );

    expect(screen.getByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("Listening...")).toBeInTheDocument();
    expect(screen.getByText("Quiet")).toBeInTheDocument();
  });

  it("renders speaking state", () => {
    render(
      <VoiceAgentStatus
        connectionStatus="connected"
        isListening={true}
        isSpeaking={true}
      />,
    );

    expect(screen.getByText("Agent Speaking")).toBeInTheDocument();
  });
});
