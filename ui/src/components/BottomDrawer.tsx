import { FileSpreadsheet, FileText, Film, Presentation } from "lucide-react";
import { API_BASE } from "../hooks/useLoupeSocket";
import type { DrawerTab } from "../types";

interface BottomDrawerProps {
  tabs: DrawerTab[];
  activeId: string | null;
  onSelect: (id: string) => void;
}

function renderDiff(diff: string) {
  return diff.split("\n").map((line, idx) => {
    let cls = "text-zinc-300";
    let bg = "";
    if (line.startsWith("+") && !line.startsWith("+++")) {
      cls = "text-emerald-300";
      bg = "bg-emerald-500/10";
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      cls = "text-rose-300";
      bg = "bg-rose-500/10";
    } else if (line.startsWith("@@")) {
      cls = "text-sky-300";
      bg = "bg-sky-500/10";
    }
    return (
      <div key={idx} className={`whitespace-pre px-3 py-0.5 font-mono text-xs ${cls} ${bg}`}>
        {line || " "}
      </div>
    );
  });
}

function OfficePreview({ tab }: { tab: DrawerTab }) {
  const lower = (tab.path ?? tab.title).toLowerCase();
  const isPptx = lower.endsWith(".pptx");
  const isXlsx = lower.endsWith(".xlsx");
  const Icon = isPptx ? Presentation : isXlsx ? FileSpreadsheet : FileText;
  const label = isPptx ? "PowerPoint Deck" : isXlsx ? "Excel Workbook" : "Word Document";
  const accent = isPptx
    ? "text-orange-400 border-orange-400/30 bg-orange-500/10"
    : isXlsx
      ? "text-emerald-400 border-emerald-400/30 bg-emerald-500/10"
      : "text-sky-400 border-sky-400/30 bg-sky-500/10";

  return (
    <div className="flex h-full items-center gap-5 px-6">
      <div className={`flex h-16 w-16 items-center justify-center rounded-xl border ${accent}`}>
        <Icon className="h-8 w-8" />
      </div>
      <div>
        <div className="text-xs uppercase tracking-wider text-zinc-400">{label}</div>
        <div className="mt-0.5 text-base font-semibold text-zinc-100">{tab.title}</div>
        {tab.path && <div className="mt-1 font-mono text-xs text-zinc-500">{tab.path}</div>}
        <p className="mt-2 text-xs text-violet-300">Say &ldquo;open it&rdquo; to launch natively.</p>
      </div>
    </div>
  );
}

export function BottomDrawer({ tabs, activeId, onSelect }: BottomDrawerProps) {
  const activeTab = tabs.find((t) => t.id === activeId) ?? tabs[0] ?? null;

  return (
    <section className="flex h-52 shrink-0 flex-col border-t border-white/[0.08] bg-[#0c0d11]">
      <div className="flex items-center gap-1 overflow-x-auto border-b border-white/[0.07] px-2 py-1.5">
        {tabs.length === 0 ? (
          <span className="px-2 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
            Preview Drawer — diffs, office outputs &amp; clips
          </span>
        ) : (
          tabs.map((tab) => {
            const isActive = activeTab?.id === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelect(tab.id)}
                className={[
                  "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs whitespace-nowrap transition-colors",
                  isActive
                    ? "bg-white/[0.1] text-white"
                    : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-200",
                ].join(" ")}
              >
                {tab.kind === "video" && <Film className="h-3 w-3 text-amber-400" />}
                {tab.title}
              </button>
            );
          })
        )}
      </div>

      <div className="flex-1 overflow-auto">
        {!activeTab && (
          <div className="flex h-full items-center justify-center text-xs text-zinc-500">
            Click a file on the left or wait for Loupe to show a diff, document, or video clip.
          </div>
        )}

        {activeTab?.kind === "diff" && activeTab.diff && (
          <div className="py-2">{renderDiff(activeTab.diff)}</div>
        )}

        {activeTab?.kind === "file" && (
          <pre className="p-3 font-mono text-xs leading-relaxed text-zinc-300">
            {activeTab.content ?? ""}
          </pre>
        )}

        {activeTab?.kind === "office" && <OfficePreview tab={activeTab} />}

        {activeTab?.kind === "video" && (
          <div className="flex h-full items-center gap-4 px-5 py-3">
            <video
              controls
              className="h-full max-h-36 rounded-lg border border-white/10 bg-black"
              src={
                activeTab.path
                  ? `${API_BASE}/raw?path=${encodeURIComponent(activeTab.path)}`
                  : undefined
              }
            />
            <div>
              <div className="text-xs uppercase tracking-wider text-amber-400">Video Clip</div>
              <div className="mt-1 text-sm font-medium text-zinc-100">{activeTab.title}</div>
              {activeTab.path && (
                <div className="mt-1 font-mono text-[11px] text-zinc-500">{activeTab.path}</div>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
