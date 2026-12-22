import { ShieldAlert } from "lucide-react";
import type { ConfirmPrompt } from "../types";

interface ConfirmCardProps {
  prompt: ConfirmPrompt;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmCard({ prompt, onConfirm, onCancel }: ConfirmCardProps) {
  const isDestructive = prompt.risk.toLowerCase() === "destructive";

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-6 backdrop-blur-sm">
      <div
        className={[
          "pointer-events-auto w-full max-w-xl rounded-2xl border p-6 shadow-2xl",
          isDestructive
            ? "border-rose-500/50 bg-[#140d10]"
            : "border-amber-400/50 bg-[#13110b]",
        ].join(" ")}
      >
        <div className="flex items-center gap-3">
          <div
            className={[
              "flex h-10 w-10 items-center justify-center rounded-xl",
              isDestructive ? "bg-rose-500/20 text-rose-400" : "bg-amber-400/20 text-amber-300",
            ].join(" ")}
          >
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-widest text-zinc-400">
              {prompt.risk} action • {prompt.tool}
            </div>
            <h2 className="text-lg font-semibold text-white">{prompt.summary}</h2>
          </div>
        </div>

        {prompt.preview && (
          <pre className="mt-4 max-h-48 overflow-auto rounded-lg border border-white/10 bg-black/50 p-3 font-mono text-xs text-zinc-300">
            {prompt.preview}
          </pre>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3">
          <p className="text-sm font-medium tracking-wide text-zinc-200">
            Say <span className="text-emerald-400">confirm</span> or{" "}
            <span className="text-rose-400">cancel</span>
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onCancel}
              className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-4 py-1.5 text-sm font-medium text-rose-200 transition-colors hover:bg-rose-500/25"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirm}
              className="rounded-lg border border-emerald-500/40 bg-emerald-500/20 px-4 py-1.5 text-sm font-medium text-emerald-200 transition-colors hover:bg-emerald-500/30"
            >
              Confirm
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
