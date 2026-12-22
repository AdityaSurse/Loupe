import { CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";
import type { TaskStep } from "../types";

interface TaskPanelProps {
  tasks: TaskStep[];
}

function formatTime(ms: number): string {
  return new Date(ms).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function statusIcon(status: TaskStep["status"]) {
  switch (status) {
    case "running":
      return <Loader2 className="h-3.5 w-3.5 animate-spin text-[#6366F1]" />;
    case "done":
      return <CheckCircle2 className="h-3.5 w-3.5 text-[#22C55E]" />;
    case "error":
      return <XCircle className="h-3.5 w-3.5 text-[#EF4444]" />;
    default:
      return <Clock className="h-3.5 w-3.5 text-[#F59E0B]" />;
  }
}

export function TaskPanel({ tasks }: TaskPanelProps) {
  return (
    <div className="flex h-full flex-col bg-[#0E0E13]">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-[#23232E] px-3">
        <span
          className="text-[11px] font-bold uppercase tracking-wider text-[#F5F5F7]"
          style={{ fontFamily: "var(--font-display)" }}
        >
          Tool Timeline
        </span>
        <span className="rounded-[6px] border border-[#23232E] bg-[#15151C] px-1.5 py-0.5 font-mono text-[10px] text-[#8B8B9A]">
          {tasks.length}
        </span>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {tasks.length === 0 ? (
          <div className="rounded-[10px] border border-[#23232E] bg-[#15151C] p-3 text-xs text-[#5A5A68]">
            Tool calls stream here live with timing and status.
          </div>
        ) : (
          tasks.map((task) => (
            <div
              key={task.id}
              className="rounded-[10px] border border-[#23232E] bg-[#15151C] p-3 transition-colors hover:border-[#34344A]"
            >
              <div className="flex items-center gap-2">
                {statusIcon(task.status)}
                <span className="font-mono text-xs font-semibold text-[#F5F5F7]">{task.tool}</span>
                <span className="ml-auto font-mono text-[10px] text-[#5A5A68]">
                  {formatTime(task.startedAt)}
                </span>
              </div>
              {task.summary && (
                <p className="mt-1.5 truncate font-mono text-[11px] text-[#8B8B9A]">
                  {task.summary}
                </p>
              )}
              <div className="mt-2 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider">
                <span
                  className={
                    task.status === "done"
                      ? "text-[#22C55E]"
                      : task.status === "error"
                        ? "text-[#EF4444]"
                        : task.status === "waiting"
                          ? "text-[#F59E0B]"
                          : "text-[#6366F1]"
                  }
                >
                  {task.status}
                </span>
                {task.durationMs !== undefined && (
                  <span className="text-[#5A5A68]">{task.durationMs} ms</span>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
