import { useCallback, useEffect, useRef, useState } from "react";
import type {
  ConfirmPrompt,
  DrawerTab,
  FileEntry,
  GitChangeCode,
  InputMode,
  LoupeEvent,
  OrbState,
  TaskStep,
  TranscriptLine,
  VoiceState,
} from "../types";

const isViteDev = typeof window !== "undefined" && window.location.port === "5173";
export const API_BASE =
  typeof window !== "undefined" && !isViteDev && window.location.origin.startsWith("http")
    ? window.location.origin
    : "http://127.0.0.1:7420";
export const WS_URL = API_BASE.replace(/^http/, "ws") + "/ws";

function classifyArtifact(path: string): DrawerTab["kind"] {
  const lower = path.toLowerCase();
  if (lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".mkv")) {
    return "video";
  }
  if (lower.endsWith(".pptx") || lower.endsWith(".xlsx") || lower.endsWith(".docx")) {
    return "office";
  }
  return "file";
}

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function dbfsToLevel(dbfs: number): number {
  return clamp01((dbfs + 55) / 48);
}

function asVoiceState(value: unknown): VoiceState | null {
  if (value === "idle" || value === "listening" || value === "thinking" || value === "speaking") {
    return value;
  }
  return null;
}

function asInputMode(value: unknown): InputMode | null {
  if (value === "typing" || value === "voice") {
    return value;
  }
  return null;
}

export interface LoupeState {
  connected: boolean;
  mode: InputMode;
  micActive: boolean;
  voiceState: VoiceState;
  orbState: OrbState;
  micDbfs: number;
  micLevel: number;
  ttsLevel: number;
  activeTool: string | null;
  modelName: string;
  availableModels: string[];
  workspace: string | null;
  transcripts: TranscriptLine[];
  partialTranscript: string;
  tasks: TaskStep[];
  touchedFiles: Set<string>;
  gitStatus: Record<string, GitChangeCode>;
  confirmPrompt: ConfirmPrompt | null;
  voiceConfirmedToken: number;
  drawerTabs: DrawerTab[];
  activeDrawerId: string | null;
  setActiveDrawerId: (id: string | null) => void;
  sendMessage: (text: string) => void;
  sendCancel: () => void;
  readAloud: (text: string) => void;
  setModel: (model: string) => void;
  clearTranscripts: () => void;
  setMode: (nextMode: InputMode) => void;
  toggleMic: () => void;
  sendConfirm: (approved: boolean) => void;
  openFile: (entry: FileEntry, preferDiff?: boolean) => Promise<void>;
  rootEntries: FileEntry[];
  filesLoading: boolean;
  filesError: string | null;
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  refreshTree: () => Promise<void>;
}

