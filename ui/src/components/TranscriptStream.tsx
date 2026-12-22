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

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-3 overflow-y-auto px-6 py-4">
      {lines.length === 0 && !partial && (
        <div className="m-auto max-w-md rounded-[10px] border border-[#23232E] bg-[#0E0E13] px-5 py-4 text-center">
          <p
            className="text-sm font-semibold text-[#F5F5F7]"
            style={{ fontFamily: "var(--font-display)" }}
          >
            Ready for input
          </p>
          <p className="mt-1 text-xs text-[#8B8B9A]">
            Type below or toggle Voice mode in the top bar. Your turns appear in{" "}
            <span className="text-[#F5F5F7]">white</span>, Loupe&apos;s in{" "}
            <span className="text-[#E11D74]">magenta</span>.
          </p>
        </div>
      )}

      {lines.map((line) => {
        const isUser = line.speaker === "user";
        return (
          <div
            key={line.id}
            className={[
              "rounded-[10px] border px-4 py-3 text-sm leading-relaxed",
              isUser
                ? "ml-auto max-w-[82%] border-[#34344A] bg-[#15151C] text-[#F5F5F7]"
                : "mr-auto max-w-[88%] border-[#23232E] bg-[#0E0E13] text-[#F5F5F7]",
            ].join(" ")}
          >
            <div
              className={[
                "mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider",
                isUser ? "text-[#8B8B9A]" : "text-[#E11D74]",
              ].join(" ")}
            >
              {isUser ? "you" : "loupe"}
            </div>
            <div className="whitespace-pre-wrap">{line.text}</div>
          </div>
        );
      })}

      {partial && (
        <div className="ml-auto max-w-[82%] rounded-[10px] border border-[#34344A] bg-[#15151C] px-4 py-3 text-sm italic text-[#8B8B9A]">
          {partial}
          <span className="caret-blink ml-1 inline-block h-4 w-[2px] align-middle bg-[#E11D74]" />
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
