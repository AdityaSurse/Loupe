import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  ArrowUp,
  Check,
  ChevronDown,
  FileCode2,
  Mic,
  Plus,
  Slash,
  Square,
  X,
} from "lucide-react";
import type { FileEntry, InputMode, OrbState } from "../types";

export interface SlashCommandItem {
  name: string;
  description: string;
}

const SLASH_COMMANDS: SlashCommandItem[] = [
  { name: "/voice", description: "Switch to voice mode (wake word + mic)" },
  { name: "/type", description: "Switch to typing mode (mic off)" },
  { name: "/web", description: "Show or open the browser UI URL" },
  { name: "/undo", description: "Restore files from last write snapshot" },
  { name: "/clear", description: "Clear the visible transcript" },
  { name: "/models", description: "List configured models" },
  { name: "/mode", description: "Show or toggle active input mode" },
  { name: "/history", description: "Show recent session turns" },
  { name: "/speak", description: "Toggle spoken replies in typing mode" },
  { name: "/help", description: "Show commands and shortcuts" },
];

const PLACEHOLDERS = [
  "Ask Loupe anything…",
  "Try: make a 5-slide deck on DBMS",
  "Type / for commands, @ for files",
];

const SKIP_DIRS = new Set([
  ".git",
  ".venv",
  "node_modules",
  "__pycache__",
  ".mypy_cache",
  ".ruff_cache",
  ".pytest_cache",
  "dist",
  "target",
  ".chroma",
]);

type PopupMode = "slash" | "file" | null;

export interface ComposerProps {
  mode: InputMode;
  orbState: OrbState;
  partialTranscript: string;
  modelName: string;
  availableModels: string[];
  rootEntries: FileEntry[];
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  onSend: (text: string) => void;
  onCancel: () => void;
  onToggleMic: () => void;
  onSetMode: (nextMode: InputMode) => void;
  onSelectModel: (model: string) => void;
  onClear: () => void;
}

function shortModelName(fullName: string): string {
  if (!fullName) return "qwen2.5:7b";
  const idx = fullName.indexOf(":");
  if (idx > 0) {
    const prefix = fullName.slice(0, idx).toLowerCase();
    if (prefix === "ollama" || prefix === "hf" || prefix === "huggingface") {
      return fullName.slice(idx + 1);
    }
  }
  return fullName;
}

function detectTrigger(text: string, caret: number): { mode: PopupMode; query: string; start: number } {
  const before = text.slice(0, caret);

  // Leading "/" opens slash command menu while typing the first token.
  if (before.startsWith("/") && !/\s/.test(before)) {
    return { mode: "slash", query: before.slice(1).toLowerCase(), start: 0 };
  }

  // "@" at start or after whitespace opens workspace file menu.
  const match = before.match(/(?:^|\s)@([^\s@]*)$/);
  if (match) {
    const query = match[1] ?? "";
    const start = before.length - query.length - 1;
    return { mode: "file", query: query.toLowerCase(), start };
  }

  return { mode: null, query: "", start: -1 };
}

