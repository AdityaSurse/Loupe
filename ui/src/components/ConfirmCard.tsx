import { ShieldAlert } from "lucide-react";
import type { ConfirmPrompt } from "../types";

interface ConfirmCardProps {
  prompt: ConfirmPrompt;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmCard({ prompt, onConfirm, onCancel }: ConfirmCardProps) {
  const isDestructive = prompt.risk.toLowerCase() === "destructive";
  const accentColor = isDestructive ? "#EF4444" : "#F59E0B";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6">
      <div
        className="w-full max-w-xl rounded-[10px] border bg-[#15151C] p-6"
        style={{ borderColor: accentColor }}
      >
        <div className="flex items-center gap-3">
          <div
            className="flex h-10 w-10 items-center justify-center rounded-[6px] border bg-[#0E0E13]"
            style={{ borderColor: accentColor, color: accentColor }}
          >
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#8B8B9A]">
              {prompt.risk} · {prompt.tool}
            </div>
            <h2
              className="text-lg font-bold text-[#F5F5F7]"
              style={{ fontFamily: "var(--font-display)" }}
            >
              {prompt.summary}
            </h2>
          </div>
        </div>

        {prompt.preview && (
          <pre className="mt-4 max-h-48 overflow-auto rounded-[6px] border border-[#23232E] bg-[#07070A] p-3 font-mono text-xs text-[#F5F5F7]">
            {prompt.preview}
          </pre>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-[#23232E] bg-[#0E0E13] px-4 py-3">
          <p className="text-xs font-medium text-[#8B8B9A]">
            Say <span className="font-semibold text-[#22C55E]">confirm</span> or{" "}
            <span className="font-semibold text-[#EF4444]">cancel</span>
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onCancel}
              className="rounded-[6px] border border-[#EF4444]/60 bg-[#0E0E13] px-4 py-1.5 text-xs font-semibold text-[#EF4444] transition-colors hover:bg-[#EF4444] hover:text-[#07070A]"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirm}
              className="rounded-[6px] border border-[#22C55E]/60 bg-[#22C55E] px-4 py-1.5 text-xs font-semibold text-[#07070A] transition-colors hover:brightness-110"
            >
              Confirm
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
