import { useEffect, useMemo, useRef, useState } from "react";
import type { OrbState } from "../types";

export interface VoiceOrbProps {
  state: OrbState;
  micLevel: number;
  ttsLevel?: number;
  activeTool?: string | null;
  compact?: boolean;
  onToggleVoice?: () => void;
}

type RGB = [number, number, number];

const RING_COUNT = 24;
const SEGMENTS = 64;
const STROKE_PER_PATH = 4; // 16 depth-shaded arcs per ring for silky 60fps Canvas 2D

const ALL_STATES: OrbState[] = [
  "idle",
  "listening",
  "thinking",
  "acting",
  "speaking",
  "waiting_confirm",
  "disconnected",
];

const STATE_TITLE: Record<OrbState, string> = {
  idle: "Idle",
  listening: "Listening",
  thinking: "Thinking",
  acting: "Acting",
  speaking: "Speaking",
  waiting_confirm: "Waiting for confirm",
  disconnected: "Disconnected",
};

const STATE_HEX: Record<OrbState, string> = {
  idle: "#8B8B9A",
  listening: "#E11D74",
  thinking: "#6366F1",
  acting: "#F59E0B",
  speaking: "#E11D74",
  waiting_confirm: "#F59E0B",
  disconnected: "#EF4444",
};

const STATE_RGB: Record<OrbState, RGB> = {
  idle: [139, 139, 154],           // #8B8B9A
  listening: [225, 29, 116],       // #E11D74
  thinking: [99, 102, 241],        // #6366F1 (shimmers with magenta)
  acting: [245, 158, 11],          // #F59E0B
  speaking: [225, 29, 116],        // #E11D74
  waiting_confirm: [245, 158, 11], // #F59E0B
  disconnected: [239, 68, 68],     // #EF4444
};

const MAGENTA_RGB: RGB = [225, 29, 116];
const MAGENTA_HOT_RGB: RGB = [255, 46, 138]; // #FF2E8A
const INDIGO_RGB: RGB = [99, 102, 241];

interface StateTargets {
  rgb: RGB;
  opacity: number;
  rotSpeed: number;
  tiltX: number;
  tiltZ: number;
  breathe: number;
  wobble: number;
  shimmer: number;
  pulse: number;
  ripple: number;
  confirmRing: number;
  motion: number;
  glowOpacity: number;
}

const STATE_TARGETS: Record<OrbState, StateTargets> = {
  idle: {
    rgb: STATE_RGB.idle,
    opacity: 1,
    rotSpeed: 0.24,
    tiltX: 0.36,
    tiltZ: 0.14,
    breathe: 1,
    wobble: 0,
    shimmer: 0,
    pulse: 0,
    ripple: 0,
    confirmRing: 0,
    motion: 1,
    glowOpacity: 0.14,
  },
  listening: {
    rgb: STATE_RGB.listening,
    opacity: 1,
    rotSpeed: 0.42,
    tiltX: 0.44,
    tiltZ: 0.18,
    breathe: 0,
    wobble: 1,
    shimmer: 0,
    pulse: 0,
    ripple: 0,
    confirmRing: 0,
    motion: 1,
    glowOpacity: 0.28,
  },
  thinking: {
    rgb: STATE_RGB.thinking,
    opacity: 1,
    rotSpeed: 1.65,
    tiltX: 0.86,
    tiltZ: 0.48,
    breathe: 0,
    wobble: 0,
    shimmer: 1,
    pulse: 0,
    ripple: 0,
    confirmRing: 0,
    motion: 1,
    glowOpacity: 0.26,
  },
  acting: {
    rgb: STATE_RGB.acting,
    opacity: 1,
    rotSpeed: 0.65,
    tiltX: 0.48,
    tiltZ: 0.22,
    breathe: 0,
    wobble: 0,
    shimmer: 0,
    pulse: 1,
    ripple: 0,
    confirmRing: 0,
    motion: 1,
    glowOpacity: 0.24,
  },
  speaking: {
    rgb: STATE_RGB.speaking,
    opacity: 1,
    rotSpeed: 0.48,
    tiltX: 0.40,
    tiltZ: 0.16,
    breathe: 0,
    wobble: 0,
    shimmer: 0,
    pulse: 0,
    ripple: 1,
    confirmRing: 0,
    motion: 1,
    glowOpacity: 0.30,
  },
  waiting_confirm: {
    rgb: STATE_RGB.waiting_confirm,
    opacity: 1,
    rotSpeed: 0,
    tiltX: 0.42,
    tiltZ: 0.16,
    breathe: 0,
    wobble: 0,
    shimmer: 0,
    pulse: 0,
    ripple: 0,
    confirmRing: 1,
    motion: 0,
    glowOpacity: 0.24,
  },
  disconnected: {
    rgb: STATE_RGB.disconnected,
    opacity: 0.5,
    rotSpeed: 0,
    tiltX: 0.34,
    tiltZ: 0.12,
    breathe: 0,
    wobble: 0,
    shimmer: 0,
    pulse: 0,
    ripple: 0,
    confirmRing: 0,
    motion: 0,
    glowOpacity: 0.12,
  },
};

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function mixRgb(a: RGB, b: RGB, t: number): RGB {
  return [
    Math.round(lerp(a[0], b[0], t)),
    Math.round(lerp(a[1], b[1], t)),
    Math.round(lerp(a[2], b[2], t)),
  ];
}