export function Composer({
  mode,
  orbState,
  partialTranscript,
  modelName,
  availableModels,
  rootEntries,
  loadDirectory,
  onSend,
  onCancel,
  onToggleMic,
  onSetMode,
  onSelectModel,
  onClear,
}: ComposerProps) {
  const [draft, setDraft] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<string[]>([]);
  const [placeholderIndex, setPlaceholderIndex] = useState(0);
  const [popupMode, setPopupMode] = useState<PopupMode>(null);
  const [popupQuery, setPopupQuery] = useState("");
  const [triggerStart, setTriggerStart] = useState(-1);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [modelOpen, setModelOpen] = useState(false);
  const [workspaceFiles, setWorkspaceFiles] = useState<string[]>([]);
  const [filesLoaded, setFilesLoaded] = useState(false);

  const rootRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const partialRef = useRef<HTMLDivElement | null>(null);
  const loadingFilesRef = useRef(false);

  const isVoice = mode === "voice";
  const isWorking =
    orbState === "thinking" ||
    orbState === "acting" ||
    orbState === "speaking" ||
    orbState === "waiting_confirm";

  const activeModelShort = shortModelName(modelName);
  const modelOptions = useMemo(() => {
    const set = new Set<string>(availableModels.map(shortModelName));
    set.add(activeModelShort);
    return Array.from(set);
  }, [availableModels, activeModelShort]);

  // Rotate placeholder copy every 4 seconds.
  useEffect(() => {
    const id = window.setInterval(() => {
      setPlaceholderIndex((prev) => (prev + 1) % PLACEHOLDERS.length);
    }, 4000);
    return () => window.clearInterval(id);
  }, []);

  // Auto-resize textarea cleanly between 1 and 8 lines (16px Inter * 1.45 ≈ 23.2px/line).
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const lineHeight = 23.2;
    const minHeight = Math.ceil(lineHeight);
    const maxHeight = Math.ceil(lineHeight * 8);
    const partialHeight =
      !draft && isVoice && partialRef.current ? partialRef.current.scrollHeight : 0;
    const desired = Math.max(el.scrollHeight, partialHeight);
    const nextHeight = Math.max(minHeight, Math.min(maxHeight, desired));
    el.style.height = `${nextHeight}px`;
    el.style.overflowY = desired > maxHeight ? "auto" : "hidden";
  }, [draft, isVoice, partialTranscript]);

  // Close popups when clicking outside the composer card.
  useEffect(() => {
    const onPointerDown = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) {
        setPopupMode(null);
        setModelOpen(false);
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    return () => window.removeEventListener("mousedown", onPointerDown);
  }, []);

  // Reset file cache when root workspace entries change significantly.
  useEffect(() => {
    setFilesLoaded(false);
  }, [rootEntries]);

  // Lazy-scan up to 200 workspace files when the user opens "@" or "+".
  const ensureWorkspaceFiles = useCallback(async () => {
    if (filesLoaded || loadingFilesRef.current) return;
    loadingFilesRef.current = true;
    try {
      const collected: string[] = [];
      const queue: Array<{ path: string; depth: number }> = [];

      const seed = rootEntries.length > 0 ? rootEntries : await loadDirectory(".");
      for (const entry of seed) {
        if (entry.is_dir) {
          if (!SKIP_DIRS.has(entry.name)) {
            queue.push({ path: entry.path, depth: 1 });
          }
        } else {
          collected.push(entry.path);
        }
      }

      while (queue.length > 0 && collected.length < 200) {
        const next = queue.shift()!;
        if (next.depth > 3) continue;
        try {
          const children = await loadDirectory(next.path);
          for (const child of children) {
            if (child.is_dir) {
              if (!SKIP_DIRS.has(child.name) && queue.length < 40) {
                queue.push({ path: child.path, depth: next.depth + 1 });
              }
            } else if (collected.length < 200) {
              collected.push(child.path);
            }
          }
        } catch {
          // Skip unreadable directories gracefully.
        }
      }

      collected.sort((a, b) => a.localeCompare(b));
      setWorkspaceFiles(collected);
      setFilesLoaded(true);
    } finally {
      loadingFilesRef.current = false;
    }
  }, [filesLoaded, loadDirectory, rootEntries]);

  const filteredCommands = useMemo(() => {
    const q = popupQuery.trim().toLowerCase();
    if (!q) return SLASH_COMMANDS;
    return SLASH_COMMANDS.filter(
      (cmd) => cmd.name.slice(1).includes(q) || cmd.description.toLowerCase().includes(q),
    );
  }, [popupQuery]);

  const filteredFiles = useMemo(() => {
    const q = popupQuery.trim().toLowerCase();
    const list = q
      ? workspaceFiles.filter((p) => p.toLowerCase().includes(q))
      : workspaceFiles;
    return list.slice(0, 10);
  }, [popupQuery, workspaceFiles]);

  const activeItemsCount =
    popupMode === "slash"
      ? filteredCommands.length
      : popupMode === "file"
        ? filteredFiles.length
        : 0;

  useEffect(() => {
    setSelectedIndex(0);
  }, [popupMode, popupQuery]);

  const attachFile = useCallback(
    (path: string, removeTrigger = false) => {
      setAttachedFiles((prev) => (prev.includes(path) ? prev : [...prev, path]));
      if (removeTrigger && triggerStart >= 0) {
        const caret = textareaRef.current?.selectionStart ?? draft.length;
        const before = draft.slice(0, triggerStart);
        const after = draft.slice(caret);
        const next = (before + after).replace(/^\s+/, "");
        setDraft(next);
      }
      setPopupMode(null);
      setPopupQuery("");
      setTriggerStart(-1);
      window.requestAnimationFrame(() => textareaRef.current?.focus());
    },
    [draft, triggerStart],
  );

  const removeAttachedFile = useCallback((path: string) => {
    setAttachedFiles((prev) => prev.filter((item) => item !== path));
  }, []);

  const pickCommand = useCallback(
    (command: SlashCommandItem) => {
      setPopupMode(null);
      setPopupQuery("");
      setTriggerStart(-1);

      if (command.name === "/voice") {
        onSetMode("voice");
        setDraft("");
      } else if (command.name === "/type") {
        onSetMode("typing");
        setDraft("");
      } else if (command.name === "/clear") {
        onClear();
        setDraft("");
      } else {
        setDraft(`${command.name} `);
      }
      window.requestAnimationFrame(() => textareaRef.current?.focus());
    },
    [onClear, onSetMode],
  );

  const submitMessage = useCallback(() => {
    const trimmed = draft.trim();
    if (!trimmed && attachedFiles.length === 0) return;

    // Handle instant local UI slash commands typed directly.
    if (attachedFiles.length === 0) {
      const lower = trimmed.toLowerCase();
      if (lower === "/voice") {
        onSetMode("voice");
        setDraft("");
        setPopupMode(null);
        return;
      }
      if (lower === "/type") {
        onSetMode("typing");
        setDraft("");
        setPopupMode(null);
        return;
      }
      if (lower === "/clear") {
        onClear();
        setDraft("");
        setPopupMode(null);
        return;
      }
    }

    const prefix = attachedFiles.map((f) => `@${f}`).join(" ");
    const payload = [prefix, trimmed].filter(Boolean).join(" ");
    onSend(payload);
    setDraft("");
    setAttachedFiles([]);
    setPopupMode(null);
    setPopupQuery("");
    setTriggerStart(-1);
  }, [attachedFiles, draft, onClear, onSend, onSetMode]);

  const handleChange = (value: string, caretPos: number) => {
    setDraft(value);
    const trigger = detectTrigger(value, caretPos);
    setPopupMode(trigger.mode);
    setPopupQuery(trigger.query);
    setTriggerStart(trigger.start);
    if (trigger.mode === "file") {
      void ensureWorkspaceFiles();
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (popupMode && activeItemsCount > 0) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setSelectedIndex((prev) => (prev + 1) % activeItemsCount);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setSelectedIndex((prev) => (prev - 1 + activeItemsCount) % activeItemsCount);
        return;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        event.preventDefault();
        if (popupMode === "slash") {
          const cmd = filteredCommands[selectedIndex];
          if (cmd) pickCommand(cmd);
        } else {
          const file = filteredFiles[selectedIndex];
          if (file) attachFile(file, true);
        }
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        setPopupMode(null);
        return;
      }
    }

    if (event.key === "Escape" && (popupMode || modelOpen)) {
      event.preventDefault();
      setPopupMode(null);
      setModelOpen(false);
      return;
    }

    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!isWorking) {
        submitMessage();
      }
    }
  };

  const toggleFilePicker = () => {
    setModelOpen(false);
    if (popupMode === "file" && triggerStart < 0) {
      setPopupMode(null);
      return;
    }
    setTriggerStart(-1);
    setPopupQuery("");
    setPopupMode("file");
    void ensureWorkspaceFiles();
  };

  const toggleSlashPicker = () => {
    setModelOpen(false);
    if (popupMode === "slash") {
      setPopupMode(null);
      return;
    }
    setTriggerStart(0);
    setPopupQuery("");
    setPopupMode("slash");
    window.requestAnimationFrame(() => textareaRef.current?.focus());
  };

  const canSend = draft.trim().length > 0 || attachedFiles.length > 0;
  const showPartialOverlay = isVoice && !draft && Boolean(partialTranscript.trim());

  return (
    <div ref={rootRef} className="relative mx-auto w-full max-w-[760px] shrink-0 px-4 pt-2 pb-4 sm:px-6">
      {/* Slash / File popup anchored directly above the composer card */}
      {popupMode && (
        <div
          role="listbox"
          aria-label={popupMode === "slash" ? "Slash commands" : "Workspace files"}
          className="absolute right-4 bottom-full left-4 z-30 mb-2 overflow-hidden rounded-[10px] border border-[#34344A] bg-[#15151C] sm:right-6 sm:left-6"
        >
          <div className="flex items-center justify-between border-b border-[#23232E] px-3 py-1.5">
            <span
              className="text-[11px] font-bold uppercase tracking-wider text-[#8B8B9A]"
              style={{ fontFamily: "var(--font-display)" }}
            >
              {popupMode === "slash" ? "Commands" : "Attach file"}
            </span>
            <span className="font-mono text-[10px] text-[#5A5A68]">
              ↑↓ navigate · Enter pick · Esc close
            </span>
          </div>

          {popupMode === "slash" ? (
            <div className="flex flex-wrap gap-1.5 p-2.5">
              {filteredCommands.length === 0 ? (
                <span className="px-1.5 py-1 text-xs text-[#5A5A68]">
                  No matching commands
                </span>
              ) : (
                filteredCommands.map((cmd, idx) => {
                  const active = idx === selectedIndex;
                  return (
                    <button
                      key={cmd.name}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={() => pickCommand(cmd)}
                      title={cmd.description}
                      className={[
                        "flex items-center gap-2 rounded-full border px-3 py-1 text-xs transition-colors",
                        active
                          ? "border-[#E11D74] bg-[rgba(225,29,116,0.14)] text-[#F5F5F7]"
                          : "border-[#23232E] bg-[#0E0E13] text-[#8B8B9A] hover:border-[#34344A] hover:text-[#F5F5F7]",
                      ].join(" ")}
                    >
                      <span className="font-mono font-medium text-[#E11D74]">{cmd.name}</span>
                      <span className="hidden text-[11px] text-[#8B8B9A] sm:inline">
                        {cmd.description}
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          ) : (
            <div className="max-h-56 overflow-y-auto p-1.5">
              {filteredFiles.length === 0 ? (
                <div className="px-3 py-2 text-xs text-[#5A5A68]">
                  {filesLoaded ? "No matching workspace files" : "Loading workspace files…"}
                </div>
              ) : (
                filteredFiles.map((filePath, idx) => {
                  const active = idx === selectedIndex;
                  return (
                    <button
                      key={filePath}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={() => attachFile(filePath, triggerStart >= 0)}
                      className={[
                        "flex w-full items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-left font-mono text-xs transition-colors",
                        active
                          ? "bg-[rgba(225,29,116,0.14)] text-[#F5F5F7]"
                          : "text-[#8B8B9A] hover:bg-[#0E0E13] hover:text-[#F5F5F7]",
                      ].join(" ")}
                    >
                      <FileCode2
                        className="h-3.5 w-3.5 shrink-0"
                        style={{ color: active ? "#E11D74" : "#5A5A68" }}
                      />
                      <span className="truncate">{filePath}</span>
                    </button>
                  );
                })
              )}
            </div>
          )}
        </div>
      )}

      {/* Main Composer Card — 16px radius, solid #0E0E13, 1px #23232E -> #E11D74 on focus */}
      <div className="rounded-[16px] border border-[#23232E] bg-[#0E0E13] transition-colors focus-within:border-[#E11D74]">
        {/* Attached @file chips above textarea */}
        {attachedFiles.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-3.5 pt-3 pb-0.5">
            {attachedFiles.map((filePath) => {
              const shortName = filePath.split("/").pop() ?? filePath;
              return (
                <span
                  key={filePath}
                  title={filePath}
                  className="inline-flex items-center gap-1 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2 py-0.5 font-mono text-[11px] text-[#F5F5F7]"
                >
                  <span className="text-[#E11D74]">@{shortName}</span>
                  <button
                    type="button"
                    onClick={() => removeAttachedFile(filePath)}
                    aria-label={`Remove ${filePath}`}
                    className="rounded-sm p-0.5 text-[#5A5A68] transition-colors hover:text-[#F5F5F7]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              );
            })}
          </div>
        )}

        {/* Auto-growing 1-8 line 16px Inter textarea + muted italic live voice partial */}
        <div className="relative px-3.5 pt-3 pb-2">
          {showPartialOverlay && (
            <div
              ref={partialRef}
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-3.5 top-3 max-h-[186px] overflow-hidden whitespace-pre-wrap break-words text-[16px] italic leading-[1.45] text-[#8B8B9A]"
              style={{ fontFamily: "var(--font-body)" }}
            >
              {partialTranscript}
              <span className="caret-blink ml-0.5 inline-block h-[15px] w-[2px] translate-y-[2px] bg-[#E11D74]" />
            </div>
          )}

          <textarea
            ref={textareaRef}
            rows={1}
            value={draft}
            onChange={(e) => handleChange(e.target.value, e.target.selectionStart)}
            onKeyDown={handleKeyDown}
            placeholder={showPartialOverlay ? "" : PLACEHOLDERS[placeholderIndex]}
            aria-label="Message Loupe"
            className="block w-full resize-none bg-transparent text-[16px] leading-[1.45] text-[#F5F5F7] placeholder-[#5A5A68] outline-none"
            style={{ fontFamily: "var(--font-body)" }}
          />
        </div>

        {/* Bottom toolbar row */}
        <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5">
          {/* Left: + file picker and / slash commands */}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleFilePicker}
              aria-label="Attach workspace file"
              title="Attach file (@)"
              className={[
                "flex h-8 w-8 items-center justify-center rounded-[6px] border transition-colors",
                popupMode === "file" && triggerStart < 0
                  ? "border-[#E11D74] bg-[rgba(225,29,116,0.14)] text-[#E11D74]"
                  : "border-[#23232E] bg-[#15151C] text-[#8B8B9A] hover:border-[#34344A] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              <Plus className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={toggleSlashPicker}
              aria-label="Slash commands"
              title="Slash commands (/)"
              className={[
                "flex h-8 w-8 items-center justify-center rounded-[6px] border transition-colors",
                popupMode === "slash"
                  ? "border-[#E11D74] bg-[rgba(225,29,116,0.14)] text-[#E11D74]"
                  : "border-[#23232E] bg-[#15151C] text-[#8B8B9A] hover:border-[#34344A] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              <Slash className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Right: model dropdown chip, round mic button, round send/stop button */}
          <div className="flex items-center gap-2">
            {/* Model chip dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setPopupMode(null);
                  setModelOpen((prev) => !prev);
                }}
                aria-haspopup="listbox"
                aria-expanded={modelOpen}
                title="Switch active model"
                className="flex h-8 items-center gap-1 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2.5 font-mono text-[11px] text-[#F5F5F7] transition-colors hover:border-[#34344A]"
              >
                <span className="max-w-[130px] truncate">{activeModelShort}</span>
                <ChevronDown className="h-3 w-3 shrink-0 text-[#8B8B9A]" />
              </button>

              {modelOpen && (
                <div
                  role="listbox"
                  aria-label="Select model"
                  className="absolute right-0 bottom-full z-30 mb-2 w-52 overflow-hidden rounded-[10px] border border-[#34344A] bg-[#15151C] p-1"
                >
                  {modelOptions.map((option) => {
                    const selected = option === activeModelShort;
                    return (
                      <button
                        key={option}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        onClick={() => {
                          onSelectModel(option);
                          setModelOpen(false);
                        }}
                        className={[
                          "flex w-full items-center justify-between rounded-[6px] px-2.5 py-1.5 text-left font-mono text-[11px] transition-colors",
                          selected
                            ? "bg-[rgba(225,29,116,0.14)] text-[#F5F5F7]"
                            : "text-[#8B8B9A] hover:bg-[#0E0E13] hover:text-[#F5F5F7]",
                        ].join(" ")}
                      >
                        <span className="truncate">{option}</span>
                        {selected && <Check className="h-3.5 w-3.5 shrink-0 text-[#E11D74]" />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Round mic button (outline when off; solid magenta + pulsing ring in voice mode) */}
            <button
              type="button"
              onClick={onToggleMic}
              aria-label={isVoice ? "Turn server mic off" : "Turn server mic on"}
              title={
                isVoice
                  ? "Voice mode active — click to stop server mic"
                  : "Start voice mode (Python server mic)"
              }
              className={[
                "relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full border transition-colors",
                isVoice
                  ? "border-[#E11D74] bg-[#E11D74] text-[#F5F5F7] hover:bg-[#FF2E8A]"
                  : "border-[#34344A] bg-transparent text-[#8B8B9A] hover:border-[#F5F5F7] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              {isVoice && (
                <span
                  aria-hidden="true"
                  className="mic-pulse-ring pointer-events-none absolute inset-0 rounded-full border-2 border-[#E11D74]"
                />
              )}
              <Mic className="relative h-4 w-4" />
            </button>

            {/* Round send button (up arrow) — becomes square Stop button while working */}
            {isWorking ? (
              <button
                type="button"
                onClick={onCancel}
                aria-label="Stop current task"
                title="Stop (cancel)"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#E11D74] text-[#F5F5F7] transition-colors hover:bg-[#FF2E8A]"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="button"
                onClick={submitMessage}
                disabled={!canSend}
                aria-label="Send message"
                title="Send (Enter)"
                className={[
                  "flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors",
                  canSend
                    ? "bg-[#E11D74] text-[#F5F5F7] hover:bg-[#FF2E8A]"
                    : "cursor-not-allowed bg-[#23232E] text-[#5A5A68]",
                ].join(" ")}
              >
                <ArrowUp className="h-4 w-4" strokeWidth={2.25} />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Faint keyboard hint line under the card */}
      <p className="mt-2 text-center text-[11px] text-[#5A5A68]">
        Enter to send · Shift+Enter new line · / commands · @ files
      </p>
    </div>
  );
}