import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import {
  Cpu,
  FileCode2,
  Globe,
  History,
  Keyboard,
  MessageSquare,
  Mic,
  Search,
  Trash2,
  Undo2,
} from "lucide-react";
import type { FileEntry, InputMode } from "../types";

export interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  rootEntries: FileEntry[];
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  recentPrompts: string[];
  onSetMode: (mode: InputMode) => void;
  onOpenBrowser: () => void;
  onClear: () => void;
  onSendCommand: (command: string) => void;
  onOpenFile: (entry: FileEntry) => void;
}

type GroupName = "Modes" | "Session" | "Files" | "Recent prompts";

interface PaletteItem {
  id: string;
  group: GroupName;
  title: string;
  description: string;
  shortcut?: string;
  icon: ReactNode;
  run: () => void;
}

interface ScoredItem {
  item: PaletteItem;
  score: number;
  indices: number[];
}

const GROUP_ORDER: GroupName[] = ["Modes", "Session", "Files", "Recent prompts"];
const SKIP_DIRS = new Set([".git", ".venv", "node_modules", "__pycache__", "dist", "target", ".chroma"]);

function fuzzyMatch(query: string, text: string): { score: number; indices: number[] } | null {
  const q = query.trim().toLowerCase();
  if (!q) return { score: 0, indices: [] };

  const lower = text.toLowerCase();
  const indices: number[] = [];
  let qi = 0;
  let score = 0;
  let lastIdx = -2;

  for (let ti = 0; ti < lower.length && qi < q.length; ti++) {
    if (lower[ti] === q[qi]) {
      indices.push(ti);
      score += ti === lastIdx + 1 ? 5 : 1; // Reward consecutive characters.
      if (ti === 0 || lower[ti - 1] === "/" || lower[ti - 1] === " " || lower[ti - 1] === "_") {
        score += 3;
      }
      lastIdx = ti;
      qi++;
    }
  }

  return qi === q.length ? { score, indices } : null;
}

function renderHighlighted(text: string, indices: number[]): ReactNode {
  if (indices.length === 0) return text;
  const set = new Set(indices);
  return text.split("").map((ch, idx) =>
    set.has(idx) ? (
      <span key={idx} className="underline decoration-[#E11D74] decoration-2 underline-offset-2">
        {ch}
      </span>
    ) : (
      ch
    ),
  );
}

