import type { VoiceState } from "../types";

interface VoiceOrbProps {
  state: VoiceState;
  micDbfs: number;
}

const STATE_LABEL: Record<VoiceState, string> = {
  idle: "IDLE",
  listening: "LISTENING",
  thinking: "THINKING",
  speaking: "SPEAKING",
};

const STATE_COLOR: Record<VoiceState, string> = {
  idle: "#8B8B9A",
  listening: "#22C55E",
  thinking: "#6366F1",
  speaking: "#E11D74",
};

export function VoiceOrb({ state, micDbfs }: VoiceOrbProps) {
  const level = Math.max(0, Math.min(1, (micDbfs + 55) / 48));
  const scale = state === "listening" ? 1 + level * 0.2 : 1;
  const ringColor = STATE_COLOR[state];

  return (
    <div className="flex flex-col items-center justify-center select-none pt-6 pb-2">
      <div className="relative flex h-44 w-44 items-center justify-center">
        {/* Sharp outer ring */}
        <div
          className={[
            "absolute inset-2 rounded-full border",
            state === "thinking" ? "orb-thinking-ring border-dashed" : "",
          ].join(" ")}
          style={{ borderColor: state === "idle" ? "#23232E" : ringColor }}
        />

        {/* Core solid high-contrast orb */}
        <div
          className={[
            "relative flex h-28 w-28 items-center justify-center rounded-full border-2 bg-[#0E0E13] transition-transform duration-75",
            state === "idle" ? "orb-idle" : "",
            state === "speaking" ? "orb-speaking" : "",
          ].join(" ")}
          style={{
            borderColor: ringColor,
            transform: state === "listening" ? `scale(${scale})` : undefined,
          }}
        >
          <div
            className="h-10 w-10 rounded-full transition-colors duration-150"
            style={{ backgroundColor: state === "idle" ? "#23232E" : ringColor }}
          />
        </div>
      </div>

      {/* Crisp state label */}
      <div className="mt-2 flex items-center gap-2 rounded-[6px] border border-[#23232E] bg-[#0E0E13] px-3 py-1 font-mono text-[11px] font-medium tracking-wider text-[#F5F5F7]">
        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: ringColor }} />
        <span>{STATE_LABEL[state]}</span>
        {state === "listening" && (
          <span className="text-[#8B8B9A]">{micDbfs.toFixed(0)} dBFS</span>
        )}
      </div>
    </div>
  );
}
