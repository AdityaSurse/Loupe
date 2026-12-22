import { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Film,
  Folder,
  FolderOpen,
  Presentation,
} from "lucide-react";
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
  if (lower.endsWith(".pptx")) return <Presentation className="h-3.5 w-3.5 text-[#F59E0B]" />;
  if (lower.endsWith(".xlsx")) return <FileSpreadsheet className="h-3.5 w-3.5 text-[#22C55E]" />;
  if (lower.endsWith(".docx")) return <FileText className="h-3.5 w-3.5 text-[#6366F1]" />;
  if (lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".mkv")) {
    return <Film className="h-3.5 w-3.5 text-[#F59E0B]" />;
  }
  return <FileCode2 className="h-3.5 w-3.5 text-[#8B8B9A]" />;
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
          "flex w-full items-center gap-1.5 rounded-[6px] px-2 py-1.5 text-left font-mono text-xs transition-colors",
          touched
            ? "bg-[rgba(225,29,116,0.14)] text-[#F5F5F7] hover:bg-[rgba(225,29,116,0.22)]"
            : "text-[#8B8B9A] hover:bg-[#15151C] hover:text-[#F5F5F7]",
        ].join(" ")}
        style={{ paddingLeft: `${8 + depth * 12}px` }}
      >
        {entry.is_dir ? (
          expanded ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-[#5A5A68]" />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-[#5A5A68]" />
          )
        ) : (
          <span className="w-3 shrink-0" />
        )}
        {entry.is_dir ? (
          expanded ? (
            <FolderOpen className="h-3.5 w-3.5 shrink-0 text-[#E11D74]" />
          ) : (
            <Folder className="h-3.5 w-3.5 shrink-0 text-[#5A5A68]" />
          )
        ) : (
          fileIcon(entry.name)
        )}
        <span className="truncate">{entry.name}</span>
        {touched && (
          <span
            className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-[#E11D74]"
            title="Touched by Loupe"
          />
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
  const folderName = workspace
    ? (workspace.split("/").filter(Boolean).pop() ?? workspace)
    : "Workspace";

  return (
    <div className="flex h-full flex-col bg-[#0E0E13]">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-[#23232E] px-3">
        <span
          className="text-[11px] font-bold uppercase tracking-wider text-[#F5F5F7]"
          style={{ fontFamily: "var(--font-display)" }}
        >
          {folderName}
        </span>
        {touchedFiles.size > 0 && (
          <span className="rounded-[6px] border border-[#E11D74]/40 bg-[rgba(225,29,116,0.14)] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#F5F5F7]">
            {touchedFiles.size} touched
          </span>
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-2">
        {rootEntries.length === 0 ? (
          <p className="px-2 py-4 text-xs text-[#5A5A68]">
            No files loaded yet. Start the Loupe server or open a project.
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
    </div>
  );
}
