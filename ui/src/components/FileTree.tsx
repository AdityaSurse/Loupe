import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  Braces,
  ChevronDown,
  ChevronRight,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Film,
  Folder,
  FolderOpen,
  Presentation,
  Settings2,
} from "lucide-react";
import type { FileEntry, GitChangeCode } from "../types";

export interface FileTreeProps {
  workspace: string | null;
  rootEntries: FileEntry[];
  touchedFiles: Set<string>;
  gitStatus?: Record<string, GitChangeCode>;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  onSelectFile: (entry: FileEntry, preferDiff?: boolean) => void;
}

interface FlatNode {
  entry: FileEntry;
  depth: number;
  parentPath: string | null;
}

function fileIcon(name: string) {
  const lower = name.toLowerCase();
  if (lower.endsWith(".pptx")) return <Presentation className="h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />;
  if (lower.endsWith(".xlsx") || lower.endsWith(".csv")) {
    return <FileSpreadsheet className="h-3.5 w-3.5 shrink-0 text-[#22C55E]" />;
  }
  if (lower.endsWith(".docx") || lower.endsWith(".md") || lower.endsWith(".txt")) {
    return <FileText className="h-3.5 w-3.5 shrink-0 text-[#6366F1]" />;
  }
  if (lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".mkv")) {
    return <Film className="h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />;
  }
  if (lower.endsWith(".json")) return <Braces className="h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />;
  if (lower.endsWith(".toml") || lower.endsWith(".yaml") || lower.endsWith(".yml") || lower.startsWith(".env")) {
    return <Settings2 className="h-3.5 w-3.5 shrink-0 text-[#8B8B9A]" />;
  }
  if (lower.endsWith(".py") || lower.endsWith(".ts") || lower.endsWith(".tsx") || lower.endsWith(".js") || lower.endsWith(".jsx")) {
    return <FileCode2 className="h-3.5 w-3.5 shrink-0 text-[#6366F1]" />;
  }
  return <FileCode2 className="h-3.5 w-3.5 shrink-0 text-[#8B8B9A]" />;
}

function isTouched(entry: FileEntry, touchedFiles: Set<string>): boolean {
  if (touchedFiles.has(entry.path) || touchedFiles.has(entry.name)) return true;
  for (const item of touchedFiles) {
    if (item.endsWith(`/${entry.path}`) || item.endsWith(`/${entry.name}`)) {
      return true;
    }
  }
  return false;
}

function getFileGitCode(entry: FileEntry, gitStatus: Record<string, GitChangeCode>): GitChangeCode | undefined {
  if (gitStatus[entry.path]) return gitStatus[entry.path];
  for (const [key, code] of Object.entries(gitStatus)) {
    if (key.endsWith(`/${entry.path}`) || key === entry.name) return code;
  }
  return undefined;
}

function countFolderChanges(folderPath: string, gitStatus: Record<string, GitChangeCode>): number {
  const prefix = `${folderPath}/`;
  let count = 0;
  for (const key of Object.keys(gitStatus)) {
    if (key.startsWith(prefix)) count++;
  }
  return count;
}

function badgeClass(code: GitChangeCode): string {
  switch (code) {
    case "M":
      return "text-[#F59E0B]";
    case "A":
      return "text-[#22C55E]";
    case "D":
      return "text-[#EF4444]";
  }
}