export function useLoupeSocket(): LoupeState {
  const [connected, setConnected] = useState(false);
  const [mode, setModeState] = useState<InputMode>("typing");
  const [micActive, setMicActive] = useState(false);
  const [voiceState, setVoiceState] = useState<VoiceState>("idle");
  const [micDbfs, setMicDbfs] = useState(-60);
  const [micLevel, setMicLevel] = useState(0);
  const [ttsLevel, setTtsLevel] = useState(0);
  const [modelName, setModelName] = useState("ollama:qwen2.5:7b");
  const [availableModels, setAvailableModels] = useState<string[]>([
    "qwen2.5:7b",
    "qwen2.5-coder:7b",
    "qwen2.5vl:7b",
    "llama3.2:3b",
  ]);
  const [workspace, setWorkspace] = useState<string | null>(null);
  const [transcripts, setTranscripts] = useState<TranscriptLine[]>([]);
  const [partialTranscript, setPartialTranscript] = useState("");
  const [tasks, setTasks] = useState<TaskStep[]>([]);
  const [touchedFiles, setTouchedFiles] = useState<Set<string>>(() => new Set());
  const [gitStatus, setGitStatus] = useState<Record<string, GitChangeCode>>({});
  const [confirmPrompt, setConfirmPrompt] = useState<ConfirmPrompt | null>(null);
  const [voiceConfirmedToken, setVoiceConfirmedToken] = useState(0);
  const [drawerTabs, setDrawerTabs] = useState<DrawerTab[]>([]);
  const [activeDrawerId, setActiveDrawerId] = useState<string | null>(null);
  const [rootEntries, setRootEntries] = useState<FileEntry[]>([]);
  const [filesLoading, setFilesLoading] = useState(false);
  const [filesError, setFilesError] = useState<string | null>(null);

  const retryDelayRef = useRef(800);
  const socketRef = useRef<WebSocket | null>(null);
  const unmountedRef = useRef(false);
  const lastUserPromptRef = useRef<{ text: string; at: number } | null>(null);
  const pendingToolsRef = useRef<TaskStep[]>([]);
  const modelNameRef = useRef(modelName);

  useEffect(() => {
    modelNameRef.current = modelName;
  }, [modelName]);

  const loadDirectory = useCallback(async (path: string): Promise<FileEntry[]> => {
    const res = await fetch(`${API_BASE}/files?path=${encodeURIComponent(path)}`);
    if (!res.ok) return [];
    const data = (await res.json()) as { kind: string; entries?: FileEntry[] };
    return data.kind === "dir" && data.entries ? data.entries : [];
  }, []);

  const refreshTree = useCallback(async () => {
    setFilesLoading(true);
    setFilesError(null);
    try {
      const res = await fetch(`${API_BASE}/files?path=.`);
      if (!res.ok) {
        setFilesError(`Could not load workspace (${res.status}).`);
        return;
      }
      const data = (await res.json()) as { kind: string; entries?: FileEntry[] };
      setRootEntries(data.kind === "dir" && data.entries ? data.entries : []);
    } catch {
      setFilesError("Server unreachable — waiting to reconnect.");
    } finally {
      setFilesLoading(false);
    }
  }, []);

  const upsertTab = useCallback((tab: DrawerTab) => {
    setDrawerTabs((prev) => {
      const idx = prev.findIndex((t) => t.id === tab.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = tab;
        return next;
      }
      return [tab, ...prev].slice(0, 12);
    });
    setActiveDrawerId(tab.id);
  }, []);

  const openFile = useCallback(
    async (entry: FileEntry, preferDiff = false) => {
      if (preferDiff) {
        const diffTab = drawerTabs.find(
          (t) =>
            t.kind === "diff" &&
            (t.path === entry.path ||
              t.path?.endsWith(`/${entry.path}`) ||
              t.title === entry.name),
        );
        if (diffTab) {
          setActiveDrawerId(diffTab.id);
          return;
        }
      }
      const kind = classifyArtifact(entry.path);
      if (kind === "office" || kind === "video") {
        upsertTab({
          id: `file:${entry.path}`,
          kind,
          title: entry.name,
          path: entry.path,
          timestamp: Date.now(),
        });
        return;
      }
      try {
        const res = await fetch(`${API_BASE}/files?path=${encodeURIComponent(entry.path)}`);
        if (!res.ok) return;
        const data = (await res.json()) as { content?: string };
        upsertTab({
          id: `file:${entry.path}`,
          kind: "file",
          title: entry.name,
          path: entry.path,
          content: data.content ?? "",
          timestamp: Date.now(),
        });
      } catch {
        // Ignore transient fetch errors.
      }
    },
    [drawerTabs, upsertTab],
  );

  const sendMessage = useCallback((text: string) => {
    const cleaned = text.trim();
    if (!cleaned) return;
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "message", text: cleaned }));
      return;
    }
    void fetch(`${API_BASE}/message`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: cleaned }),
    });
  }, []);

  const sendCancel = useCallback(() => {
    setConfirmPrompt(null);
    setPartialTranscript("");
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "cancel" }));
      return;
    }
    void fetch(`${API_BASE}/cancel`, { method: "POST" });
  }, []);

  const setModel = useCallback((model: string) => {
    const cleaned = model.trim();
    if (!cleaned) return;
    setModelName((prev) => {
      const provider = prev.includes(":") ? prev.split(":")[0] : "ollama";
      return cleaned.includes(":") ? cleaned : `${provider}:${cleaned}`;
    });
    const bare = cleaned.includes(":") ? cleaned.split(":").slice(1).join(":") : cleaned;
    setAvailableModels((prev) => (prev.includes(bare) ? prev : [bare, ...prev]));
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "set_model", model: cleaned }));
    }
  }, []);

  const readAloud = useCallback((text: string) => {
    const cleaned = text.trim();
    if (!cleaned) return;
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "speak", text: cleaned }));
    }
  }, []);

  const clearTranscripts = useCallback(() => {
    setTranscripts([]);
    setPartialTranscript("");
    pendingToolsRef.current = [];
  }, []);

  const setMode = useCallback((nextMode: InputMode) => {
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "set_mode", mode: nextMode }));
      return;
    }
    void fetch(`${API_BASE}/mode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: nextMode }),
    });
  }, []);

  const toggleMic = useCallback(() => {
    setMode(mode === "voice" ? "typing" : "voice");
  }, [mode, setMode]);

  const sendConfirm = useCallback((approved: boolean) => {
    setConfirmPrompt(null);
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "confirm", approved }));
      return;
    }
    void fetch(`${API_BASE}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    });
  }, []);

  const handleEvent = useCallback(
    (event: LoupeEvent) => {
      const payload = event.payload ?? {};
      const now = event.timestamp ? event.timestamp * 1000 : Date.now();

      switch (event.type) {
        case "hello": {
          const st = asVoiceState(payload.state);
          if (st) setVoiceState(st);
          const m = asInputMode(payload.mode);
          if (m) setModeState(m);
          if (typeof payload.mic_active === "boolean") setMicActive(payload.mic_active);
          if (typeof payload.model === "string" && payload.model) {
            setModelName(payload.model);
            const bare = payload.model.includes(":")
              ? payload.model.split(":").slice(1).join(":")
              : payload.model;
            setAvailableModels((prev) => (prev.includes(bare) ? prev : [bare, ...prev]));
          }
          if (Array.isArray(payload.models)) {
            const list = payload.models
              .map((m) => String(m).trim())
              .filter(Boolean);
            if (list.length > 0) setAvailableModels(list);
          }
          if (typeof payload.workspace === "string") setWorkspace(payload.workspace);
          if (payload.git_status && typeof payload.git_status === "object") {
            setGitStatus(payload.git_status as Record<string, GitChangeCode>);
          }
          void refreshTree();
          break;
        }
        case "git_status": {
          if (payload.files && typeof payload.files === "object") {
            setGitStatus(payload.files as Record<string, GitChangeCode>);
          }
          break;
        }
        case "mode_change": {
          const m = asInputMode(payload.mode);
          if (m) setModeState(m);
          if (typeof payload.mic_active === "boolean") setMicActive(payload.mic_active);
          break;
        }
        case "state_change": {
          const st = asVoiceState(payload.to);
          if (st) {
            setVoiceState(st);
            if (st !== "listening") setMicLevel(0);
            if (st !== "speaking") setTtsLevel(0);
          }
          if (st === "idle") {
            setPartialTranscript("");
            setConfirmPrompt(null);
          }
          break;
        }
        case "mic_level": {
          if (typeof payload.level === "number") {
            const lvl = clamp01(payload.level);
            setMicLevel(lvl);
            setMicDbfs(-55 + lvl * 48);
          } else if (typeof payload.dbfs === "number") {
            setMicDbfs(payload.dbfs);
            setMicLevel(dbfsToLevel(payload.dbfs));
          }
          break;
        }
        case "tts_level": {
          if (typeof payload.level === "number") {
            setTtsLevel(clamp01(payload.level));
          } else if (typeof payload.dbfs === "number") {
            setTtsLevel(dbfsToLevel(payload.dbfs));
          }
          break;
        }
        case "thinking": {
          if (typeof payload.provider === "string" && typeof payload.model === "string") {
            setModelName(`${payload.provider}:${payload.model}`);
            setAvailableModels((prev) =>
              prev.includes(String(payload.model)) ? prev : [String(payload.model), ...prev],
            );
          }
          break;
        }
        case "partial_transcript": {
          setPartialTranscript(String(payload.text ?? ""));
          break;
        }
        case "transcript": {
          const text = String(payload.text ?? "").trim();
          setPartialTranscript("");
          if (text) {
            const spoken = event.source !== "browser";
            const lower = text.toLowerCase();
            if (
              spoken &&
              (lower === "confirm" || lower === "yes" || lower === "yes, do it" || lower === "yes do it")
            ) {
              setVoiceConfirmedToken((n) => n + 1);
            }
            lastUserPromptRef.current = { text, at: now };
            pendingToolsRef.current = [];
            setTranscripts((prev) => [
              ...prev.slice(-60),
              {
                id: `u_${now}_${prev.length}`,
                speaker: "user",
                text,
                timestamp: now,
                spoken,
              },
            ]);
          }
          setConfirmPrompt(null);
          break;
        }
        case "speak": {
          const text = String(payload.text ?? "").trim();
          if (text) {
            const lastUser = lastUserPromptRef.current;
            const durationMs = lastUser ? Math.max(0, Math.round(now - lastUser.at)) : undefined;
            const toolsSnapshot =
              pendingToolsRef.current.length > 0 ? [...pendingToolsRef.current] : undefined;
            pendingToolsRef.current = [];
            setTranscripts((prev) => {
              const idx = prev.length - 1;
              if (idx >= 0 && prev[idx].speaker === "loupe" && prev[idx].streaming) {
                const next = [...prev];
                next[idx] = {
                  ...next[idx],
                  text,
                  streaming: false,
                  readAloud: true,
                  durationMs: next[idx].durationMs ?? durationMs,
                  tools: next[idx].tools ?? toolsSnapshot,
                };
                return next;
              }
              return [
                ...prev.slice(-60),
                {
                  id: `l_${now}_${prev.length}`,
                  speaker: "loupe",
                  text,
                  timestamp: now,
                  readAloud: true,
                  model: modelNameRef.current,
                  durationMs,
                  tools: toolsSnapshot,
                  retryText: lastUser?.text,
                },
              ];
            });
          }
          break;
        }
        case "reply_chunk":
        case "token": {
          const chunk = String(payload.text ?? payload.delta ?? "");
          if (chunk) {
            const lastUser = lastUserPromptRef.current;
            setTranscripts((prev) => {
              const idx = prev.length - 1;
              if (idx >= 0 && prev[idx].speaker === "loupe" && prev[idx].streaming) {
                const next = [...prev];
                next[idx] = { ...next[idx], text: next[idx].text + chunk };
                return next;
              }
              return [
                ...prev.slice(-60),
                {
                  id: `s_${now}_${prev.length}`,
                  speaker: "loupe",
                  text: chunk,
                  timestamp: now,
                  streaming: true,
                  model: modelNameRef.current,
                  retryText: lastUser?.text,
                },
              ];
            });
          }
          break;
        }
        case "reply": {
          const say = String(payload.say ?? "").trim();
          const show = String(payload.show ?? "").trim();
          const content = show || say;
          if (event.source === "brain.agent" && content) {
            const lastUser = lastUserPromptRef.current;
            const durationMs = lastUser ? Math.max(0, Math.round(now - lastUser.at)) : undefined;
            const toolsSnapshot =
              pendingToolsRef.current.length > 0 ? [...pendingToolsRef.current] : undefined;
            pendingToolsRef.current = [];
            setTranscripts((prev) => {
              const idx = prev.length - 1;
              if (idx >= 0 && prev[idx].speaker === "loupe" && prev[idx].streaming) {
                const next = [...prev];
                next[idx] = {
                  ...next[idx],
                  text: content,
                  streaming: false,
                  durationMs,
                  tools: next[idx].tools ?? toolsSnapshot,
                  retryText: lastUser?.text,
                };
                return next;
              }
              return [
                ...prev.slice(-60),
                {
                  id: `r_${now}_${prev.length}`,
                  speaker: "loupe",
                  text: content,
                  timestamp: now,
                  model: modelNameRef.current,
                  durationMs,
                  tools: toolsSnapshot,
                  retryText: lastUser?.text,
                },
              ];
            });
          }
          if (show.includes("```") || show.includes("@@")) {
            upsertTab({
              id: `reply:${now}`,
              kind: show.includes("@@") ? "diff" : "file",
              title: show.includes("@@") ? "Diff Preview" : "Details",
              content: show,
              diff: show.includes("@@") ? show : undefined,
              timestamp: now,
            });
          }
          break;
        }
        case "error": {
          const errText = String(payload.message ?? payload.error ?? "Something went wrong.");
          const lastUser = lastUserPromptRef.current;
          setTranscripts((prev) => [
            ...prev.slice(-60),
            {
              id: `e_${now}_${prev.length}`,
              speaker: "loupe",
              text: errText,
              timestamp: now,
              error: true,
              model: modelNameRef.current,
              retryText: lastUser?.text,
            },
          ]);
          break;
        }
        case "tool_call": {
          const tool = String(payload.tool ?? "tool");
          const args = (payload.arguments ?? {}) as Record<string, unknown>;
          const argPath = typeof args.path === "string" ? args.path : undefined;
          if (argPath) {
            setTouchedFiles((prev) => new Set(prev).add(argPath));
            if (tool === "write_file" || tool === "apply_patch") {
              setGitStatus((prev) => (prev[argPath] ? prev : { ...prev, [argPath]: "M" }));
            } else if (tool === "delete") {
              setGitStatus((prev) => ({ ...prev, [argPath]: "D" }));
            }
          }
          const summary = argPath
            ? argPath
            : typeof args.command === "string"
              ? args.command
              : typeof args.query === "string"
                ? args.query
                : "";
          const step: TaskStep = {
            id: `t_${now}_${Math.random().toString(36).slice(2, 6)}`,
            tool,
            status: "running",
            startedAt: now,
            summary,
            args,
          };
          pendingToolsRef.current = [...pendingToolsRef.current, step];
          setTasks((prev) => {
            const retried = prev.length > 0 && prev[0].tool === tool && prev[0].status === "error";
            const nextStep = retried ? { ...step, retried: true } : step;
            return [nextStep, ...prev.slice(0, 39)];
          });
          break;
        }
        case "tool_result": {
          const tool = String(payload.tool ?? "tool");
          const result = String(payload.result ?? "");
          const isErr =
            result.startsWith("Error") ||
            result.startsWith("Refused") ||
            result.startsWith("Blocked") ||
            result.startsWith("Cancelled");
          pendingToolsRef.current = pendingToolsRef.current.map((step) => {
            if (step.tool === tool && (step.status === "running" || step.status === "waiting")) {
              return {
                ...step,
                status: isErr ? "error" : "done",
                durationMs: Math.max(1, Math.round(now - step.startedAt)),
                result,
              };
            }
            return step;
          });
          setTasks((prev) => {
            const idx = prev.findIndex(
              (t) => t.tool === tool && (t.status === "running" || t.status === "waiting"),
            );
            if (idx === -1) return prev;
            const next = [...prev];
            next[idx] = {
              ...next[idx],
              status: isErr ? "error" : "done",
              durationMs: Math.max(1, Math.round(now - next[idx].startedAt)),
              result,
            };
            return next;
          });
          void refreshTree();
          break;
        }
        case "confirm_request": {
          const tool = String(payload.tool ?? "action");
          const preview = typeof payload.preview === "string" ? payload.preview : undefined;
          const rawTargets = Array.isArray(payload.targets)
            ? payload.targets.map((x) => String(x))
            : [];
          const headerMatches = preview
            ? Array.from(preview.matchAll(/^\+\+\+\s+(?:b\/)?(.+)$/gm)).map((m) => m[1].trim())
            : [];
          const targets =
            rawTargets.length > 0
              ? rawTargets
              : headerMatches.length > 0
                ? headerMatches
                : typeof payload.path === "string"
                  ? [payload.path]
                  : [];
          const timeoutS =
            typeof payload.timeout_s === "number" && payload.timeout_s > 0
              ? payload.timeout_s
              : 30;
          setConfirmPrompt({
            tool,
            risk: String(payload.risk ?? "write"),
            summary: String(payload.summary ?? "Confirm this action?"),
            preview,
            targets,
            timeoutS,
          });
          setTasks((prev) => {
            const idx = prev.findIndex((t) => t.tool === tool && t.status === "running");
            if (idx === -1) return prev;
            const next = [...prev];
            next[idx] = { ...next[idx], status: "waiting" };
            return next;
          });
          if (
            preview &&
            (preview.includes("@@") || preview.startsWith("---") || preview.startsWith("+++"))
          ) {
            const headerMatch = preview.match(/^\+\+\+\s+(?:b\/)?(.+)$/m);
            const diffPath = headerMatch ? headerMatch[1].trim() : undefined;
            upsertTab({
              id: `diff:${tool}`,
              kind: "diff",
              title: diffPath ? diffPath.split("/").pop() ?? diffPath : `Diff • ${tool}`,
              path: diffPath,
              diff: preview,
              timestamp: now,
            });
          }
          break;
        }
        case "file_created": {
          const filePath = String(payload.path ?? payload.name ?? "");
          const name = String(payload.name ?? filePath.split("/").pop() ?? "output");
          if (filePath) {
            setTouchedFiles((prev) => new Set(prev).add(filePath).add(name));
            setGitStatus((prev) => ({ ...prev, [filePath]: "A" }));
            upsertTab({
              id: `file:${filePath}`,
              kind: classifyArtifact(name),
              title: name,
              path: filePath,
              timestamp: now,
            });
          }
          void refreshTree();
          break;
        }
        case "cancel":
        case "barge_in": {
          setConfirmPrompt(null);
          break;
        }
        default:
          break;
      }
    },
    [refreshTree, upsertTab],
  );

  useEffect(() => {
    unmountedRef.current = false;
    let timer: number | undefined;

    const connect = () => {
      if (unmountedRef.current) return;
      const ws = new WebSocket(WS_URL);
      socketRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        retryDelayRef.current = 800;
      };

      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(String(evt.data)) as LoupeEvent;
          handleEvent(parsed);
        } catch {
          // Ignore malformed event frames.
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (!unmountedRef.current) {
          const delay = retryDelayRef.current;
          retryDelayRef.current = Math.min(5000, Math.round(delay * 1.6));
          timer = window.setTimeout(connect, delay);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();
    return () => {
      unmountedRef.current = true;
      if (timer !== undefined) window.clearTimeout(timer);
      socketRef.current?.close();
    };
  }, [handleEvent]);

  const runningTask = tasks.find((t) => t.status === "running");
  const activeTool = runningTask?.tool ?? null;
  const orbState: OrbState = !connected
    ? "disconnected"
    : confirmPrompt
      ? "waiting_confirm"
      : runningTask
        ? "acting"
        : voiceState;

  return {
    connected,
    mode,
    micActive,
    voiceState,
    orbState,
    micDbfs,
    micLevel,
    ttsLevel,
    activeTool,
    modelName,
    availableModels,
    workspace,
    transcripts,
    partialTranscript,
    tasks,
    touchedFiles,
    gitStatus,
    confirmPrompt,
    voiceConfirmedToken,
    drawerTabs,
    activeDrawerId,
    setActiveDrawerId,
    sendMessage,
    sendCancel,
    readAloud,
    setModel,
    clearTranscripts,
    setMode,
    toggleMic,
    sendConfirm,
    openFile,
    rootEntries,
    filesLoading,
    filesError,
    loadDirectory,
    refreshTree,
  };
}