export function CommandPalette({
  open,
  onClose,
  rootEntries,
  loadDirectory,
  recentPrompts,
  onSetMode,
  onOpenBrowser,
  onClear,
  onSendCommand,
  onOpenFile,
}: CommandPaletteProps) {
  const [rendered, setRendered] = useState(open);
  const [closing, setClosing] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [workspaceFiles, setWorkspaceFiles] = useState<FileEntry[]>([]);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const loadedFilesRef = useRef(false);

  // Smooth 150ms open/close mount lifecycle.
  useEffect(() => {
    if (open) {
      setRendered(true);
      setClosing(false);
      setQuery("");
      setActiveIndex(0);
      window.requestAnimationFrame(() => inputRef.current?.focus());
    } else if (rendered) {
      setClosing(true);
      const timer = window.setTimeout(() => {
        setRendered(false);
        setClosing(false);
      }, 150);
      return () => window.clearTimeout(timer);
    }
  }, [open, rendered]);

  // Lazy-scan workspace files once when palette opens.
  useEffect(() => {
    if (!open || loadedFilesRef.current) return;
    loadedFilesRef.current = true;
    const scan = async () => {
      const files: FileEntry[] = [];
      const queue: Array<{ path: string; depth: number }> = [];
      const seed = rootEntries.length > 0 ? rootEntries : await loadDirectory(".");
      for (const e of seed) {
        if (e.is_dir) {
          if (!SKIP_DIRS.has(e.name)) queue.push({ path: e.path, depth: 1 });
        } else {
          files.push(e);
        }
      }
      while (queue.length > 0 && files.length < 150) {
        const next = queue.shift()!;
        if (next.depth > 3) continue;
        try {
          const kids = await loadDirectory(next.path);
          for (const kid of kids) {
            if (kid.is_dir) {
              if (!SKIP_DIRS.has(kid.name) && queue.length < 30) {
                queue.push({ path: kid.path, depth: next.depth + 1 });
              }
            } else if (files.length < 150) {
              files.push(kid);
            }
          }
        } catch {
          // Skip unreadable dirs.
        }
      }
      setWorkspaceFiles(files);
    };
    void scan();
  }, [open, loadDirectory, rootEntries]);

  useEffect(() => {
    loadedFilesRef.current = false;
  }, [rootEntries]);

  const items = useMemo<PaletteItem[]>(() => {
    const base: PaletteItem[] = [
      {
        id: "mode-typing",
        group: "Modes",
        title: "Typing",
        description: "Switch to keyboard chat and stop the microphone",
        shortcut: "/type",
        icon: <Keyboard className="h-3.5 w-3.5 text-[#8B8B9A]" />,
        run: () => onSetMode("typing"),
      },
      {
        id: "mode-voice",
        group: "Modes",
        title: "Voice",
        description: "Enable hands-free wake word and live speech",
        shortcut: "/voice",
        icon: <Mic className="h-3.5 w-3.5 text-[#E11D74]" />,
        run: () => onSetMode("voice"),
      },
      {
        id: "mode-browser",
        group: "Modes",
        title: "Open in browser",
        description: "Open http://127.0.0.1:7420 in a new tab",
        shortcut: "/web",
        icon: <Globe className="h-3.5 w-3.5 text-[#6366F1]" />,
        run: onOpenBrowser,
      },
      {
        id: "session-clear",
        group: "Session",
        title: "Clear",
        description: "Clear the visible transcript in this view",
        shortcut: "/clear",
        icon: <Trash2 className="h-3.5 w-3.5 text-[#8B8B9A]" />,
        run: onClear,
      },
      {
        id: "session-undo",
        group: "Session",
        title: "Undo",
        description: "Restore files from the most recent write snapshot",
        shortcut: "/undo",
        icon: <Undo2 className="h-3.5 w-3.5 text-[#F59E0B]" />,
        run: () => onSendCommand("/undo"),
      },
      {
        id: "session-history",
        group: "Session",
        title: "History",
        description: "Show recent conversation turns from this session",
        shortcut: "/history",
        icon: <History className="h-3.5 w-3.5 text-[#8B8B9A]" />,
        run: () => onSendCommand("/history"),
      },
      {
        id: "session-models",
        group: "Session",
        title: "Models",
        description: "List configured Brain, Vision, STT, and TTS models",
        shortcut: "/models",
        icon: <Cpu className="h-3.5 w-3.5 text-[#22C55E]" />,
        run: () => onSendCommand("/models"),
      },
    ];

    for (const file of workspaceFiles.slice(0, 60)) {
      base.push({
        id: `file:${file.path}`,
        group: "Files",
        title: file.name,
        description: file.path,
        icon: <FileCode2 className="h-3.5 w-3.5 text-[#6366F1]" />,
        run: () => onOpenFile(file),
      });
    }

    for (const [idx, prompt] of recentPrompts.slice(0, 6).entries()) {
      base.push({
        id: `recent:${idx}`,
        group: "Recent prompts",
        title: prompt,
        description: "Re-send this prompt to Loupe",
        icon: <MessageSquare className="h-3.5 w-3.5 text-[#E11D74]" />,
        run: () => onSendCommand(prompt),
      });
    }

    return base;
  }, [onClear, onOpenBrowser, onOpenFile, onSendCommand, onSetMode, recentPrompts, workspaceFiles]);

  const scored = useMemo<ScoredItem[]>(() => {
    const results: ScoredItem[] = [];
    for (const item of items) {
      const m = fuzzyMatch(query, item.title);
      if (m) {
        results.push({ item, score: m.score, indices: m.indices });
      } else if (query.trim()) {
        const descMatch = fuzzyMatch(query, item.description);
        if (descMatch) results.push({ item, score: descMatch.score - 2, indices: [] });
      }
    }
    if (query.trim()) {
      results.sort((a, b) => b.score - a.score);
    }
    return results;
  }, [items, query]);

  const grouped = useMemo(() => {
    const groups: Array<{ name: GroupName; entries: Array<{ entry: ScoredItem; flatIdx: number }> }> = [];
    let flatIdx = 0;
    for (const name of GROUP_ORDER) {
      const matching = scored.filter((s) => s.item.group === name);
      if (matching.length === 0) continue;
      const capped = name === "Files" && !query.trim() ? matching.slice(0, 8) : matching;
      groups.push({
        name,
        entries: capped.map((entry) => ({ entry, flatIdx: flatIdx++ })),
      });
    }
    return groups;
  }, [query, scored]);

  const flatEntries = useMemo(
    () => grouped.flatMap((g) => g.entries.map((e) => e.entry)),
    [grouped],
  );

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const runSelected = useCallback(
    (entry?: ScoredItem) => {
      const chosen = entry ?? flatEntries[activeIndex];
      if (!chosen) return;
      onClose();
      chosen.item.run();
    },
    [activeIndex, flatEntries, onClose],
  );

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (flatEntries.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % flatEntries.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + flatEntries.length) % flatEntries.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      runSelected();
    }
  };

  if (!rendered) return null;

  return (
    <div
      className={[
        "fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-20",
        closing ? "backdrop-out" : "backdrop-in",
      ].join(" ")}
      onClick={onClose}
      onKeyDown={handleKeyDown}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        className={[
          "flex w-full max-w-[640px] flex-col overflow-hidden rounded-[10px] border border-[#34344A] bg-[#0E0E13]",
          closing ? "palette-out" : "palette-in",
        ].join(" ")}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Big search bar with Search icon + Esc keycap */}
        <div className="flex h-14 shrink-0 items-center gap-3 border-b border-[#23232E] px-4">
          <Search className="h-4 w-4 shrink-0 text-[#8B8B9A]" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search commands, modes, files…"
            className="h-full flex-1 bg-transparent text-[15px] text-[#F5F5F7] placeholder-[#5A5A68] outline-none"
          />
          <kbd className="rounded-[6px] border border-[#23232E] bg-[#15151C] px-2 py-0.5 font-mono text-[10px] text-[#8B8B9A]">
            Esc
          </kbd>
        </div>

        {/* Grouped results */}
        <div className="max-h-[380px] overflow-y-auto p-2">
          {grouped.length === 0 ? (
            <div className="px-4 py-8 text-center text-xs text-[#5A5A68]">
              No matching commands or files for &ldquo;{query}&rdquo;.
            </div>
          ) : (
            grouped.map((group) => (
              <div key={group.name} className="mb-2 last:mb-0">
                <div
                  className="px-2.5 pt-2 pb-1 text-[10px] font-bold uppercase tracking-wider text-[#5A5A68]"
                  style={{ fontFamily: "var(--font-display)" }}
                >
                  {group.name}
                </div>
                {group.entries.map(({ entry, flatIdx }) => {
                  const active = flatIdx === activeIndex;
                  return (
                    <button
                      key={entry.item.id}
                      type="button"
                      onMouseEnter={() => setActiveIndex(flatIdx)}
                      onClick={() => runSelected(entry)}
                      className={[
                        "flex w-full items-center gap-3 rounded-[6px] px-2.5 py-2 text-left transition-colors",
                        active ? "bg-[#15151C] text-[#F5F5F7]" : "text-[#8B8B9A] hover:bg-[#15151C]/60",
                      ].join(" ")}
                    >
                      <span
                        className={[
                          "flex h-7 w-7 shrink-0 items-center justify-center rounded-[6px] border bg-[#07070A]",
                          active ? "border-[#E11D74]/60" : "border-[#23232E]",
                        ].join(" ")}
                      >
                        {entry.item.icon}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13px] font-medium text-[#F5F5F7]">
                          {renderHighlighted(entry.item.title, entry.indices)}
                        </span>
                        <span className="block truncate text-[11px] text-[#8B8B9A]">
                          {entry.item.description}
                        </span>
                      </span>
                      {entry.item.shortcut && (
                        <kbd className="shrink-0 rounded-[6px] border border-[#23232E] bg-[#07070A] px-2 py-0.5 font-mono text-[10px] text-[#8B8B9A]">
                          {entry.item.shortcut}
                        </kbd>
                      )}
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        {/* Footer legend */}
        <div className="flex shrink-0 items-center justify-between border-t border-[#23232E] bg-[#07070A] px-4 py-2 font-mono text-[10px] text-[#5A5A68]">
          <span>↑↓ navigate · ↵ run · esc close</span>
          <span>⌘K</span>
        </div>
      </div>
    </div>
  );
}