import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Check, Mic, ShieldAlert } from "lucide-react";
import type { ConfirmPrompt } from "../types";

export interface ConfirmDialogProps {
  prompt: ConfirmPrompt | null;
  voiceConfirmedToken: number;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  prompt,
  voiceConfirmedToken,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const [activePrompt, setActivePrompt] = useState<ConfirmPrompt | null>(prompt);
  const [confirmedAnim, setConfirmedAnim] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const lastVoiceTokenRef = useRef(voiceConfirmedToken);
  const timerRef = useRef<number | undefined>(undefined);

  // Coordinate incoming prompts and simultaneous voice-confirm clears in one effect.
  useEffect(() => {
    const gotVoiceConfirm = voiceConfirmedToken !== lastVoiceTokenRef.current;
    if (gotVoiceConfirm) {
      lastVoiceTokenRef.current = voiceConfirmedToken;
      if (activePrompt) {
        setConfirmedAnim(true);
        if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
        timerRef.current = window.setTimeout(() => {
          setConfirmedAnim(false);
          setActivePrompt(null);
        }, 480);
        return;
      }
    }

    if (prompt) {
      if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
      setActivePrompt(prompt);
      setConfirmedAnim(false);
      setElapsedMs(0);
    } else if (!confirmedAnim && !gotVoiceConfirm) {
      setActivePrompt(null);
    }
  }, [prompt, voiceConfirmedToken, activePrompt, confirmedAnim]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    };
  }, []);

  const timeoutMs = (activePrompt?.timeoutS ?? 30) * 1000;

  // Countdown progress bar while dialog waits for confirmation.
  useEffect(() => {
    if (!activePrompt || confirmedAnim) return;
    const started = performance.now();
    const id = window.setInterval(() => {
      const next = performance.now() - started;
      setElapsedMs(Math.min(timeoutMs, next));
    }, 100);
    return () => window.clearInterval(id);
  }, [activePrompt, confirmedAnim, timeoutMs]);

  // Enter = confirm, Esc = cancel.
  useEffect(() => {
    if (!activePrompt || confirmedAnim) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Enter") {
        event.preventDefault();
        onConfirm();
      } else if (event.key === "Escape") {
        event.preventDefault();
        onCancel();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activePrompt, confirmedAnim, onCancel, onConfirm]);

  if (!activePrompt) return null;

  const isDestructive = activePrompt.risk.toLowerCase() === "destructive";
  const accentHex = isDestructive ? "#EF4444" : "#F59E0B";
  const remainingPct = Math.max(0, 100 - (elapsedMs / timeoutMs) * 100);
  const targets = activePrompt.targets ?? [];

  return (
    <div className="backdrop-in fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-[3px]">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="loupe-confirm-title"
        className="palette-in w-full max-w-[460px] overflow-hidden rounded-[10px] border border-[#34344A] bg-[#15151C]"
        style={{ borderTopColor: accentHex, borderTopWidth: 2 }}
      >
        {confirmedAnim ? (
          <div className="flex flex-col items-center justify-center gap-2 px-6 py-10">
            <div className="check-pop flex h-12 w-12 items-center justify-center rounded-full bg-[#22C55E]/20 text-[#22C55E]">
              <Check className="h-6 w-6" strokeWidth={2.5} />
            </div>
            <p
              className="text-[16px] font-bold text-[#F5F5F7]"
              style={{ fontFamily: "var(--font-display)" }}
            >
              Confirmed
            </p>
          </div>
        ) : (
          <>
            <div className="p-5">
              {/* 40px tinted circle icon + Space Grotesk 700 title */}
              <div className="flex items-start gap-3.5">
                <div
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full"
                  style={{
                    backgroundColor: isDestructive
                      ? "rgba(239, 68, 68, 0.16)"
                      : "rgba(245, 158, 11, 0.16)",
                    color: accentHex,
                  }}
                >
                  {isDestructive ? (
                    <ShieldAlert className="h-5 w-5" />
                  ) : (
                    <AlertTriangle className="h-5 w-5" />
                  )}
                </div>

                <div className="min-w-0 flex-1">
                  <div
                    className="font-mono text-[10px] font-semibold uppercase tracking-wider"
                    style={{ color: accentHex }}
                  >
                    {activePrompt.risk} · {activePrompt.tool}
                  </div>
                  <h2
                    id="loupe-confirm-title"
                    className="mt-0.5 text-[18px] font-bold leading-snug text-[#F5F5F7]"
                    style={{ fontFamily: "var(--font-display)" }}
                  >
                    {activePrompt.summary}
                  </h2>
                  <p className="mt-1 text-[13px] text-[#8B8B9A]">
                    Review carefully before Loupe runs this action.
                  </p>
                </div>
              </div>

              {/* Compact target list / command preview */}
              {(targets.length > 0 || activePrompt.preview) && (
                <div className="mt-4 max-h-36 overflow-y-auto rounded-[6px] border border-[#23232E] bg-[#07070A] p-2.5 font-mono text-[11.5px] text-[#F5F5F7]">
                  {targets.length > 0 ? (
                    <ul className="space-y-1">
                      {targets.map((target, idx) => (
                        <li key={idx} className="truncate text-[#F5F5F7]">
                          {target}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <pre className="whitespace-pre-wrap break-all">{activePrompt.preview}</pre>
                  )}
                </div>
              )}

              {/* Action buttons */}
              <div className="mt-5 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={onCancel}
                  className="rounded-[6px] border border-[#34344A] bg-transparent px-4 py-2 text-xs font-semibold text-[#F5F5F7] transition-colors hover:border-[#F5F5F7]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={onConfirm}
                  className={[
                    "rounded-[6px] px-4 py-2 text-xs font-semibold text-[#F5F5F7] transition-colors",
                    isDestructive
                      ? "bg-[#EF4444] hover:brightness-110"
                      : "bg-[#E11D74] hover:bg-[#FF2E8A]",
                  ].join(" ")}
                >
                  Confirm
                </button>
              </div>

              {/* Muted voice hint */}
              <div className="mt-3.5 flex items-center justify-center gap-1.5 text-[12px] text-[#8B8B9A]">
                <Mic className="h-3.5 w-3.5 text-[#E11D74]" />
                <span>or say &apos;confirm&apos; / &apos;cancel&apos;</span>
              </div>
            </div>

            {/* Thin timeout countdown bar */}
            <div className="h-[3px] w-full bg-[#23232E]">
              <div
                className="h-full transition-[width] duration-100 ease-linear"
                style={{
                  width: `${remainingPct}%`,
                  backgroundColor: accentHex,
                }}
              />
            </div>
          </>
        )}
      </div>
    </div>
  );
}