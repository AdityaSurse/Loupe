import { useEffect, useState, type CSSProperties, type FormEvent } from "react";
import {
  Command,
  Mic,
  MicOff,
  PanelLeft,
  PanelRight,
  Send,
  WifiOff,
} from "lucide-react";
import { BottomDrawer } from "./components/BottomDrawer";
import { ConfirmCard } from "./components/ConfirmCard";
import { FileTree } from "./components/FileTree";
import { SilkBackground } from "./components/SilkBackground";
import { TaskPanel } from "./components/TaskPanel";
import { TranscriptStream } from "./components/TranscriptStream";
import { VoiceOrb } from "./components/VoiceOrb";
import { useLoupeSocket } from "./hooks/useLoupeSocket";

export function App() {
  const loupe = useLoupeSocket();
  const [draft, setDraft] = useState("");
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [compactTab, setCompactTab] = useState<"chat" | "tools">("chat");
  const [drawerOpen, setDrawerOpen] = useState(true);
  const [paletteOpen, setPaletteOpen] = useState(false);

  // ⌘B toggles left file tree, ⌘J toggles right tool timeline, ⌘K toggles command palette hook.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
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
  }, []);

  // Re-open diff drawer automatically whenever a new drawer tab arrives.
  useEffect(() => {
    if (loupe.activeDrawerId) {
      setDrawerOpen(true);
    }
  }, [loupe.activeDrawerId]);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned) return;
    loupe.sendMessage(cleaned);
    setDraft("");
  };

  const isVoice = loupe.mode === "voice";
  const workbenchStyle = {
    "--left-w": leftOpen ? "280px" : "0px",
    "--right-w": rightOpen ? "360px" : "0px",
  } as CSSProperties;

  return (
    <>
      <SilkBackground orbState={loupe.orbState} />

      <div className="loupe-shell">
        {/* Top bar — fixed 56px, solid surface, crisp 1px border */}
        <header className="flex h-[56px] items-center justify-between border-b border-[#23232E] bg-[#0E0E13] px-4">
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
          <aside className="loupe-left-panel min-h-0 overflow-hidden border-r border-[#23232E]">
            {leftOpen && (
              <FileTree
                workspace={loupe.workspace}
                rootEntries={loupe.rootEntries}
                touchedFiles={loupe.touchedFiles}
                loadDirectory={loupe.loadDirectory}
                onSelectFile={(entry) => void loupe.openFile(entry)}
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
                <TaskPanel tasks={loupe.tasks} />
              </div>
            ) : (
              <>
                <VoiceOrb
                  state={loupe.orbState}
                  micLevel={loupe.micLevel}
                  ttsLevel={loupe.ttsLevel}
                  activeTool={loupe.activeTool}
                  onToggleVoice={loupe.toggleMic}
                />
                <TranscriptStream lines={loupe.transcripts} partial={loupe.partialTranscript} />

                {/* Pinned composer (16px radius, solid surface, sharp 1px border) */}
                <form
                  onSubmit={handleSubmit}
                  className="mx-auto flex w-full max-w-3xl shrink-0 items-center gap-2 px-6 pt-2 pb-5"
                >
                  <div className="flex h-12 flex-1 items-center gap-2 rounded-[16px] border border-[#23232E] bg-[#0E0E13] px-2 transition-colors focus-within:border-[#34344A]">
                    <button
                      type="button"
                      onClick={loupe.toggleMic}
                      aria-label={isVoice ? "Turn server mic off" : "Turn server mic on"}
                      title={
                        isVoice
                          ? "Stop Python server mic (switch to Typing)"
                          : "Start Python server mic (switch to Voice)"
                      }
                      className={[
                        "flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] border transition-colors",
                        isVoice
                          ? "border-[#E11D74] bg-[rgba(225,29,116,0.14)] text-[#E11D74] hover:bg-[#E11D74] hover:text-[#F5F5F7]"
                          : "border-[#23232E] bg-[#15151C] text-[#8B8B9A] hover:border-[#34344A] hover:text-[#F5F5F7]",
                      ].join(" ")}
                    >
                      {isVoice ? <Mic className="h-4 w-4" /> : <MicOff className="h-4 w-4" />}
                    </button>

                    <input
                      type="text"
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      placeholder={
                        isVoice
                          ? "Voice active — or type to the same session…"
                          : "Message Loupe…"
                      }
                      className="h-full flex-1 bg-transparent text-sm text-[#F5F5F7] placeholder-[#5A5A68] outline-none"
                    />

                    <button
                      type="submit"
                      disabled={!draft.trim()}
                      className="flex h-8 items-center gap-1.5 rounded-[6px] bg-[#E11D74] px-3 text-xs font-semibold text-[#F5F5F7] transition-colors hover:bg-[#FF2E8A] disabled:cursor-not-allowed disabled:opacity-35"
                    >
                      <Send className="h-3.5 w-3.5" />
                      <span>Send</span>
                    </button>
                  </div>
                </form>

                {/* Bottom drawer slides up over the centre column */}
                {drawerOpen && (
                  <BottomDrawer
                    tabs={loupe.drawerTabs}
                    activeId={loupe.activeDrawerId}
                    onSelect={loupe.setActiveDrawerId}
                    onClose={() => setDrawerOpen(false)}
                  />
                )}
              </>
            )}
          </section>

          {/* Right panel: 360px Tool Timeline */}
          <aside className="loupe-right-panel min-h-0 overflow-hidden border-l border-[#23232E]">
            {rightOpen && <TaskPanel tasks={loupe.tasks} />}
          </aside>
        </main>
      </div>

      {/* Lightweight ⌘K palette stub (full palette arrives in a later phase) */}
      {paletteOpen && (
        <div
          className="fixed inset-0 z-40 flex items-start justify-center bg-black/70 pt-24"
          onClick={() => setPaletteOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-[10px] border border-[#34344A] bg-[#15151C] p-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#23232E] pb-2">
              <span
                className="text-xs font-bold uppercase tracking-wider text-[#F5F5F7]"
                style={{ fontFamily: "var(--font-display)" }}
              >
                Quick Actions
              </span>
              <span className="font-mono text-[10px] text-[#5A5A68]">Esc / ⌘K</span>
            </div>
            <div className="mt-2 space-y-1">
              <button
                type="button"
                onClick={() => {
                  loupe.setMode(isVoice ? "typing" : "voice");
                  setPaletteOpen(false);
                }}
                className="flex w-full items-center justify-between rounded-[6px] px-3 py-2 text-left text-xs text-[#F5F5F7] hover:bg-[#0E0E13]"
              >
                <span>Switch to {isVoice ? "Typing" : "Voice"} mode</span>
                <span className="font-mono text-[10px] text-[#8B8B9A]">mode</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setLeftOpen((p) => !p);
                  setPaletteOpen(false);
                }}
                className="flex w-full items-center justify-between rounded-[6px] px-3 py-2 text-left text-xs text-[#F5F5F7] hover:bg-[#0E0E13]"
              >
                <span>Toggle file tree</span>
                <span className="font-mono text-[10px] text-[#8B8B9A]">⌘B</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setRightOpen((p) => !p);
                  setPaletteOpen(false);
                }}
                className="flex w-full items-center justify-between rounded-[6px] px-3 py-2 text-left text-xs text-[#F5F5F7] hover:bg-[#0E0E13]"
              >
                <span>Toggle tool timeline</span>
                <span className="font-mono text-[10px] text-[#8B8B9A]">⌘J</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {loupe.confirmPrompt && (
        <ConfirmCard
          prompt={loupe.confirmPrompt}
          onConfirm={() => loupe.sendConfirm(true)}
          onCancel={() => loupe.sendConfirm(false)}
        />
      )}
    </>
  );
}

export default App;