export function FileTree({
  workspace,
  rootEntries,
  touchedFiles,
  gitStatus = {},
  loading = false,
  error = null,
  onRetry,
  loadDirectory,
  onSelectFile,
}: FileTreeProps) {
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [childrenMap, setChildrenMap] = useState<Record<string, FileEntry[]>>({});
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const rowRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const folderName = workspace
    ? (workspace.split("/").filter(Boolean).pop() ?? workspace)
    : "loupe";
  const totalChanges = Object.keys(gitStatus).length;

  const flatNodes = useMemo<FlatNode[]>(() => {
    const out: FlatNode[] = [];
    const visit = (entries: FileEntry[], depth: number, parentPath: string | null) => {
      for (const entry of entries) {
        out.push({ entry, depth, parentPath });
        if (entry.is_dir && expanded.has(entry.path)) {
          const kids = childrenMap[entry.path];
          if (kids) visit(kids, depth + 1, entry.path);
        }
      }
    };
    visit(rootEntries, 0, null);
    return out;
  }, [childrenMap, expanded, rootEntries]);

  const toggleFolder = useCallback(
    async (path: string, force?: boolean) => {
      const willExpand = force !== undefined ? force : !expanded.has(path);
      if (willExpand && !(path in childrenMap)) {
        const kids = await loadDirectory(path);
        setChildrenMap((prev) => ({ ...prev, [path]: kids }));
      }
      setExpanded((prev) => {
        const next = new Set(prev);
        if (willExpand) next.add(path);
        else next.delete(path);
        return next;
      });
    },
    [childrenMap, expanded, loadDirectory],
  );

  useEffect(() => {
    if (!selectedPath && flatNodes.length > 0) {
      setSelectedPath(flatNodes[0].entry.path);
    }
  }, [flatNodes, selectedPath]);

  const handleActivate = (node: FlatNode) => {
    setSelectedPath(node.entry.path);
    if (node.entry.is_dir) {
      void toggleFolder(node.entry.path);
      return;
    }
    const code = getFileGitCode(node.entry, gitStatus);
    onSelectFile(node.entry, Boolean(code));
  };

  const focusPath = (path: string) => {
    setSelectedPath(path);
    rowRefs.current[path]?.focus();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (flatNodes.length === 0) return;
    const idx = Math.max(
      0,
      flatNodes.findIndex((n) => n.entry.path === selectedPath),
    );
    const current = flatNodes[idx];

    if (event.key === "ArrowDown") {
      event.preventDefault();
      const next = flatNodes[Math.min(flatNodes.length - 1, idx + 1)];
      if (next) focusPath(next.entry.path);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      const prev = flatNodes[Math.max(0, idx - 1)];
      if (prev) focusPath(prev.entry.path);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      if (current.entry.is_dir) {
        if (!expanded.has(current.entry.path)) {
          void toggleFolder(current.entry.path, true);
        } else {
          const next = flatNodes[idx + 1];
          if (next && next.parentPath === current.entry.path) focusPath(next.entry.path);
        }
      }
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (current.entry.is_dir && expanded.has(current.entry.path)) {
        void toggleFolder(current.entry.path, false);
      } else if (current.parentPath) {
        focusPath(current.parentPath);
      }
    } else if (event.key === "Enter") {
      event.preventDefault();
      handleActivate(current);
    }
  };

  return (
    <div className="flex h-full flex-col bg-[#0E0E13]">
      {/* Header: "Workspace" in Space Grotesk 600, mono folder below, changes count right */}
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-[#23232E] px-3 py-2.5">
        <div className="min-w-0">
          <h2
            className="text-[13px] font-semibold leading-tight text-[#F5F5F7]"
            style={{ fontFamily: "var(--font-display)" }}
          >
            Workspace
          </h2>
          <div className="mt-0.5 truncate font-mono text-[11px] text-[#8B8B9A]">{folderName}</div>
        </div>
        {totalChanges > 0 && (
          <span className="shrink-0 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2 py-0.5 font-mono text-[10px] tabular-nums text-[#F59E0B]">
            {totalChanges} {totalChanges === 1 ? "change" : "changes"}
          </span>
        )}
      </div>

      {/* Keyboard-navigable tree list */}
      <div
        role="tree"
        tabIndex={0}
        onKeyDown={handleKeyDown}
        className="flex-1 overflow-y-auto py-1.5 outline-none"
      >
        {error ? (
          <div className="mx-3 my-2 rounded-[10px] border border-[#EF4444]/60 bg-[#EF4444]/10 p-3 text-xs text-[#F5F5F7]">
            <p>{error}</p>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="mt-2 rounded-[6px] border border-[#EF4444]/60 bg-[#15151C] px-2.5 py-1 text-[11px] font-semibold text-[#F5F5F7] hover:bg-[#EF4444]/20"
              >
                Retry
              </button>
            )}
          </div>
        ) : loading && flatNodes.length === 0 ? (
          <div className="space-y-1.5 px-3 py-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="h-6 rounded-[6px] bg-[#15151C]" />
            ))}
            <p className="pt-1 text-[11px] text-[#5A5A68]">Loading workspace files…</p>
          </div>
        ) : flatNodes.length === 0 ? (
          <p className="px-3 py-4 text-xs text-[#5A5A68]">
            No files loaded yet. Start the Loupe server or open a project.
          </p>
        ) : (
          flatNodes.map((node) => {
            const { entry, depth } = node;
            const isOpen = entry.is_dir && expanded.has(entry.path);
            const isSelected = selectedPath === entry.path;
            const touched = isTouched(entry, touchedFiles);
            const gitCode = entry.is_dir ? undefined : getFileGitCode(entry, gitStatus);
            const folderChanges = entry.is_dir ? countFolderChanges(entry.path, gitStatus) : 0;

            return (
              <button
                key={entry.path}
                ref={(el) => {
                  rowRefs.current[entry.path] = el;
                }}
                role="treeitem"
                aria-expanded={entry.is_dir ? isOpen : undefined}
                aria-selected={isSelected}
                type="button"
                onClick={() => handleActivate(node)}
                onFocus={() => setSelectedPath(entry.path)}
                className={[
                  "relative flex h-[30px] w-full items-center gap-1.5 pr-2.5 text-left text-[13px] transition-colors outline-none",
                  isSelected
                    ? "border-l-2 border-l-[#E11D74] bg-[#15151C] text-[#F5F5F7]"
                    : "border-l-2 border-l-transparent text-[#8B8B9A] hover:bg-[#15151C]/60 hover:text-[#F5F5F7]",
                ].join(" ")}
                style={{ paddingLeft: `${10 + depth * 14}px` }}
              >
                {/* Thin vertical indent guide lines */}
                {depth > 0 &&
                  Array.from({ length: depth }).map((_, level) => (
                    <span
                      key={level}
                      aria-hidden="true"
                      className="pointer-events-none absolute top-0 bottom-0 w-[1px] bg-[#23232E]"
                      style={{ left: `${14 + level * 14}px` }}
                    />
                  ))}

                {entry.is_dir ? (
                  isOpen ? (
                    <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#5A5A68]" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#5A5A68]" />
                  )
                ) : (
                  <span className="w-3.5 shrink-0" />
                )}

                {entry.is_dir ? (
                  isOpen ? (
                    <FolderOpen className="h-3.5 w-3.5 shrink-0 text-[#E11D74]" />
                  ) : (
                    <Folder className="h-3.5 w-3.5 shrink-0 text-[#8B8B9A]" />
                  )
                ) : (
                  fileIcon(entry.name)
                )}

                <span className="min-w-0 flex-1 truncate">{entry.name}</span>

                {touched && !entry.is_dir && (
                  <span
                    className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#E11D74]"
                    title="Touched by Loupe in this session"
                  />
                )}

                {gitCode && (
                  <span
                    className={`shrink-0 font-mono text-[10px] font-bold ${badgeClass(gitCode)}`}
                    title={gitCode === "M" ? "Modified" : gitCode === "A" ? "Added" : "Deleted"}
                  >
                    {gitCode}
                  </span>
                )}

                {entry.is_dir && folderChanges > 0 && (
                  <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#F59E0B]">
                    {folderChanges}
                  </span>
                )}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}