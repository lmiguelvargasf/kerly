import type { Meta, StoryObj } from "@storybook/react";

import { VoiceAgentStatus } from "./VoiceAgentStatus";

const meta = {
  title: "Features/VoiceAgent/Status",
  component: VoiceAgentStatus,
  parameters: {
    layout: "centered",
  },
  tags: ["autodocs"],
  argTypes: {
    connectionStatus: {
      control: "select",
      options: ["disconnected", "connecting", "connected", "error"],
    },
    isListening: { control: "boolean" },
    isSpeaking: { control: "boolean" },
  },
} satisfies Meta<typeof VoiceAgentStatus>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Connected: Story = {
  args: {
    connectionStatus: "connected",
    isListening: true,
    isSpeaking: false,
  },
};

export const Speaking: Story = {
  args: {
    connectionStatus: "connected",
    isListening: true,
    isSpeaking: true,
  },
};

export const ErrorState: Story = {
  args: {
    connectionStatus: "error",
    isListening: false,
    isSpeaking: false,
  },
};
