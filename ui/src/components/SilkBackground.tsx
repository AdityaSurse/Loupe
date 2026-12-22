import { useEffect, useRef, useState } from "react";
import type { OrbState } from "../types";

interface SilkBackgroundProps {
  orbState: OrbState;
}

const VERTEX_SHADER = `
attribute vec2 a_pos;
void main() {
  gl_Position = vec4(a_pos, 0.0, 1.0);
}
`;

// Flowing charcoal silk folds (#07070A -> #1A1A22), animated ~4% film grain,
// and a drifting magenta glow (~10% opacity) modulated by orb state.
const FRAGMENT_SHADER = `
precision mediump float;

uniform vec2 u_resolution;
uniform float u_time;
uniform float u_glow;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float value = 0.0;
  float amp = 0.5;
  for (int i = 0; i < 4; i++) {
    value += amp * noise(p);
    p *= 2.04;
    amp *= 0.5;
  }
  return value;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_resolution;
  vec2 p = uv * 2.0 - 1.0;
  p.x *= u_resolution.x / max(u_resolution.y, 1.0);

  float t = u_time * 0.14;

  // Domain-warped sine silk folds.
  vec2 q = vec2(
    fbm(p * 0.9 + vec2(t * 0.6, -t * 0.4)),
    fbm(p * 0.9 + vec2(-t * 0.5, t * 0.7))
  );
  float warp = fbm(p * 1.15 + 1.8 * q + vec2(0.0, t * 0.3));
  float fold = 0.5 + 0.5 * sin(p.x * 2.4 + p.y * 1.3 + warp * 5.2 + t * 1.1);
  fold = smoothstep(0.08, 0.95, fold);

  vec3 cDark = vec3(0.027, 0.027, 0.039);   // #07070A
  vec3 cChar = vec3(0.102, 0.102, 0.133);   // #1A1A22
  vec3 color = mix(cDark, cChar, fold * 0.85);

  // Drifting faint magenta glow behind the orb area (top-centre).
  vec2 glowCenter = vec2(0.5 + 0.07 * sin(t * 0.9), 0.70 + 0.04 * cos(t * 0.7));
  float d = length((uv - glowCenter) * vec2(1.15, 1.45));
  float glowMask = exp(-d * d * 4.2);
  vec3 magenta = vec3(0.882, 0.114, 0.455); // #E11D74
  color += magenta * glowMask * u_glow;

  // Subtle animated film grain (~4% opacity).
  float grain = (hash(gl_FragCoord.xy + fract(u_time * 13.7) * 91.0) - 0.5) * 0.04;
  color += grain;

  gl_FragColor = vec4(clamp(color, 0.0, 1.0), 1.0);
}
`;

function compileShader(gl: WebGLRenderingContext, type: number, source: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function targetGlowForState(state: OrbState): number {
  switch (state) {
    case "listening":
      return 0.16;
    case "speaking":
      return 0.19;
    case "thinking":
      return 0.12;
    case "acting":
      return 0.11;
    case "waiting_confirm":
      return 0.08;
    case "disconnected":
      return 0.03;
    default:
      return 0.09;
  }
}

export function SilkBackground({ orbState }: SilkBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const glowTargetRef = useRef(targetGlowForState(orbState));
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    glowTargetRef.current = targetGlowForState(orbState);
  }, [orbState]);

  useEffect(() => {
    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      setFallback(true);
      return;
    }

    const canvas = canvasRef.current;
    if (!canvas) return;

    const gl = canvas.getContext("webgl", {
      alpha: false,
      antialias: false,
      depth: false,
      powerPreference: "low-power",
      stencil: false,
    });
    if (!gl) {
      setFallback(true);
      return;
    }

    const vert = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER);
    const frag = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER);
    if (!vert || !frag) {
      setFallback(true);
      return;
    }

    const program = gl.createProgram();
    if (!program) {
      setFallback(true);
      return;
    }
    gl.attachShader(program, vert);
    gl.attachShader(program, frag);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      setFallback(true);
      return;
    }

    gl.useProgram(program);

    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
      gl.STATIC_DRAW,
    );

    const posLoc = gl.getAttribLocation(program, "a_pos");
    gl.enableVertexAttribArray(posLoc);
    gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0);

    const uRes = gl.getUniformLocation(program, "u_resolution");
    const uTime = gl.getUniformLocation(program, "u_time");
    const uGlow = gl.getUniformLocation(program, "u_glow");

    const resize = () => {
      // Half resolution keeps GPU/battery overhead tiny while silk stays smooth.
      const w = Math.max(1, Math.floor(window.innerWidth * 0.5));
      const h = Math.max(1, Math.floor(window.innerHeight * 0.5));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
        gl.viewport(0, 0, w, h);
      }
    };

    resize();
    window.addEventListener("resize", resize);

    let rafId = 0;
    let lastDraw = 0;
    let paused = document.hidden;
    let currentGlow = glowTargetRef.current;
    const startMs = performance.now();
    const minFrameMs = 1000 / 30; // Cap at 30 fps.

    const render = (now: number) => {
      if (paused) return;
      rafId = window.requestAnimationFrame(render);
      if (now - lastDraw < minFrameMs) return;
      lastDraw = now;

      currentGlow += (glowTargetRef.current - currentGlow) * 0.08;
      gl.uniform2f(uRes, canvas.width, canvas.height);
      gl.uniform1f(uTime, (now - startMs) * 0.001);
      gl.uniform1f(uGlow, currentGlow);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    };

    const onVisibility = () => {
      paused = document.hidden;
      if (paused) {
        window.cancelAnimationFrame(rafId);
      } else {
        lastDraw = 0;
        rafId = window.requestAnimationFrame(render);
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    if (!paused) {
      rafId = window.requestAnimationFrame(render);
    }

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", onVisibility);
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      gl.deleteShader(vert);
      gl.deleteShader(frag);
    };
  }, []);

  if (fallback) {
    return (
      <div
        aria-hidden="true"
        className="silk-fallback pointer-events-none fixed inset-0 z-0"
      />
    );
  }

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="silk-fallback pointer-events-none fixed inset-0 z-0 h-full w-full"
    />
  );
}
