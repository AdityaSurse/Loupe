import { useState } from "react";
import { ChevronDown, ChevronRight, FileCode2, FileSpreadsheet, FileText, Film, Folder, FolderOpen, Presentation } from "lucide-react";
import type { FileEntry } from "../types";

interface FileTreeProps {
  workspace: string | null;
  rootEntries: FileEntry[];
  touchedFiles: Set<string>;
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  onSelectFile: (entry: FileEntry) => void;
}

function fileIcon(name: string) {
  const lower = name.toLowerCase();
  if (lower.endsWith(".pptx")) return <Presentation className="h-3.5 w-3.5 text-orange-400" />;
  if (lower.endsWith(".xlsx")) return <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-400" />;
  if (lower.endsWith(".docx")) return <FileText className="h-3.5 w-3.5 text-sky-400" />;
  if (lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".mkv")) {
    return <Film className="h-3.5 w-3.5 text-amber-400" />;
  }
  return <FileCode2 className="h-3.5 w-3.5 text-zinc-400" />;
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

interface TreeNodeProps {
  entry: FileEntry;
  depth: number;
  touchedFiles: Set<string>;
  loadDirectory: (path: string) => Promise<FileEntry[]>;
  onSelectFile: (entry: FileEntry) => void;
}

function TreeNode({ entry, depth, touchedFiles, loadDirectory, onSelectFile }: TreeNodeProps) {
  const [expanded, setExpanded] = useState(false);
  const [children, setChildren] = useState<FileEntry[] | null>(null);
  const touched = isTouched(entry, touchedFiles);

  const handleClick = async () => {
    if (entry.is_dir) {
      const next = !expanded;
      setExpanded(next);
      if (next && children === null) {
        setChildren(await loadDirectory(entry.path));
      }
      return;
    }
    onSelectFile(entry);
  };

  return (
    <div>
      <button
        type="button"
        onClick={() => void handleClick()}
        className={[
          "group flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-left text-xs transition-colors",
          touched
            ? "bg-violet-500/15 text-violet-200 hover:bg-violet-500/25"
            : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-100",
        ].join(" ")}
        style={{ paddingLeft: `${8 + depth * 12}px` }}
      >
        {entry.is_dir ? (
          expanded ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-zinc-500" />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-zinc-500" />
          )
        ) : (
          <span className="w-3 shrink-0" />
        )}
        {entry.is_dir ? (
          expanded ? (
            <FolderOpen className="h-3.5 w-3.5 shrink-0 text-violet-400/80" />
          ) : (
            <Folder className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
          )
        ) : (
          fileIcon(entry.name)
        )}
        <span className="truncate">{entry.name}</span>
        {touched && (
          <span className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-violet-400" title="Touched by Loupe" />
        )}
      </button>

      {entry.is_dir && expanded && children && (
        <div>
          {children.map((child) => (
            <TreeNode
              key={child.path}
              entry={child}
              depth={depth + 1}
              touchedFiles={touchedFiles}
              loadDirectory={loadDirectory}
              onSelectFile={onSelectFile}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function FileTree({
  workspace,
  rootEntries,
  touchedFiles,
  loadDirectory,
  onSelectFile,
}: FileTreeProps) {
  const folderName = workspace ? workspace.split("/").filter(Boolean).pop() ?? workspace : "Workspace";

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-white/[0.07] bg-[#0c0d11]">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-3 py-2.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          {folderName}
        </span>
        {touchedFiles.size > 0 && (
          <span className="rounded-full bg-violet-500/20 px-1.5 py-0.5 text-[10px] font-medium text-violet-300">
            {touchedFiles.size} touched
          </span>
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-1.5">
        {rootEntries.length === 0 ? (
          <p className="px-2 py-4 text-xs text-zinc-500">
            Say &ldquo;open project&rdquo; or connect to Loupe server.
          </p>
        ) : (
          rootEntries.map((entry) => (
            <TreeNode
              key={entry.path}
              entry={entry}
              depth={0}
              touchedFiles={touchedFiles}
              loadDirectory={loadDirectory}
              onSelectFile={onSelectFile}
            />
          ))
        )}
      </div>
    </aside>
  );
}
