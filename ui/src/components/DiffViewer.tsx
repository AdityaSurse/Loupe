import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Check, Undo2, X } from "lucide-react";

export interface DiffViewerProps {
  diff: string;
  filePath?: string;
  loading?: boolean;
  error?: string | null;
  onAcceptAll?: () => void;
  onRejectAll?: () => void;
}

type DiffLineKind = "context" | "add" | "remove";

interface DiffLine {
  kind: DiffLineKind;
  oldNo: number | null;
  newNo: number | null;
  text: string;
  highlight?: { start: number; end: number };
}

interface DiffHunk {
  id: string;
  header: string;
  lines: DiffLine[];
}

type HunkDecision = "pending" | "accepted" | "rejected";
type DisplaySegment =
  | { kind: "line"; line: DiffLine }
  | { kind: "collapsed"; key: string; lines: DiffLine[] };

function computeWordDiff(
  a: string,
  b: string,
): { aRange?: { start: number; end: number }; bRange?: { start: number; end: number } } {
  let start = 0;
  const minLen = Math.min(a.length, b.length);
  while (start < minLen && a[start] === b[start]) start++;

  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--;
    endB--;
  }

  return {
    aRange: endA > start ? { start, end: endA } : undefined,
    bRange: endB > start ? { start, end: endB } : undefined,
  };
}

