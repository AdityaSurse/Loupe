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
      return <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-400" />;
    case "done":
      return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />;
    case "error":
      return <XCircle className="h-3.5 w-3.5 text-rose-400" />;
    default:
      return <Clock className="h-3.5 w-3.5 text-amber-400" />;
  }
}

export function TaskPanel({ tasks }: TaskPanelProps) {
  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-l border-white/[0.07] bg-[#0c0d11]">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-3 py-2.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          Tasks
        </span>
        <span className="text-[11px] text-zinc-500">{tasks.length}</span>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-2.5">
        {tasks.length === 0 ? (
          <p className="px-1 py-4 text-xs text-zinc-500">
            Tool steps appear here live as Loupe works.
          </p>
        ) : (
          tasks.map((task) => (
            <div
              key={task.id}
              className="rounded-lg border border-white/[0.06] bg-white/[0.025] p-2.5 transition-colors hover:border-white/[0.12]"
            >
              <div className="flex items-center gap-2">
                {statusIcon(task.status)}
                <span className="font-mono text-xs font-medium text-zinc-200">{task.tool}</span>
                <span className="ml-auto text-[10px] text-zinc-500">
                  {formatTime(task.startedAt)}
                </span>
              </div>
              {task.summary && (
                <p className="mt-1 truncate font-mono text-[11px] text-zinc-400">{task.summary}</p>
              )}
              <div className="mt-1.5 flex items-center justify-between text-[10px] uppercase tracking-wider">
                <span
                  className={
                    task.status === "done"
                      ? "text-emerald-400"
                      : task.status === "error"
                        ? "text-rose-400"
                        : "text-sky-400"
                  }
                >
                  {task.status}
                </span>
                {task.durationMs !== undefined && (
                  <span className="font-mono text-zinc-500">{task.durationMs} ms</span>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
