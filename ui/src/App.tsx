import { useEffect, useMemo, useState, type CSSProperties } from "react";
import {
  Command,
  PanelLeft,
  PanelRight,
  WifiOff,
} from "lucide-react";
import { BottomDrawer } from "./components/BottomDrawer";
import { CommandPalette } from "./components/CommandPalette";
import { Composer } from "./components/Composer";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { FileTree } from "./components/FileTree";
import { SilkBackground } from "./components/SilkBackground";
import { ToolTimeline } from "./components/ToolTimeline";
import { Transcript } from "./components/Transcript";
import { VoiceOrb } from "./components/VoiceOrb";
import { useLoupeSocket } from "./hooks/useLoupeSocket";

export function App() {
  const loupe = useLoupeSocket();
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [compactTab, setCompactTab] = useState<"chat" | "tools">("chat");
  const [drawerOpen, setDrawerOpen] = useState(true);
  const [paletteOpen, setPaletteOpen] = useState(false);

  // ⌘B toggles left file tree, ⌘J toggles right tool timeline, ⌘K toggles command palette, Esc closes palette.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && paletteOpen) {
        event.preventDefault();
        setPaletteOpen(false);
        return;
      }
      if (!(event.metaKey || event.ctrlKey)) return;
      const key = event.key.toLowerCase();
      if (key === "b") {
        event.preventDefault();
        setLeftOpen((prev) => !prev);
      } else if (key === "j") {
        event.preventDefault();
        setRightOpen((prev) => !prev);
      } else if (key === "k") {
        event.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen]);

  // Re-open diff drawer automatically whenever a new drawer tab arrives.
  useEffect(() => {
    if (loupe.activeDrawerId) {
      setDrawerOpen(true);
    }
  }, [loupe.activeDrawerId]);

  const isVoice = loupe.mode === "voice";
  const recentPrompts = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (let i = loupe.transcripts.length - 1; i >= 0 && out.length < 6; i--) {
      const m = loupe.transcripts[i];
      if (m.speaker === "user" && !seen.has(m.text)) {
        seen.add(m.text);
        out.push(m.text);
      }
    }
    return out;
  }, [loupe.transcripts]);
  const workbenchStyle = {
    "--left-w": leftOpen ? "280px" : "0px",
    "--right-w": rightOpen ? "360px" : "0px",
  } as CSSProperties;

  return (
    <>
      <SilkBackground orbState={loupe.orbState} />

      <div className="loupe-shell">
        {/* Top bar — fixed 56px, solid surface, crisp 1px border */}
        <header className="flex h-[56px] min-w-0 items-center justify-between gap-2 border-b border-[#23232E] bg-[#0E0E13] px-3 sm:px-4">
          {/* Left: sidebar toggle + magenta square logo + Space Grotesk wordmark */}
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setLeftOpen((prev) => !prev)}
              aria-label="Toggle file tree"
              title="Toggle file tree (⌘B)"
              className="rounded-[6px] border border-[#23232E] bg-[#15151C] p-1.5 text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
            >
              <PanelLeft className="h-4 w-4" />
            </button>
            <span className="h-3.5 w-3.5 shrink-0 rounded-[3px] bg-[#E11D74]" />
            <span
              className="text-lg font-bold tracking-tight text-[#F5F5F7]"
              style={{ fontFamily: "var(--font-display)" }}
            >
              loupe
            </span>
          </div>

          {/* Centre: segmented control Typing | Voice */}
          <div
            role="tablist"
            aria-label="Input mode"
            className="flex items-center rounded-[6px] border border-[#23232E] bg-[#07070A] p-0.5"
          >
            <button
              type="button"
              role="tab"
              aria-selected={!isVoice}
              onClick={() => loupe.setMode("typing")}
              className={[
                "rounded-[4px] px-3.5 py-1 text-xs font-semibold transition-colors",
                !isVoice
                  ? "bg-[#15151C] text-[#F5F5F7]"
                  : "text-[#8B8B9A] hover:text-[#F5F5F7]",
              ].join(" ")}
              style={{ fontFamily: "var(--font-display)" }}
            >
              Typing
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={isVoice}
              onClick={() => loupe.setMode("voice")}
              className={[
                "rounded-[4px] px-3.5 py-1 text-xs font-semibold transition-colors",
                isVoice
                  ? "bg-[#E11D74] text-[#F5F5F7]"
                  : "text-[#8B8B9A] hover:text-[#F5F5F7]",
              ].join(" ")}
              style={{ fontFamily: "var(--font-display)" }}
            >
              Voice
            </button>
          </div>

          {/* Right: connection dot + model chip + ⌘K + right panel toggle */}
          <div className="flex items-center gap-2">
            <span
              className="flex items-center gap-1.5 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2.5 py-1 font-mono text-[11px] text-[#8B8B9A]"
              title={loupe.connected ? "Connected to 127.0.0.1:7420" : "Disconnected"}
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: loupe.connected ? "#22C55E" : "#EF4444" }}
              />
              <span className="hidden max-w-[160px] truncate text-[#F5F5F7] sm:inline">
                {loupe.modelName}
              </span>
            </span>

            <button
              type="button"
              onClick={() => setPaletteOpen((prev) => !prev)}
              title="Command palette (⌘K)"
              className="flex items-center gap-1 rounded-[6px] border border-[#23232E] bg-[#15151C] px-2.5 py-1 font-mono text-[11px] font-medium text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
            >
              <Command className="h-3 w-3" />
              <span>K</span>
            </button>

            <button
              type="button"
              onClick={() => setRightOpen((prev) => !prev)}
              aria-label="Toggle tool timeline"
              title="Toggle tool timeline (⌘J)"
              className="rounded-[6px] border border-[#23232E] bg-[#15151C] p-1.5 text-[#8B8B9A] transition-colors hover:border-[#34344A] hover:text-[#F5F5F7]"
            >
              <PanelRight className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Red Disconnected bar under top bar while WebSocket is down */}
        <div className="min-h-0">
          {!loupe.connected && (
            <div className="flex h-8 items-center justify-center gap-2 border-b border-[#EF4444]/40 bg-[#EF4444] px-4 text-xs font-semibold text-[#07070A]">
              <WifiOff className="h-3.5 w-3.5" />
              <span>Disconnected — reconnecting…</span>
            </div>
          )}
        </div>

        {/* 3-column workbench grid */}
        <main className="loupe-workbench" style={workbenchStyle}>
          {/* Left sidebar: 280px File Tree */}
          <aside
            className={[
              "loupe-left-panel min-h-0 overflow-hidden",
              leftOpen ? "border-r border-[#23232E]" : "",
            ].join(" ")}
          >
            {leftOpen && (
              <FileTree
                workspace={loupe.workspace}
                rootEntries={loupe.rootEntries}
                touchedFiles={loupe.touchedFiles}
                gitStatus={loupe.gitStatus}
                loading={loupe.filesLoading}
                error={loupe.filesError}
                onRetry={() => void loupe.refreshTree()}
                loadDirectory={loupe.loadDirectory}
                onSelectFile={(entry, preferDiff) => void loupe.openFile(entry, preferDiff)}
              />
            )}
          </aside>

          {/* Centre column: orb + transcript + pinned composer + slide-up diff drawer */}
          <section className="relative flex min-h-0 min-w-0 flex-col overflow-hidden">
            {/* Compact <1100px switcher between Chat and Tools */}
            <div className="loupe-compact-tabs hidden shrink-0 border-b border-[#23232E] bg-[#0E0E13] px-3 py-1.5 gap-1">
              <button
                type="button"
                onClick={() => setCompactTab("chat")}
                className={[
                  "rounded-[6px] border px-3 py-1 text-xs font-semibold",
                  compactTab === "chat"
                    ? "border-[#34344A] bg-[#15151C] text-[#F5F5F7]"
                    : "border-transparent text-[#8B8B9A]",
                ].join(" ")}
              >
                Chat
              </button>
              <button
                type="button"
                onClick={() => setCompactTab("tools")}
                className={[
                  "rounded-[6px] border px-3 py-1 text-xs font-semibold",
                  compactTab === "tools"
                    ? "border-[#34344A] bg-[#15151C] text-[#F5F5F7]"
                    : "border-transparent text-[#8B8B9A]",
                ].join(" ")}
              >
                Tools ({loupe.tasks.length})
              </button>
            </div>

            {compactTab === "tools" ? (
              <div className="min-h-0 flex-1 overflow-hidden">
                <ToolTimeline
                  tasks={loupe.tasks}
                  isLoading={loupe.orbState === "thinking" || loupe.orbState === "acting"}
                />
              </div>
            ) : (
              <>
                <VoiceOrb
                  state={loupe.orbState}
                  micLevel={loupe.micLevel}
                  ttsLevel={loupe.ttsLevel}
                  activeTool={loupe.activeTool}
                  compact={loupe.transcripts.length > 0}
                  onToggleVoice={loupe.toggleMic}
                />
                <Transcript
                  messages={loupe.transcripts}
                  isLoading={loupe.orbState === "thinking" || loupe.orbState === "acting"}
                  defaultModel={loupe.modelName}
                  onSelectSuggestion={loupe.sendMessage}
                  onRetry={loupe.sendMessage}
                  onReadAloud={loupe.readAloud}
                />

                <Composer
                  mode={loupe.mode}
                  orbState={loupe.orbState}
                  partialTranscript={loupe.partialTranscript}
                  modelName={loupe.modelName}
                  availableModels={loupe.availableModels}
                  rootEntries={loupe.rootEntries}
                  loadDirectory={loupe.loadDirectory}
                  onSend={loupe.sendMessage}
                  onCancel={loupe.sendCancel}
                  onToggleMic={loupe.toggleMic}
                  onSetMode={loupe.setMode}
                  onSelectModel={loupe.setModel}
                  onClear={loupe.clearTranscripts}
                />

                {/* Bottom drawer slides up over the centre column */}
                {drawerOpen && (
                  <BottomDrawer
                    tabs={loupe.drawerTabs}
                    activeId={loupe.activeDrawerId}
                    onSelect={loupe.setActiveDrawerId}
                    onClose={() => setDrawerOpen(false)}
                    onAcceptAll={() => loupe.sendConfirm(true)}
                    onRejectAll={() => loupe.sendConfirm(false)}
                  />
                )}
              </>
            )}
          </section>

          {/* Right panel: 360px Tool Timeline */}
          <aside
            className={[
              "loupe-right-panel min-h-0 overflow-hidden",
              rightOpen ? "border-l border-[#23232E]" : "",
            ].join(" ")}
          >
            {rightOpen && (
              <ToolTimeline
                tasks={loupe.tasks}
                isLoading={loupe.orbState === "thinking" || loupe.orbState === "acting"}
                onCollapse={() => setRightOpen(false)}
              />
            )}
          </aside>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        rootEntries={loupe.rootEntries}
        loadDirectory={loupe.loadDirectory}
        recentPrompts={recentPrompts}
        onSetMode={loupe.setMode}
        onOpenBrowser={() => window.open("http://127.0.0.1:7420", "_blank", "noopener,noreferrer")}
        onClear={loupe.clearTranscripts}
        onSendCommand={loupe.sendMessage}
        onOpenFile={(entry) => void loupe.openFile(entry)}
      />

      <ConfirmDialog
        prompt={loupe.confirmPrompt}
        voiceConfirmedToken={loupe.voiceConfirmedToken}
        onConfirm={() => loupe.sendConfirm(true)}
        onCancel={() => loupe.sendConfirm(false)}
      />
    </>
  );
}

export default App;
