import type { VoiceState } from "../types";

interface VoiceOrbProps {
  state: VoiceState;
  micDbfs: number;
}

const STATE_LABEL: Record<VoiceState, string> = {
  idle: "Say \"Hey Jarvis\" to wake",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
};

const STATE_DOT: Record<VoiceState, string> = {
  idle: "bg-zinc-500",
  listening: "bg-emerald-400 shadow-[0_0_10px_#34d399]",
  thinking: "bg-sky-400 shadow-[0_0_10px_#38bdf8]",
  speaking: "bg-violet-400 shadow-[0_0_10px_#a78bfa]",
};

export function VoiceOrb({ state, micDbfs }: VoiceOrbProps) {
  // Map -60..0 dBFS to 0..1 amplitude for the listening reaction.
  const level = Math.max(0, Math.min(1, (micDbfs + 55) / 48));
  const listenScale = state === "listening" ? 1 + level * 0.28 : 1;
  const listenGlow = state === "listening" ? 0.35 + level * 0.65 : 0.35;

  const coreBackground =
    state === "listening"
      ? "radial-gradient(circle at 35% 30%, #6ee7b7 0%, #10b981 36%, #312e81 78%, #09090b 100%)"
      : state === "thinking"
        ? "radial-gradient(circle at 35% 30%, #93c5fd 0%, #3b82f6 34%, #6d28d9 74%, #09090b 100%)"
        : state === "speaking"
          ? "radial-gradient(circle at 35% 30%, #e9d5ff 0%, #8b5cf6 42%, #4c1d95 82%, #09090b 100%)"
          : "radial-gradient(circle at 35% 30%, #a78bfa 0%, #5b21b6 45%, #1e1b4b 82%, #09090b 100%)";

  const auraColor =
    state === "listening"
      ? `rgba(52, 211, 153, ${listenGlow * 0.55})`
      : state === "thinking"
        ? "rgba(59, 130, 246, 0.45)"
        : state === "speaking"
          ? "rgba(167, 139, 250, 0.6)"
          : "rgba(124, 58, 237, 0.28)";

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <div className="relative flex h-60 w-60 items-center justify-center">
        {/* Ambient blurred aura */}
        <div
          className="absolute inset-4 rounded-full blur-3xl transition-all duration-150"
          style={{
            background: auraColor,
            transform: `scale(${state === "listening" ? 1 + level * 0.45 : 1})`,
          }}
        />

        {/* Listening ripple rings */}
        {state === "listening" && (
          <>
            <div
              className="orb-ripple absolute inset-6 rounded-full border border-emerald-400/40"
              style={{ opacity: 0.25 + level * 0.6 }}
            />
            <div
              className="orb-ripple absolute inset-2 rounded-full border border-emerald-300/20"
              style={{ animationDelay: "0.7s", opacity: 0.2 + level * 0.4 }}
            />
          </>
        )}

        {/* Thinking swirling conic halo */}
        {state === "thinking" && (
          <>
            <div
              className="orb-thinking-ring absolute inset-3 rounded-full p-[2px]"
              style={{
                background:
                  "conic-gradient(from 0deg, transparent 0%, #38bdf8 30%, #8b5cf6 55%, transparent 80%)",
                WebkitMask:
                  "linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0)",
                WebkitMaskComposite: "xor",
                maskComposite: "exclude",
              }}
            />
            <div
              className="orb-thinking-inner absolute inset-7 rounded-full border border-dashed border-sky-400/40"
            />
          </>
        )}

        {/* Speaking pulse ring */}
        {state === "speaking" && (
          <div className="orb-ripple absolute inset-4 rounded-full border-2 border-violet-400/45" />
        )}

        {/* Main tactile orb */}
        <div
          className={[
            "relative h-40 w-40 rounded-full shadow-[inset_0_0_40px_rgba(255,255,255,0.22),0_0_60px_rgba(124,58,237,0.35)] transition-transform duration-75",
            state === "idle" ? "orb-idle" : "",
            state === "speaking" ? "orb-speaking" : "",
          ].join(" ")}
          style={{
            background: coreBackground,
            transform: state === "listening" ? `scale(${listenScale})` : undefined,
          }}
        >
          {/* Specular glass highlight */}
          <div className="absolute left-6 top-5 h-12 w-16 -rotate-12 rounded-full bg-white/25 blur-md" />
          {/* Fine inner ring */}
          <div className="absolute inset-2 rounded-full border border-white/15" />
        </div>
      </div>

      {/* Crisp state pill */}
      <div className="mt-4 flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1 text-xs font-medium tracking-wide text-zinc-300 backdrop-blur">
        <span className={`h-2 w-2 rounded-full transition-colors ${STATE_DOT[state]}`} />
        <span className="uppercase">{state}</span>
        <span className="text-zinc-500">•</span>
        <span className="text-zinc-400">{STATE_LABEL[state]}</span>
      </div>
    </div>
  );
}