function parseUnifiedDiff(diff: string): { path: string; hunks: DiffHunk[]; additions: number; deletions: number } {
  const rawLines = diff.split("\n");
  let detectedPath = "";
  const hunks: DiffHunk[] = [];
  let current: DiffHunk | null = null;
  let oldLine = 1;
  let newLine = 1;
  let additions = 0;
  let deletions = 0;

  for (const raw of rawLines) {
    if (raw.startsWith("+++ ")) {
      const candidate = raw.slice(4).trim().replace(/^b\//, "");
      if (candidate && candidate !== "/dev/null") detectedPath = candidate;
      continue;
    }
    if (raw.startsWith("--- ") || raw.startsWith("diff --git ") || raw.startsWith("index ")) {
      continue;
    }

    const hunkHeader = raw.match(/^@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@(.*)$/);
    if (hunkHeader) {
      if (current) hunks.push(current);
      oldLine = Number(hunkHeader[1]);
      newLine = Number(hunkHeader[2]);
      current = {
        id: `hunk-${hunks.length}`,
        header: raw,
        lines: [],
      };
      continue;
    }

    if (!current) {
      if (!raw.trim()) continue;
      current = { id: "hunk-0", header: "@@ -1 +1 @@", lines: [] };
    }

    if (raw.startsWith("+")) {
      additions++;
      current.lines.push({ kind: "add", oldNo: null, newNo: newLine++, text: raw.slice(1) });
    } else if (raw.startsWith("-")) {
      deletions++;
      current.lines.push({ kind: "remove", oldNo: oldLine++, newNo: null, text: raw.slice(1) });
    } else if (raw.startsWith("\\")) {
      // Skip "\ No newline at end of file"
      continue;
    } else {
      const text = raw.startsWith(" ") ? raw.slice(1) : raw;
      current.lines.push({ kind: "context", oldNo: oldLine++, newNo: newLine++, text });
    }
  }
  if (current) hunks.push(current);

  // Compute inline word-level highlight ranges for adjacent removed/added line pairs.
  for (const hunk of hunks) {
    let i = 0;
    while (i < hunk.lines.length) {
      if (hunk.lines[i].kind === "remove") {
        const remStart = i;
        while (i < hunk.lines.length && hunk.lines[i].kind === "remove") i++;
        const addStart = i;
        while (i < hunk.lines.length && hunk.lines[i].kind === "add") i++;
        const pairs = Math.min(addStart - remStart, i - addStart);
        for (let p = 0; p < pairs; p++) {
          const remLine = hunk.lines[remStart + p];
          const addLine = hunk.lines[addStart + p];
          const { aRange, bRange } = computeWordDiff(remLine.text, addLine.text);
          remLine.highlight = aRange;
          addLine.highlight = bRange;
        }
      } else {
        i++;
      }
    }
  }

  return { path: detectedPath, hunks, additions, deletions };
}

function splitPath(fullPath: string): { folder: string; file: string } {
  const idx = fullPath.lastIndexOf("/");
  if (idx < 0) return { folder: "", file: fullPath || "patch" };
  return { folder: fullPath.slice(0, idx + 1), file: fullPath.slice(idx + 1) };
}

function renderTextWithHighlight(line: DiffLine): ReactNode {
  if (!line.highlight || line.kind === "context") {
    return line.text || " ";
  }
  const { start, end } = line.highlight;
  const markClass =
    line.kind === "add"
      ? "rounded-[2px] bg-[#22C55E]/35 text-[#F5F5F7]"
      : "rounded-[2px] bg-[#EF4444]/35 text-[#F5F5F7]";
  return (
    <>
      {line.text.slice(0, start)}
      <span className={markClass}>{line.text.slice(start, end)}</span>
      {line.text.slice(end)}
    </>
  );
}

/** Collapse runs of >= 3 consecutive unchanged context lines into expandable rows. */
function segmentHunkLines(lines: DiffLine[], hunkId: string, expandedKeys: Set<string>): DisplaySegment[] {
  const out: DisplaySegment[] = [];
  let i = 0;
  while (i < lines.length) {
    if (lines[i].kind !== "context") {
      out.push({ kind: "line", line: lines[i] });
      i++;
      continue;
    }
    const start = i;
    while (i < lines.length && lines[i].kind === "context") i++;
    const run = lines.slice(start, i);
    const key = `${hunkId}:${start}`;
    if (run.length >= 3 && !expandedKeys.has(key)) {
      out.push({ kind: "collapsed", key, lines: run });
    } else {
      for (const l of run) out.push({ kind: "line", line: l });
    }
  }
  return out;
}

interface SplitPair {
  left: DiffLine | null;
  right: DiffLine | null;
}

function buildSplitPairs(lines: DiffLine[]): SplitPair[] {
  const pairs: SplitPair[] = [];
  let i = 0;
  while (i < lines.length) {
    if (lines[i].kind === "context") {
      pairs.push({ left: lines[i], right: lines[i] });
      i++;
      continue;
    }
    const rems: DiffLine[] = [];
    while (i < lines.length && lines[i].kind === "remove") {
      rems.push(lines[i]);
      i++;
    }
    const adds: DiffLine[] = [];
    while (i < lines.length && lines[i].kind === "add") {
      adds.push(lines[i]);
      i++;
    }
    const maxLen = Math.max(rems.length, adds.length);
    for (let k = 0; k < maxLen; k++) {
      pairs.push({ left: rems[k] ?? null, right: adds[k] ?? null });
    }
  }
  return pairs;
}

export function DiffViewer({
  diff,
  filePath,
  loading = false,
  error = null,
  onAcceptAll,
  onRejectAll,
}: DiffViewerProps) {
  const parsed = useMemo(() => parseUnifiedDiff(diff), [diff]);
  const [viewMode, setViewMode] = useState<"unified" | "split">("unified");
  const [decisions, setDecisions] = useState<Record<string, HunkDecision>>({});
  const [expandedContext, setExpandedContext] = useState<Set<string>>(() => new Set());
  const [activeHunkIdx, setActiveHunkIdx] = useState(0);

  useEffect(() => {
    setDecisions({});
    setExpandedContext(new Set());
    setActiveHunkIdx(0);
  }, [diff]);

  const setHunkDecision = (id: string, value: HunkDecision) => {
    setDecisions((prev) => ({ ...prev, [id]: value }));
  };

  // Keyboard shortcuts: j/k move hunks, a accept, r reject.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (parsed.hunks.length === 0) return;

      const key = event.key.toLowerCase();
      if (key === "j") {
        event.preventDefault();
        setActiveHunkIdx((prev) => Math.min(parsed.hunks.length - 1, prev + 1));
      } else if (key === "k") {
        event.preventDefault();
        setActiveHunkIdx((prev) => Math.max(0, prev - 1));
      } else if (key === "a") {
        event.preventDefault();
        const hunk = parsed.hunks[activeHunkIdx];
        if (hunk) setHunkDecision(hunk.id, "accepted");
      } else if (key === "r") {
        event.preventDefault();
        const hunk = parsed.hunks[activeHunkIdx];
        if (hunk) setHunkDecision(hunk.id, "rejected");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeHunkIdx, parsed.hunks]);

  const displayPath = filePath || parsed.path || "changes.diff";
  const { folder, file } = splitPath(displayPath);

  const expandContextKey = (key: string) => {
    setExpandedContext((prev) => new Set(prev).add(key));
  };

  return (
    <div className="flex h-full flex-col bg-[#07070A]">
      {/* Diff Header */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#23232E] bg-[#0E0E13] px-3 py-2">
        <div className="flex min-w-0 items-center gap-3">
          <div className="truncate font-mono text-xs">
            <span className="text-[#8B8B9A]">{folder}</span>
            <span className="font-bold text-[#F5F5F7]">{file}</span>
          </div>
          <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold tabular-nums">
            <span className="text-[#22C55E]">+{parsed.additions}</span>
            <span className="text-[#EF4444]">−{parsed.deletions}</span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* Unified | Split toggle */}
          <div className="flex items-center rounded-[6px] border border-[#23232E] bg-[#07070A] p-0.5 font-mono text-[10px]">
            <button
              type="button"
              onClick={() => setViewMode("unified")}
              className={[
                "rounded-[4px] px-2 py-0.5 transition-colors",
                viewMode === "unified"
                  ? "bg-[#15151C] text-[#F5F5F7]"
                  : "text-[#8B8B9A] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              Unified
            </button>
            <button
              type="button"
              onClick={() => setViewMode("split")}
              className={[
                "rounded-[4px] px-2 py-0.5 transition-colors",
                viewMode === "split"
                  ? "bg-[#15151C] text-[#F5F5F7]"
                  : "text-[#8B8B9A] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              Split
            </button>
          </div>

          <button
            type="button"
            onClick={() => {
              const allRejected: Record<string, HunkDecision> = {};
              parsed.hunks.forEach((h) => {
                allRejected[h.id] = "rejected";
              });
              setDecisions(allRejected);
              onRejectAll?.();
            }}
            className="rounded-[6px] border border-[#34344A] bg-transparent px-2.5 py-1 text-[11px] font-semibold text-[#F5F5F7] transition-colors hover:border-[#EF4444] hover:text-[#EF4444]"
          >
            Reject all
          </button>

          <button
            type="button"
            onClick={() => {
              const allAccepted: Record<string, HunkDecision> = {};
              parsed.hunks.forEach((h) => {
                allAccepted[h.id] = "accepted";
              });
              setDecisions(allAccepted);
              onAcceptAll?.();
            }}
            className="rounded-[6px] bg-[#E11D74] px-2.5 py-1 text-[11px] font-semibold text-[#F5F5F7] transition-colors hover:bg-[#FF2E8A]"
          >
            Accept all
          </button>
        </div>
      </div>

      {/* Hunks body */}
      <div className="flex-1 overflow-auto font-mono text-[12px] leading-[20px]">
        {error ? (
          <div className="m-3 rounded-[10px] border border-[#EF4444]/60 bg-[#EF4444]/10 p-3 font-sans text-xs text-[#F5F5F7]">
            {error}
          </div>
        ) : loading ? (
          <div className="p-4 font-sans text-xs text-[#8B8B9A]">Loading diff…</div>
        ) : parsed.hunks.length === 0 ? (
          <div className="p-4 font-sans text-xs text-[#5A5A68]">No changes in this diff.</div>
        ) : (
          parsed.hunks.map((hunk, hunkIdx) => {
          const decision = decisions[hunk.id] ?? "pending";
          const isFocused = hunkIdx === activeHunkIdx;
          const segments = segmentHunkLines(hunk.lines, hunk.id, expandedContext);

          return (
            <div
              key={hunk.id}
              onClick={() => setActiveHunkIdx(hunkIdx)}
              className={[
                "border-b border-[#23232E]",
                isFocused ? "ring-1 ring-inset ring-[#E11D74]/40" : "",
              ].join(" ")}
            >
              {/* Hunk header bar */}
              <div className="flex items-center justify-between gap-2 bg-[#15151C] px-3 py-1">
                <span className="truncate text-[11px] text-[#6366F1]">{hunk.header}</span>

                <div className="flex shrink-0 items-center gap-1.5">
                  {decision === "accepted" ? (
                    <>
                      <span className="inline-flex items-center gap-1 rounded-[4px] border border-[#22C55E]/40 bg-[#22C55E]/15 px-1.5 py-0.5 text-[10px] font-semibold text-[#22C55E]">
                        <Check className="h-3 w-3" />
                        Accepted
                      </span>
                      <button
                        type="button"
                        onClick={() => setHunkDecision(hunk.id, "pending")}
                        className="inline-flex items-center gap-1 rounded-[4px] border border-[#23232E] px-1.5 py-0.5 text-[10px] text-[#8B8B9A] hover:text-[#F5F5F7]"
                      >
                        <Undo2 className="h-3 w-3" />
                        Undo
                      </button>
                    </>
                  ) : decision === "rejected" ? (
                    <>
                      <span className="inline-flex items-center gap-1 rounded-[4px] border border-[#EF4444]/40 bg-[#EF4444]/15 px-1.5 py-0.5 text-[10px] font-semibold text-[#EF4444]">
                        <X className="h-3 w-3" />
                        Rejected
                      </span>
                      <button
                        type="button"
                        onClick={() => setHunkDecision(hunk.id, "pending")}
                        className="inline-flex items-center gap-1 rounded-[4px] border border-[#23232E] px-1.5 py-0.5 text-[10px] text-[#8B8B9A] hover:text-[#F5F5F7]"
                      >
                        <Undo2 className="h-3 w-3" />
                        Undo
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => setHunkDecision(hunk.id, "rejected")}
                        className="rounded-[4px] border border-[#23232E] bg-[#0E0E13] px-2 py-0.5 text-[10px] text-[#8B8B9A] transition-colors hover:border-[#EF4444] hover:text-[#EF4444]"
                      >
                        Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => setHunkDecision(hunk.id, "accepted")}
                        className="rounded-[4px] border border-[#E11D74]/60 bg-[rgba(225,29,116,0.14)] px-2 py-0.5 text-[10px] font-medium text-[#F5F5F7] transition-colors hover:bg-[#E11D74]"
                      >
                        Accept
                      </button>
                    </>
                  )}
                </div>
              </div>

              {viewMode === "unified" ? (
                <div>
                  {segments.map((seg, sIdx) => {
                    if (seg.kind === "collapsed") {
                      return (
                        <button
                          key={seg.key}
                          type="button"
                          onClick={() => expandContextKey(seg.key)}
                          className="flex w-full items-center justify-center border-y border-[#23232E]/60 bg-[#0E0E13] py-1 text-[11px] text-[#8B8B9A] transition-colors hover:bg-[#15151C] hover:text-[#F5F5F7]"
                        >
                          Show {seg.lines.length} unchanged lines
                        </button>
                      );
                    }
                    const l = seg.line;
                    const rowBg =
                      l.kind === "add"
                        ? "bg-[#22C55E]/10"
                        : l.kind === "remove"
                          ? "bg-[#EF4444]/10"
                          : "";
                    const sign = l.kind === "add" ? "+" : l.kind === "remove" ? "−" : " ";
                    const signColor =
                      l.kind === "add"
                        ? "text-[#22C55E]"
                        : l.kind === "remove"
                          ? "text-[#EF4444]"
                          : "text-[#5A5A68]";
                    return (
                      <div key={`u-${sIdx}`} className={`flex whitespace-pre ${rowBg}`}>
                        <span className="w-10 shrink-0 select-none pr-2 text-right tabular-nums text-[#5A5A68]">
                          {l.oldNo ?? ""}
                        </span>
                        <span className="w-10 shrink-0 select-none pr-2 text-right tabular-nums text-[#5A5A68]">
                          {l.newNo ?? ""}
                        </span>
                        <span className={`w-5 shrink-0 select-none text-center ${signColor}`}>
                          {sign}
                        </span>
                        <span className="min-w-0 flex-1 pr-3 text-[#F5F5F7]">
                          {renderTextWithHighlight(l)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="divide-y divide-[#23232E]/40">
                  {buildSplitPairs(hunk.lines).map((pair, pIdx) => (
                    <div key={`sp-${pIdx}`} className="grid grid-cols-2">
                      {/* Left (old) */}
                      <div
                        className={[
                          "flex min-w-0 whitespace-pre border-r border-[#23232E]",
                          pair.left?.kind === "remove" ? "bg-[#EF4444]/10" : "",
                        ].join(" ")}
                      >
                        <span className="w-9 shrink-0 select-none pr-2 text-right tabular-nums text-[#5A5A68]">
                          {pair.left?.oldNo ?? ""}
                        </span>
                        <span
                          className={`w-4 shrink-0 select-none text-center ${
                            pair.left?.kind === "remove" ? "text-[#EF4444]" : "text-[#5A5A68]"
                          }`}
                        >
                          {pair.left?.kind === "remove" ? "−" : " "}
                        </span>
                        <span className="min-w-0 flex-1 overflow-x-auto pr-2 text-[#F5F5F7]">
                          {pair.left ? renderTextWithHighlight(pair.left) : ""}
                        </span>
                      </div>

                      {/* Right (new) */}
                      <div
                        className={[
                          "flex min-w-0 whitespace-pre",
                          pair.right?.kind === "add" ? "bg-[#22C55E]/10" : "",
                        ].join(" ")}
                      >
                        <span className="w-9 shrink-0 select-none pr-2 text-right tabular-nums text-[#5A5A68]">
                          {pair.right?.newNo ?? ""}
                        </span>
                        <span
                          className={`w-4 shrink-0 select-none text-center ${
                            pair.right?.kind === "add" ? "text-[#22C55E]" : "text-[#5A5A68]"
                          }`}
                        >
                          {pair.right?.kind === "add" ? "+" : " "}
                        </span>
                        <span className="min-w-0 flex-1 overflow-x-auto pr-2 text-[#F5F5F7]">
                          {pair.right ? renderTextWithHighlight(pair.right) : ""}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })
        )}
      </div>

      {/* Tiny keyboard shortcut footer */}
      <div className="flex shrink-0 items-center justify-end gap-3 border-t border-[#23232E] bg-[#0E0E13] px-3 py-1 font-mono text-[10px] text-[#5A5A68]">
        <span>j/k hunk</span>
        <span>a accept</span>
        <span>r reject</span>
      </div>
    </div>
  );
}