import { useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  Eye,
  FileCode2,
  GitBranch,
  Loader2,
  PanelRightClose,
  Presentation,
  RotateCcw,
  Terminal,
  XCircle,
} from "lucide-react";
import type { TaskStep } from "../types";

export interface ToolTimelineProps {
  tasks: TaskStep[];
  isLoading?: boolean;
  onCollapse?: () => void;
}

function getToolCategory(tool: string) {
  const lower = tool.toLowerCase();
  if (lower.includes("shell") || lower.includes("command") || lower.includes("exec")) {
    return { Icon: Terminal, color: "#8B8B9A" };
  }
  if (
    lower.includes("slide") ||
    lower.includes("pptx") ||
    lower.includes("sheet") ||
    lower.includes("xlsx") ||
    lower.includes("doc") ||
    lower.includes("office")
  ) {
    return { Icon: Presentation, color: "#F59E0B" };
  }
  if (
    lower.includes("screen") ||
    lower.includes("video") ||
    lower.includes("look") ||
    lower.includes("clip") ||
    lower.includes("caption") ||
    lower.includes("vision")
  ) {
    return { Icon: Eye, color: "#6366F1" };
  }
  if (
    lower.includes("git") ||
    lower.includes("commit") ||
    lower.includes("branch") ||
    lower.includes("push")
  ) {
    return { Icon: GitBranch, color: "#22C55E" };
  }
  return { Icon: FileCode2, color: "#E11D74" };
}

function humanTitle(task: TaskStep): string {
  const target = task.summary || "";
  const lower = task.tool.toLowerCase();

  if (lower === "read_file") return target ? `Read ${target}` : "Read file";
  if (lower === "write_file") return target ? `Write ${target}` : "Write file";
  if (lower === "apply_patch") return target ? `Patch ${target}` : "Apply patch";
  if (lower === "list_dir") return target ? `List ${target}` : "List directory";
  if (lower === "search") return target ? `Search "${target}"` : "Search files";
  if (lower === "delete") return target ? `Delete ${target}` : "Delete file";
  if (lower === "move") return target ? `Move ${target}` : "Move file";
  if (lower === "create_folder") return target ? `Create ${target}` : "Create folder";
  if (lower === "run_command") return target ? `Run ${target}` : "Run shell command";
  if (lower.startsWith("git_")) {
    const sub = lower.replace("git_", "");
    return `Git ${sub}${target ? ` ${target}` : ""}`;
  }

  const label = task.tool.replace(/_/g, " ");
  const cap = label.charAt(0).toUpperCase() + label.slice(1);
  return target ? `${cap} ${target}` : cap;
}