function contextLine(state: OrbState, activeTool?: string | null): string {
  switch (state) {
    case "idle":
      return "Say 'Hey Jarvis' or press the mic";
    case "listening":
      return "Speak naturally — click orb to stop";
    case "thinking":
      return "Planning next step…";
    case "acting":
      return activeTool ? `Running ${activeTool}…` : "Running tool…";
    case "speaking":
      return "Interrupt anytime by speaking";
    case "waiting_confirm":
      return "Say confirm or cancel";
    case "disconnected":
      return "Reconnecting to Loupe server…";
  }
}

export function VoiceOrb({
  state,
  micLevel,
  ttsLevel = 0,
  activeTool = null,
  compact = false,
  onToggleVoice,
}: VoiceOrbProps) {
  const showDebug = useMemo(() => {
    if (typeof window === "undefined") return false;
    return new URLSearchParams(window.location.search).get("debug") === "orb";
  }, []);

  const [debugState, setDebugState] = useState<OrbState | null>(null);
  const [debugLevel, setDebugLevel] = useState(0.65);

  const effectiveState: OrbState = showDebug && debugState ? debugState : state;
  const effectiveMic =
    showDebug && debugState === "listening" ? debugLevel : clamp01(micLevel);
  const effectiveTts =
    showDebug && debugState === "speaking" ? debugLevel : clamp01(ttsLevel);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const propsRef = useRef({
    state: effectiveState,
    micLevel: effectiveMic,
    ttsLevel: effectiveTts,
  });

  useEffect(() => {
    propsRef.current = {
      state: effectiveState,
      micLevel: effectiveMic,
      ttsLevel: effectiveTts,
    };
  }, [effectiveState, effectiveMic, effectiveTts]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reducedMotion = reducedMotionQuery.matches;

    let cssWidth = 280;
    let cssHeight = 280;
    const resize = () => {
      const rect = container.getBoundingClientRect();
      cssWidth = Math.max(120, Math.round(rect.width));
      cssHeight = Math.max(120, Math.round(rect.height));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(cssWidth * dpr);
      canvas.height = Math.round(cssHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(container);

    // Smoothly eased state parameters (~300ms settle via exponential damping tau = 0.10s).
    const initial = STATE_TARGETS[propsRef.current.state];
    const anim = {
      r: initial.rgb[0],
      g: initial.rgb[1],
      b: initial.rgb[2],
      opacity: initial.opacity,
      rotSpeed: initial.rotSpeed,
      tiltX: initial.tiltX,
      tiltZ: initial.tiltZ,
      breathe: initial.breathe,
      wobble: initial.wobble,
      shimmer: initial.shimmer,
      pulse: initial.pulse,
      ripple: initial.ripple,
      confirmRing: initial.confirmRing,
      motion: initial.motion,
      mic: propsRef.current.micLevel,
      tts: propsRef.current.ttsLevel,
    };

    let spin = 0;
    let time = 0;
    let lastNow = performance.now();
    let rafId = 0;
    let paused = document.hidden;

    const drawFrame = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) * 0.001));
      lastNow = now;

      const { state: curState, micLevel: targetMic, ttsLevel: targetTts } = propsRef.current;
      const target = STATE_TARGETS[curState];

      // 300ms ease (~95% complete at t = 0.30s -> tau = 0.10s).
      const ease = reducedMotion ? 1 : 1 - Math.exp(-dt / 0.10);
      anim.r = lerp(anim.r, target.rgb[0], ease);
      anim.g = lerp(anim.g, target.rgb[1], ease);
      anim.b = lerp(anim.b, target.rgb[2], ease);
      anim.opacity = lerp(anim.opacity, target.opacity, ease);
      anim.rotSpeed = lerp(anim.rotSpeed, target.rotSpeed, ease);
      anim.tiltX = lerp(anim.tiltX, target.tiltX, ease);
      anim.tiltZ = lerp(anim.tiltZ, target.tiltZ, ease);
      anim.breathe = lerp(anim.breathe, target.breathe, ease);
      anim.wobble = lerp(anim.wobble, target.wobble, ease);
      anim.shimmer = lerp(anim.shimmer, target.shimmer, ease);
      anim.pulse = lerp(anim.pulse, target.pulse, ease);
      anim.ripple = lerp(anim.ripple, target.ripple, ease);
      anim.confirmRing = lerp(anim.confirmRing, target.confirmRing, ease);
      anim.motion = lerp(anim.motion, target.motion, ease);

      // Faster attack / smooth release for live audio levels.
      const micEase = targetMic > anim.mic ? 1 - Math.exp(-dt / 0.045) : 1 - Math.exp(-dt / 0.12);
      const ttsEase = targetTts > anim.tts ? 1 - Math.exp(-dt / 0.045) : 1 - Math.exp(-dt / 0.12);
      anim.mic = lerp(anim.mic, targetMic, micEase);
      anim.tts = lerp(anim.tts, targetTts, ttsEase);

      if (!reducedMotion) {
        time += dt;
        spin += anim.rotSpeed * dt;
      }

      ctx.clearRect(0, 0, cssWidth, cssHeight);

      const cx = cssWidth * 0.5;
      const cy = cssHeight * 0.5;
      const baseRadius = Math.min(cssWidth, cssHeight) * 0.355;

      // Global scale modifiers (idle ±2% over 4s, acting steady pulse, speaking subtle swell).
      const breatheScale = 1 + anim.breathe * (0.02 * Math.sin(time * ((Math.PI * 2) / 4)));
      const actingPulse = 1 + anim.pulse * (0.045 * (0.5 + 0.5 * Math.sin(time * 5.2)));
      const speechSignal =
        anim.tts > 0.015
          ? anim.tts
          : anim.ripple * (0.28 + 0.24 * Math.sin(time * 7.5) * Math.sin(time * 2.7));
      const speakScale = 1 + anim.ripple * speechSignal * 0.05;
      const radius = baseRadius * (reducedMotion ? 1 : breatheScale * actingPulse * speakScale);

      // 3D rotation angles (dynamic perspective shift unless frozen/static/reduced-motion).
      const rx =
        anim.tiltX +
        (reducedMotion
          ? 0
          : Math.sin(time * 0.45) * 0.14 * (anim.shimmer * 1.8 + 0.5) * anim.motion);
      const rz =
        anim.tiltZ +
        (reducedMotion ? 0 : Math.cos(time * 0.37) * 0.10 * anim.motion);
      const cosX = Math.cos(rx);
      const sinX = Math.sin(rx);
      const cosZ = Math.cos(rz);
      const sinZ = Math.sin(rz);
      const fov = radius * 3.8;

      ctx.lineWidth = 1.25;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      // Pulsing outer confirmation ring when waiting_confirm is active.
      if (anim.confirmRing > 0.02) {
        const pulseWave = reducedMotion ? 0.5 : 0.5 + 0.5 * Math.sin(time * 3.6);
        const outerR = radius * (1.14 + pulseWave * 0.10);
        const outerAlpha = anim.confirmRing * (0.28 + (1 - pulseWave) * 0.52) * anim.opacity;
        ctx.beginPath();
        ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(245, 158, 11, ${outerAlpha.toFixed(3)})`;
        ctx.lineWidth = 1.25;
        ctx.stroke();
      }

      const baseColor: RGB = [anim.r, anim.g, anim.b];

      // Draw ~24 horizontal latitude contour rings from south to north.
      for (let i = 0; i < RING_COUNT; i++) {
        const u = i / (RING_COUNT - 1); // 0..1
        const phi = -Math.PI * 0.46 + u * Math.PI * 0.92;
        const latRadius = Math.cos(phi);
        const latY = Math.sin(phi);

        // Thinking shimmer shifts smoothly between magenta (#E11D74) and indigo (#6366F1).
        const shimmerMix = 0.5 + 0.5 * Math.sin(time * 2.4 + u * Math.PI * 2.1);
        let ringColor: RGB =
          anim.shimmer > 0.01
            ? mixRgb(baseColor, mixRgb(MAGENTA_RGB, INDIGO_RGB, shimmerMix), anim.shimmer)
            : baseColor;

        // Speaking ripple travels outward from equator across latitude rings.
        const distFromEquator = Math.abs(u - 0.5) * 2;
        const rippleWave = Math.sin(distFromEquator * 7.5 - time * 8.2);
        const rippleExpand =
          reducedMotion || anim.ripple < 0.01
            ? 0
            : anim.ripple * (0.04 + speechSignal * 0.16) * (0.5 + 0.5 * rippleWave);

        if (anim.ripple > 0.05 && rippleWave > 0.25) {
          ringColor = mixRgb(ringColor, MAGENTA_HOT_RGB, anim.ripple * speechSignal * 0.65);
        }

        const ringR = radius * (1 + rippleExpand) * latRadius;
        const ringY = radius * latY;

        // Precompute projected ring points with optional listening wobble.
        const xs = new Float32Array(SEGMENTS + 1);
        const ys = new Float32Array(SEGMENTS + 1);
        const depths = new Float32Array(SEGMENTS + 1);

        const wobbleStrength =
          reducedMotion || anim.wobble < 0.01
            ? 0
            : anim.wobble * (0.016 + anim.mic * 0.18) * (0.35 + 0.65 * latRadius);

        for (let s = 0; s <= SEGMENTS; s++) {
          const theta = (s / SEGMENTS) * Math.PI * 2 + spin;
          const wave =
            wobbleStrength > 0
              ? Math.sin(theta * 5 + time * 9.5 + i * 0.55) * 0.65 +
                Math.sin(theta * 3 - time * 6.2 + i * 0.35) * 0.35
              : 0;
          const rMod = ringR * (1 + wave * wobbleStrength);
          const yMod = ringY + wave * wobbleStrength * radius * 0.24;

          const x0 = rMod * Math.cos(theta);
          const z0 = rMod * Math.sin(theta);

          // Rotate around X (tilt) then Z (gentle roll) so latitude contours shift in 3D.
          const y1 = yMod * cosX - z0 * sinX;
          const z1 = yMod * sinX + z0 * cosX;
          const x2 = x0 * cosZ - y1 * sinZ;
          const y2 = x0 * sinZ + y1 * cosZ;

          const scale = fov / (fov + z1);
          xs[s] = cx + x2 * scale;
          ys[s] = cy + y2 * scale;
          depths[s] = clamp01((radius - z1) / (2 * radius));
        }

        // Stroke in short chunks so front arcs gleam brightly and rear arcs fade smoothly.
        for (let s = 0; s < SEGMENTS; s += STROKE_PER_PATH) {
          const end = Math.min(SEGMENTS, s + STROKE_PER_PATH);
          const midDepth = depths[Math.min(SEGMENTS, s + 2)];
          const depthAlpha = 0.08 + Math.pow(midDepth, 1.45) * 0.86;
          const alpha = depthAlpha * anim.opacity;

          ctx.beginPath();
          ctx.moveTo(xs[s], ys[s]);
          for (let k = s + 1; k <= end; k++) {
            ctx.lineTo(xs[k], ys[k]);
          }
          ctx.strokeStyle = `rgba(${ringColor[0]}, ${ringColor[1]}, ${ringColor[2]}, ${alpha.toFixed(3)})`;
          ctx.stroke();
        }
      }
    };

    const tick = (now: number) => {
      if (paused) return;
      drawFrame(now);
      rafId = window.requestAnimationFrame(tick);
    };

    const onVisibility = () => {
      paused = document.hidden;
      if (paused) {
        window.cancelAnimationFrame(rafId);
      } else {
        lastNow = performance.now();
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const onMotionChange = (e: MediaQueryListEvent) => {
      reducedMotion = e.matches;
    };

    document.addEventListener("visibilitychange", onVisibility);
    reducedMotionQuery.addEventListener("change", onMotionChange);

    if (!paused) {
      rafId = window.requestAnimationFrame(tick);
    }

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      reducedMotionQuery.removeEventListener("change", onMotionChange);
    };
  }, []);

  const glowHex = STATE_HEX[effectiveState];
  const glowRgb = STATE_RGB[effectiveState];
  const glowAlpha = STATE_TARGETS[effectiveState].glowOpacity;
  const label = STATE_TITLE[effectiveState];
  const hint = contextLine(effectiveState, activeTool);

  return (
    <div
      className={[
        "flex shrink-0 flex-col items-center justify-center select-none transition-[padding] duration-300 ease-out",
        compact ? "pt-3 pb-1" : "pt-5 pb-2",
      ].join(" ")}
    >
      <button
        type="button"
        onClick={onToggleVoice}
        aria-label={`Voice orb: ${label}. Click to toggle voice mode.`}
        title="Click to toggle voice mode"
        className={[
          "group relative flex cursor-pointer items-center justify-center rounded-full bg-transparent outline-none transition-[width,height] duration-300 ease-out focus-visible:ring-2 focus-visible:ring-[#E11D74]",
          compact ? "h-[120px] w-[120px]" : "h-[180px] w-[180px] md:h-[280px] md:w-[280px]",
        ].join(" ")}
      >
        {/* Soft radial glow in the state colour behind the contour sphere */}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-[-14%] rounded-full transition-[background,opacity] duration-300 ease-out"
          style={{
            background: `radial-gradient(circle, rgba(${glowRgb[0]}, ${glowRgb[1]}, ${glowRgb[2]}, ${glowAlpha}) 0%, rgba(${glowRgb[0]}, ${glowRgb[1]}, ${glowRgb[2]}, ${(glowAlpha * 0.35).toFixed(3)}) 42%, transparent 72%)`,
            opacity: effectiveState === "disconnected" ? 0.5 : 1,
          }}
        />

        <div ref={containerRef} className="relative h-full w-full">
          <canvas ref={canvasRef} className="block h-full w-full" />
        </div>
      </button>

      {/* State title (Space Grotesk 700, 20px) + single muted context line */}
      <div className={["flex flex-col items-center text-center", compact ? "mt-0.5 gap-0.5" : "mt-1 gap-1"].join(" ")}>
        <div
          className={[
            "font-bold leading-tight tracking-tight text-[#F5F5F7] transition-[color,font-size] duration-300",
            compact ? "text-[16px]" : "text-[20px]",
          ].join(" ")}
          style={{
            fontFamily: "var(--font-display)",
            opacity: effectiveState === "disconnected" ? 0.7 : 1,
          }}
        >
          {label}
        </div>
        {!compact && (
          <p className="text-[13px] leading-snug text-[#8B8B9A] transition-opacity duration-300">
            <span
              className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full align-middle transition-colors duration-300"
              style={{ backgroundColor: glowHex }}
            />
            {hint}
          </p>
        )}
      </div>

      {/* Dev-only state previewer enabled via ?debug=orb */}
      {showDebug && (
        <div className="mt-3 flex flex-wrap items-center justify-center gap-1.5 rounded-[10px] border border-[#23232E] bg-[#0E0E13] px-2.5 py-2">
          <button
            type="button"
            onClick={() => setDebugState(null)}
            className={[
              "rounded-[6px] border px-2 py-0.5 font-mono text-[10px] transition-colors",
              debugState === null
                ? "border-[#E11D74] bg-[rgba(225,29,116,0.14)] text-[#F5F5F7]"
                : "border-[#23232E] bg-[#15151C] text-[#8B8B9A] hover:text-[#F5F5F7]",
            ].join(" ")}
          >
            live
          </button>
          {ALL_STATES.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setDebugState(st)}
              className={[
                "rounded-[6px] border px-2 py-0.5 font-mono text-[10px] transition-colors",
                debugState === st
                  ? "border-[#34344A] bg-[#15151C] text-[#F5F5F7]"
                  : "border-[#23232E] bg-transparent text-[#8B8B9A] hover:text-[#F5F5F7]",
              ].join(" ")}
              style={
                debugState === st
                  ? { borderColor: STATE_HEX[st], color: STATE_HEX[st] }
                  : undefined
              }
            >
              {st}
            </button>
          ))}
          {(debugState === "listening" || debugState === "speaking") && (
            <label className="ml-1 flex items-center gap-1.5 font-mono text-[10px] text-[#8B8B9A]">
              <span>lvl</span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={debugLevel}
                onChange={(e) => setDebugLevel(Number(e.target.value))}
                className="w-20 accent-[#E11D74]"
              />
              <span className="w-7 text-right text-[#F5F5F7]">{debugLevel.toFixed(2)}</span>
            </label>
          )}
        </div>
      )}
    </div>
  );
}