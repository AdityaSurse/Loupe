import { useState, type ReactNode } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  Loader2,
  Mic,
  RotateCcw,
  Volume2,
  XCircle,
} from "lucide-react";
import type { TaskStep, TranscriptLine } from "../types";

export interface MessageProps {
  message: TranscriptLine;
  defaultModel?: string;
  onRetry?: (text: string) => void;
  onReadAloud?: (text: string) => void;
}

function shortModel(model?: string): string {
  if (!model) return "qwen2.5:7b";
  const idx = model.indexOf(":");
  if (idx > 0) {
    const prefix = model.slice(0, idx).toLowerCase();
    if (prefix === "ollama" || prefix === "hf" || prefix === "huggingface") {
      return model.slice(idx + 1);
    }
  }
  return model;
}

function formatClock(ms: number): string {
  return new Date(ms).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function formatDuration(ms?: number): string | null {
  if (ms === undefined || ms < 0) return null;
  return `${(ms / 1000).toFixed(1)}s`;
}

function stepStatusIcon(status: TaskStep["status"]) {
  switch (status) {
    case "running":
      return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#6366F1]" />;
    case "done":
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#22C55E]" />;
    case "error":
      return <XCircle className="h-3.5 w-3.5 shrink-0 text-[#EF4444]" />;
    default:
      return <Clock className="h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />;
  }
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard API may be unavailable in restricted contexts.
    }
  };

  return (
    <div className="my-2.5 overflow-hidden rounded-[10px] border border-[#23232E] bg-[#07070A]">
      <div className="flex items-center justify-between border-b border-[#23232E] bg-[#0E0E13] px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-wider text-[#8B8B9A]">
          {language || "code"}
        </span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex items-center gap-1 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2 py-0.5 font-mono text-[10px] text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-[#22C55E]" />
              <span className="text-[#22C55E]">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-[12.5px] leading-relaxed text-[#F5F5F7]">
        <code>{code}</code>
      </pre>
    </div>
  );
}

/** Lightweight, safe inline markdown parser (code, bold, italic, links). */
function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|\*[^*\n]+\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let tokenIdx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const key = `${keyPrefix}-${tokenIdx++}`;

    if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={key}
          className="rounded-[4px] border border-[#23232E] bg-[#15151C] px-1.5 py-0.5 font-mono text-[12.5px] text-[#F5F5F7]"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      nodes.push(
        <strong key={key} className="font-semibold text-[#F5F5F7]">
          {token.slice(2, -2)}
        </strong>,
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(
        <em key={key} className="italic text-[#F5F5F7]/90">
          {token.slice(1, -1)}
        </em>,
      );
    } else if (token.startsWith("[")) {
      const linkMatch = token.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (linkMatch) {
        nodes.push(
          <a
            key={key}
            href={linkMatch[2]}
            target="_blank"
            rel="noreferrer"
            className="text-[#E11D74] underline decoration-[#E11D74]/40 underline-offset-2 hover:text-[#FF2E8A]"
          >
            {linkMatch[1]}
          </a>,
        );
      } else {
        nodes.push(token);
      }
    } else {
      nodes.push(token);
    }
    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function isTableSeparator(line: string): boolean {
  return /^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$/.test(line);
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

/** Dependency-free block markdown renderer supporting headings, lists, tables, quotes, code blocks. */
function MarkdownBody({ content, streaming }: { content: string; streaming?: boolean }) {
  const blocks: ReactNode[] = [];
  const parts = content.split(/(```[\s\S]*?```)/g);
  let blockKey = 0;

  for (const part of parts) {
    if (!part) continue;

    if (part.startsWith("```") && part.endsWith("```") && part.length >= 6) {
      const inner = part.slice(3, -3);
      const newlineIdx = inner.indexOf("\n");
      const lang = newlineIdx >= 0 ? inner.slice(0, newlineIdx).trim() : "";
      const code = newlineIdx >= 0 ? inner.slice(newlineIdx + 1) : inner;
      blocks.push(<CodeBlock key={`code-${blockKey++}`} language={lang} code={code.replace(/\n$/, "")} />);
      continue;
    }

    const lines = part.split("\n");
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) {
        i++;
        continue;
      }

      // Headings (# .. ####)
      const heading = line.match(/^(#{1,4})\s+(.+)$/);
      if (heading) {
        const level = heading[1].length;
        const text = heading[2];
        const sizeClass =
          level === 1
            ? "text-lg mt-3 mb-1.5"
            : level === 2
              ? "text-base mt-3 mb-1"
              : "text-sm mt-2.5 mb-1";
        blocks.push(
          <h3
            key={`h-${blockKey++}`}
            className={`font-bold text-[#F5F5F7] ${sizeClass}`}
            style={{ fontFamily: "var(--font-display)" }}
          >
            {renderInline(text, `h-${blockKey}`)}
          </h3>,
        );
        i++;
        continue;
      }

      // Blockquote
      if (line.trimStart().startsWith("> ")) {
        const quoteLines: string[] = [];
        while (i < lines.length && lines[i].trimStart().startsWith("> ")) {
          quoteLines.push(lines[i].trimStart().slice(2));
          i++;
        }
        blocks.push(
          <blockquote
            key={`q-${blockKey++}`}
            className="my-2 border-l-2 border-[#34344A] pl-3 text-[14.5px] italic text-[#8B8B9A]"
          >
            {quoteLines.map((ql, idx) => (
              <p key={idx}>{renderInline(ql, `q-${blockKey}-${idx}`)}</p>
            ))}
          </blockquote>,
        );
        continue;
      }

      // GFM Table
      if (
        line.includes("|") &&
        i + 1 < lines.length &&
        isTableSeparator(lines[i + 1])
      ) {
        const headers = splitTableRow(line);
        i += 2;
        const rows: string[][] = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          rows.push(splitTableRow(lines[i]));
          i++;
        }
        blocks.push(
          <div
            key={`tbl-${blockKey++}`}
            className="my-2.5 overflow-x-auto rounded-[10px] border border-[#23232E]"
          >
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-[#0E0E13]">
                <tr>
                  {headers.map((h, ci) => (
                    <th
                      key={ci}
                      className="border-b border-[#23232E] px-3 py-2 font-semibold text-[#F5F5F7]"
                      style={{ fontFamily: "var(--font-display)" }}
                    >
                      {renderInline(h, `th-${blockKey}-${ci}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="bg-[#07070A]">
                {rows.map((row, ri) => (
                  <tr key={ri} className="border-b border-[#23232E] last:border-b-0">
                    {headers.map((_, ci) => (
                      <td key={ci} className="px-3 py-1.5 text-[#F5F5F7]/90">
                        {renderInline(row[ci] ?? "", `td-${blockKey}-${ri}-${ci}`)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>,
        );
        continue;
      }

      // Unordered list
      if (/^\s*[-*]\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
          i++;
        }
        blocks.push(
          <ul key={`ul-${blockKey++}`} className="my-1.5 list-disc space-y-1 pl-5 text-[15px] leading-relaxed text-[#F5F5F7]">
            {items.map((item, idx) => (
              <li key={idx}>{renderInline(item, `ul-${blockKey}-${idx}`)}</li>
            ))}
          </ul>,
        );
        continue;
      }

      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
          i++;
        }
        blocks.push(
          <ol key={`ol-${blockKey++}`} className="my-1.5 list-decimal space-y-1 pl-5 text-[15px] leading-relaxed text-[#F5F5F7]">
            {items.map((item, idx) => (
              <li key={idx}>{renderInline(item, `ol-${blockKey}-${idx}`)}</li>
            ))}
          </ol>,
        );
        continue;
      }

      // Horizontal rule
      if (/^\s*---+\s*$/.test(line)) {
        blocks.push(<hr key={`hr-${blockKey++}`} className="my-3 border-[#23232E]" />);
        i++;
        continue;
      }

      // Paragraph (accumulate consecutive non-special lines)
      const paraLines: string[] = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^\s*[-*]\s+/.test(lines[i]) &&
        !/^\s*\d+\.\s+/.test(lines[i]) &&
        !lines[i].trimStart().startsWith("> ") &&
        !/^\s*---+\s*$/.test(lines[i]) &&
        !(lines[i].includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        paraLines.push(lines[i]);
        i++;
      }

      const isLast = i >= lines.length && part === parts[parts.length - 1];
      blocks.push(
        <p key={`p-${blockKey++}`} className="my-1.5 whitespace-pre-wrap text-[15px] leading-relaxed text-[#F5F5F7]">
          {renderInline(paraLines.join("\n"), `p-${blockKey}`)}
          {streaming && isLast && (
            <span className="caret-blink ml-1 inline-block h-[15px] w-[8px] translate-y-[2px] rounded-[1px] bg-[#E11D74]" />
          )}
        </p>,
      );
    }
  }

  if (blocks.length === 0 && streaming) {
    return (
      <span className="caret-blink inline-block h-[15px] w-[8px] rounded-[1px] bg-[#E11D74]" />
    );
  }

  return <div>{blocks}</div>;
}

function CollapsibleToolRow({ tools }: { tools: TaskStep[] }) {
  const [open, setOpen] = useState(false);
  const totalMs = tools.reduce((sum, t) => sum + (t.durationMs ?? 0), 0);
  const label = tools.length === 1 ? "1 tool" : `${tools.length} tools`;

  return (
    <div className="mb-2">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center gap-1.5 rounded-[6px] border border-[#23232E] bg-[#0E0E13] px-2.5 py-1 font-mono text-[11px] text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
      >
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        <span>{label}</span>
        {totalMs > 0 && <span className="text-[#5A5A68]">· {(totalMs / 1000).toFixed(1)}s</span>}
      </button>

      {open && (
        <div className="mt-2 space-y-1.5">
          {tools.map((task) => (
            <div
              key={task.id}
              className="rounded-[10px] border border-[#23232E] bg-[#15151C] px-3 py-2"
            >
              <div className="flex items-center gap-2">
                {stepStatusIcon(task.status)}
                <span className="font-mono text-xs font-semibold text-[#F5F5F7]">{task.tool}</span>
                {task.durationMs !== undefined && (
                  <span className="ml-auto font-mono text-[10px] text-[#5A5A68]">
                    {task.durationMs} ms
                  </span>
                )}
              </div>
              {task.summary && (
                <p className="mt-1 truncate font-mono text-[11px] text-[#8B8B9A]">{task.summary}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function Message({ message, defaultModel, onRetry, onReadAloud }: MessageProps) {
  const [copied, setCopied] = useState(false);

  const modelLabel = shortModel(message.model ?? defaultModel);
  const timeLabel = formatClock(message.timestamp);
  const durationLabel = formatDuration(message.durationMs);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Ignore clipboard permission errors.
    }
  };

  if (message.speaker === "user") {
    return (
      <div className="flex flex-col items-end">
        <div className="max-w-[80%] rounded-[10px] border border-[#23232E] bg-[#15151C] px-4 py-2.5 text-[15px] leading-relaxed text-[#F5F5F7]">
          <div className="whitespace-pre-wrap break-words">{message.text}</div>
        </div>
        <div className="mt-1 flex items-center gap-1.5 px-1 text-[12px] text-[#5A5A68]">
          {message.spoken && (
            <span className="inline-flex items-center gap-1 text-[#8B8B9A]">
              <Mic className="h-3 w-3 text-[#E11D74]" />
              <span>spoken</span>
              <span>·</span>
            </span>
          )}
          <span>{timeLabel}</span>
          {durationLabel && <span>· {durationLabel}</span>}
        </div>
      </div>
    );
  }

  return (
    <div className="group flex items-start gap-3">
      {/* 24px magenta square avatar with white "L" in Space Grotesk */}
      <div
        className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-[6px] bg-[#E11D74] text-[13px] font-bold text-[#F5F5F7]"
        style={{ fontFamily: "var(--font-display)" }}
        aria-hidden="true"
      >
        L
      </div>

      {/* Left-aligned body with no bubble */}
      <div
        className={[
          "min-w-0 flex-1",
          message.error ? "rounded-r-[10px] border-l-2 border-[#EF4444] bg-[#EF4444]/5 pl-3.5 py-2 pr-3" : "",
        ].join(" ")}
      >
        {message.tools && message.tools.length > 0 && (
          <CollapsibleToolRow tools={message.tools} />
        )}

        <MarkdownBody content={message.text} streaming={message.streaming} />

        {/* Error inline Retry button */}
        {message.error && onRetry && (
          <button
            type="button"
            onClick={() => onRetry(message.retryText ?? message.text)}
            className="mt-2 inline-flex items-center gap-1.5 rounded-[6px] border border-[#EF4444]/60 bg-[#15151C] px-2.5 py-1 text-xs font-medium text-[#F5F5F7] transition-colors hover:border-[#EF4444] hover:bg-[#EF4444]/15"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#EF4444]" />
            <span>Retry</span>
          </button>
        )}

        {/* Meta line (12px faint: model · time · duration + speaker icon) + hover actions */}
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-[#5A5A68]">
          <span className="font-mono text-[11px]">{modelLabel}</span>
          <span>·</span>
          <span>{timeLabel}</span>
          {durationLabel && (
            <>
              <span>·</span>
              <span>{durationLabel}</span>
            </>
          )}
          {message.readAloud && (
            <span title="Read aloud" className="inline-flex items-center text-[#8B8B9A]">
              <Volume2 className="h-3.5 w-3.5" />
            </span>
          )}

          {/* Hover actions: Copy, Retry, Read aloud */}
          {!message.streaming && (
            <div className="ml-2 inline-flex items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
              <button
                type="button"
                onClick={() => void handleCopy()}
                title="Copy"
                className="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-0.5 text-[11px] text-[#8B8B9A] transition-colors hover:bg-[#15151C] hover:text-[#F5F5F7]"
              >
                {copied ? <Check className="h-3 w-3 text-[#22C55E]" /> : <Copy className="h-3 w-3" />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>
              {onRetry && message.retryText && (
                <button
                  type="button"
                  onClick={() => onRetry(message.retryText!)}
                  title="Retry"
                  className="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-0.5 text-[11px] text-[#8B8B9A] transition-colors hover:bg-[#15151C] hover:text-[#F5F5F7]"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>Retry</span>
                </button>
              )}
              {onReadAloud && (
                <button
                  type="button"
                  onClick={() => onReadAloud(message.text)}
                  title="Read aloud"
                  className="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-0.5 text-[11px] text-[#8B8B9A] transition-colors hover:bg-[#15151C] hover:text-[#F5F5F7]"
                >
                  <Volume2 className="h-3 w-3" />
                  <span>Read aloud</span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}