function formatDuration(ms?: number): string {
  if (ms === undefined) return "";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function statusBadge(status: TaskStep["status"]) {
  switch (status) {
    case "running":
      return (
        <span className="inline-flex items-center gap-1 rounded-[6px] border border-[#E11D74]/40 bg-[rgba(225,29,116,0.14)] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#E11D74]">
          <Loader2 className="h-3 w-3 animate-spin" />
          Running
        </span>
      );
    case "done":
      return (
        <span className="inline-flex items-center gap-1 rounded-[6px] border border-[#22C55E]/40 bg-[#22C55E]/10 px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#22C55E]">
          <CheckCircle2 className="h-3 w-3" />
          Done
        </span>
      );
    case "error":
      return (
        <span className="inline-flex items-center gap-1 rounded-[6px] border border-[#EF4444]/50 bg-[#EF4444]/15 px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#EF4444]">
          <XCircle className="h-3 w-3" />
          Error
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1 rounded-[6px] border border-[#F59E0B]/40 bg-[#F59E0B]/15 px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#F59E0B]">
          <Clock className="h-3 w-3" />
          Waiting
        </span>
      );
  }
}

function TimelineStepCard({
  task,
  isLast,
}: {
  task: TaskStep;
  isLast: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);
  const { Icon, color } = getToolCategory(task.tool);

  const argsText =
    task.args && Object.keys(task.args).length > 0
      ? JSON.stringify(task.args, null, 2)
      : task.summary || "{}";
  const outputText = task.result ?? "";

  const handleCopy = async () => {
    const bundle = outputText ? `${argsText}\n\n${outputText}` : argsText;
    try {
      await navigator.clipboard.writeText(bundle);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard failures.
    }
  };

  const cardBorder =
    task.status === "error"
      ? "border-dashed border-[#EF4444]"
      : task.status === "running"
        ? "border-[#23232E] border-l-2 border-l-[#E11D74]"
        : "border-[#23232E] hover:border-[#34344A]";

  return (
    <div className="step-slide-in relative flex items-stretch gap-3">
      {/* Left 32px icon node + thin 1px vertical connector line */}
      <div className="flex w-8 shrink-0 flex-col items-center">
        <div
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] border border-[#23232E] bg-[#15151C]"
          style={{ color }}
        >
          <Icon className="h-4 w-4" />
        </div>
        {!isLast && <div className="my-1 w-[1px] flex-1 bg-[#23232E]" />}
      </div>

      {/* Step card */}
      <div className="min-w-0 flex-1 pb-3">
        <div className={`rounded-[10px] border bg-[#15151C] p-3 transition-colors ${cardBorder}`}>
          {/* Top row: tool name (+ retry icon) & status badge */}
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-center gap-1.5">
              <span className="truncate font-mono text-[12px] text-[#8B8B9A]">{task.tool}</span>
              {task.retried && (
                <span title="Retried" className="inline-flex shrink-0 text-[#F59E0B]">
                  <RotateCcw className="h-3 w-3" />
                </span>
              )}
            </div>
            <div className="shrink-0">{statusBadge(task.status)}</div>
          </div>

          {/* Human title + expand chevron + right duration */}
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="mt-1.5 flex w-full items-center gap-1.5 text-left"
          >
            {expanded ? (
              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#8B8B9A]" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#8B8B9A]" />
            )}
            <span className="min-w-0 flex-1 truncate text-[14px] font-medium text-[#F5F5F7]">
              {humanTitle(task)}
            </span>
            {task.durationMs !== undefined && (
              <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#5A5A68]">
                {formatDuration(task.durationMs)}
              </span>
            )}
          </button>

          {/* Expanded arguments + output (monospace, max 12 lines, Copy button) */}
          {expanded && (
            <div className="mt-2.5 overflow-hidden rounded-[6px] border border-[#23232E] bg-[#07070A]">
              <div className="flex items-center justify-between border-b border-[#23232E] bg-[#0E0E13] px-2.5 py-1">
                <span className="font-mono text-[10px] uppercase tracking-wider text-[#5A5A68]">
                  Details
                </span>
                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  className="inline-flex items-center gap-1 rounded-[4px] border border-[#23232E] bg-[#15151C] px-1.5 py-0.5 font-mono text-[10px] text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
                >
                  {copied ? (
                    <>
                      <Check className="h-3 w-3 text-[#22C55E]" />
                      <span className="text-[#22C55E]">Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </div>
              <div className="max-h-[216px] overflow-auto p-2.5 font-mono text-[11px] leading-[18px]">
                <div className="text-[#5A5A68]">arguments</div>
                <pre className="whitespace-pre-wrap break-all text-[#F5F5F7]">{argsText}</pre>
                {outputText && (
                  <>
                    <div className="mt-2 text-[#5A5A68]">output</div>
                    <pre className="whitespace-pre-wrap break-all text-[#8B8B9A]">{outputText}</pre>
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function ToolTimeline({ tasks, isLoading = false, onCollapse }: ToolTimelineProps) {
  const totalMs = tasks.reduce((sum, t) => sum + (t.durationMs ?? 0), 0);
  const summaryLabel = `${tasks.length} ${tasks.length === 1 ? "tool" : "tools"}${
    totalMs > 0 ? ` · ${(totalMs / 1000).toFixed(1)}s` : ""
  }`;

  return (
    <div className="flex h-full flex-col bg-[#0E0E13]">
      {/* Header in Space Grotesk 600: "Steps" + summary chip + collapse button */}
      <div className="flex h-11 shrink-0 items-center justify-between gap-2 border-b border-[#23232E] px-3">
        <div className="flex items-center gap-2">
          <h2
            className="text-[13px] font-semibold tracking-wide text-[#F5F5F7]"
            style={{ fontFamily: "var(--font-display)" }}
          >
            Steps
          </h2>
          <span className="rounded-[6px] border border-[#23232E] bg-[#15151C] px-2 py-0.5 font-mono text-[10px] tabular-nums text-[#8B8B9A]">
            {summaryLabel}
          </span>
        </div>

        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label="Collapse steps panel"
            title="Collapse (⌘J)"
            className="rounded-[6px] p-1 text-[#8B8B9A] transition-colors hover:bg-[#15151C] hover:text-[#F5F5F7]"
          >
            <PanelRightClose className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Vertical node-and-card timeline */}
      <div className="flex-1 overflow-y-auto px-3 pt-3 pb-2">
        {tasks.length === 0 && isLoading ? (
          <div className="flex items-center gap-2 rounded-[10px] border border-[#23232E] bg-[#15151C] p-3 text-xs text-[#8B8B9A]">
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#E11D74]" />
            <span>Waiting for next step…</span>
          </div>
        ) : tasks.length === 0 ? (
          <div className="rounded-[10px] border border-[#23232E] bg-[#15151C] p-3 text-xs text-[#5A5A68]">
            Tool calls stream here live with arguments, output, and timing.
          </div>
        ) : (
          tasks.map((task, idx) => (
            <TimelineStepCard key={task.id} task={task} isLast={idx === tasks.length - 1} />
          ))
        )}
      </div>
    </div>
  );
}