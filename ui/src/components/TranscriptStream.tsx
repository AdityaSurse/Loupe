import { useEffect, useRef } from "react";
import type { TranscriptLine } from "../types";

interface TranscriptStreamProps {
  lines: TranscriptLine[];
  partial: string;
}

export function TranscriptStream({ lines, partial }: TranscriptStreamProps) {
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines.length, partial]);

  const recent = lines.slice(-10);

  return (
    <div className="mx-auto mt-6 flex w-full max-w-2xl flex-1 flex-col justify-end overflow-y-auto px-6 pb-4">
      <div className="space-y-3">
        {recent.length === 0 && !partial && (
          <p className="text-center text-sm text-zinc-500">
            Hands-free mode active. Your words appear in{" "}
            <span className="text-zinc-100">white</span>, Loupe&apos;s in{" "}
            <span className="text-violet-400">purple</span>.
          </p>
        )}

        {recent.map((line) => (
          <div
            key={line.id}
            className={`text-center leading-relaxed ${
              line.speaker === "user"
                ? "text-base font-medium text-white"
                : "text-base font-normal text-violet-300"
            }`}
          >
            {line.text}
          </div>
        ))}

        {partial && (
          <div className="text-center text-base font-medium italic text-white/80">
            {partial}
            <span className="caret-blink ml-1 inline-block h-4 w-[2px] align-middle bg-emerald-400" />
          </div>
        )}
        <div ref={endRef} />
      </div>
    </div>
  );
}
