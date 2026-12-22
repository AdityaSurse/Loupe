import { FileSpreadsheet, FileText, Film, Presentation, X } from "lucide-react";
import { API_BASE } from "../hooks/useLoupeSocket";
import type { DrawerTab } from "../types";
import { DiffViewer } from "./DiffViewer";

interface BottomDrawerProps {
  tabs: DrawerTab[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onClose?: () => void;
  onAcceptAll?: () => void;
  onRejectAll?: () => void;
}

function OfficePreview({ tab }: { tab: DrawerTab }) {
  const lower = (tab.path ?? tab.title).toLowerCase();
  const isPptx = lower.endsWith(".pptx");
  const isXlsx = lower.endsWith(".xlsx");
  const Icon = isPptx ? Presentation : isXlsx ? FileSpreadsheet : FileText;
  const label = isPptx ? "PowerPoint Deck" : isXlsx ? "Excel Workbook" : "Word Document";
  const color = isPptx ? "#F59E0B" : isXlsx ? "#22C55E" : "#6366F1";

  return (
    <div className="flex h-full items-center gap-4 px-5">
      <div
        className="flex h-12 w-12 items-center justify-center rounded-[10px] border bg-[#15151C]"
        style={{ borderColor: color, color }}
      >
        <Icon className="h-6 w-6" />
      </div>
      <div>
        <div className="font-mono text-[10px] uppercase tracking-wider text-[#8B8B9A]">
          {label}
        </div>
        <div
          className="text-sm font-bold text-[#F5F5F7]"
          style={{ fontFamily: "var(--font-display)" }}
        >
          {tab.title}
        </div>
        {tab.path && <div className="font-mono text-[11px] text-[#5A5A68]">{tab.path}</div>}
      </div>
    </div>
  );
}

export function BottomDrawer({
  tabs,
  activeId,
  onSelect,
  onClose,
  onAcceptAll,
  onRejectAll,
}: BottomDrawerProps) {
  if (tabs.length === 0) return null;
  const activeTab = tabs.find((t) => t.id === activeId) ?? tabs[0];
  const isDiff = activeTab.kind === "diff" && Boolean(activeTab.diff);

  return (
    <div
      className={[
        "absolute right-0 bottom-0 left-0 z-20 flex flex-col border-t border-[#34344A] bg-[#0E0E13]",
        isDiff ? "h-80" : "h-56",
      ].join(" ")}
    >
      <div className="flex h-9 shrink-0 items-center gap-1 overflow-x-auto border-b border-[#23232E] px-2">
        {tabs.map((tab) => {
          const isActive = activeTab.id === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelect(tab.id)}
              className={[
                "flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 font-mono text-[11px] whitespace-nowrap transition-colors",
                isActive
                  ? "border-[#34344A] bg-[#15151C] text-[#F5F5F7]"
                  : "border-transparent text-[#8B8B9A] hover:bg-[#15151C] hover:text-[#F5F5F7]",
              ].join(" ")}
            >
              {tab.kind === "video" && <Film className="h-3 w-3 text-[#F59E0B]" />}
              {tab.title}
            </button>
          );
        })}
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="ml-auto rounded-[6px] p-1 text-[#8B8B9A] hover:bg-[#15151C] hover:text-[#F5F5F7]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-auto bg-[#07070A]">
        {isDiff && activeTab.diff && (
          <DiffViewer
            diff={activeTab.diff}
            filePath={activeTab.path}
            onAcceptAll={onAcceptAll}
            onRejectAll={onRejectAll}
          />
        )}

        {activeTab.kind === "file" && (
          <pre className="p-3 font-mono text-xs leading-relaxed text-[#F5F5F7]">
            {activeTab.content ?? ""}
          </pre>
        )}

        {activeTab.kind === "office" && <OfficePreview tab={activeTab} />}

        {activeTab.kind === "video" && (
          <div className="flex h-full items-center gap-4 px-5 py-3">
            <video
              controls
              className="h-full max-h-40 rounded-[6px] border border-[#23232E] bg-black"
              src={
                activeTab.path
                  ? `${API_BASE}/raw?path=${encodeURIComponent(activeTab.path)}`
                  : undefined
              }
            />
            <div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-[#F59E0B]">
                Video Clip
              </div>
              <div
                className="mt-0.5 text-sm font-bold text-[#F5F5F7]"
                style={{ fontFamily: "var(--font-display)" }}
              >
                {activeTab.title}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
