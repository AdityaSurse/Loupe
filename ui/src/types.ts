export type VoiceState = "idle" | "listening" | "thinking" | "speaking";
export type OrbState =
  | "idle"
  | "listening"
  | "thinking"
  | "acting"
  | "speaking"
  | "waiting_confirm"
  | "disconnected";
export type InputMode = "typing" | "voice";

export interface LoupeEvent {
  type: string;
  source?: string;
  timestamp?: number;
  payload?: Record<string, unknown>;
}

export interface TranscriptLine {
  id: string;
  speaker: "user" | "loupe";
  text: string;
  timestamp: number;
  partial?: boolean;
  spoken?: boolean;
  readAloud?: boolean;
  streaming?: boolean;
  error?: boolean;
  model?: string;
  durationMs?: number;
  tools?: TaskStep[];
  retryText?: string;
}

export interface FileEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size: number;
}

export interface TaskStep {
  id: string;
  tool: string;
  status: "running" | "done" | "error" | "waiting";
  startedAt: number;
  durationMs?: number;
  summary: string;
  args?: Record<string, unknown>;
  result?: string;
  retried?: boolean;
}

export type GitChangeCode = "M" | "A" | "D";

export interface ConfirmPrompt {
  tool: string;
  risk: string;
  summary: string;
  preview?: string;
  targets?: string[];
  timeoutS?: number;
}

export interface DrawerTab {
  id: string;
  kind: "diff" | "file" | "office" | "video";
  title: string;
  path?: string;
  content?: string;
  diff?: string;
  timestamp?: number;
}
