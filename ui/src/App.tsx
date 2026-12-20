import { BottomDrawer } from "./components/BottomDrawer";
import { ConfirmCard } from "./components/ConfirmCard";
import { FileTree } from "./components/FileTree";
import { TaskPanel } from "./components/TaskPanel";
import { TranscriptStream } from "./components/TranscriptStream";
import { VoiceOrb } from "./components/VoiceOrb";
import { useLoupeSocket } from "./hooks/useLoupeSocket";

export function App() {
  const loupe = useLoupeSocket();

  return (
    <div className="flex h-screen w-screen flex-col bg-[#09090b] text-zinc-100">
      {/* Minimal top status bar — voice-first, zero text inputs */}
      <header className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.07] bg-[#0c0d11] px-4">
        <div className="flex items-center gap-2.5">
          <span className="h-2.5 w-2.5 rounded-full bg-violet-400 shadow-[0_0_10px_#a78bfa]" />
          <span className="text-sm font-semibold tracking-tight text-white">Loupe</span>
          <span className="text-xs text-zinc-500">voice-first agent</span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span
            className={`h-2 w-2 rounded-full ${
              loupe.connected
                ? "bg-emerald-400 shadow-[0_0_8px_#34d399]"
                : "bg-rose-400 animate-pulse"
            }`}
          />
          <span className="font-mono text-[11px] text-zinc-400">
            {loupe.connected ? "127.0.0.1:7420" : "reconnecting…"}
          </span>
        </div>
      </header>

      {/* Main 3-column workbench */}
      <main className="flex min-h-0 flex-1 overflow-hidden">
        <FileTree
          workspace={loupe.workspace}
          rootEntries={loupe.rootEntries}
          touchedFiles={loupe.touchedFiles}
          loadDirectory={loupe.loadDirectory}
          onSelectFile={(entry) => void loupe.openFile(entry)}
        />

        <section className="relative flex min-w-0 flex-1 flex-col items-center justify-between overflow-hidden bg-[radial-gradient(ellipse_at_top,rgba(124,58,237,0.10),transparent_55%)] pt-10">
          <VoiceOrb state={loupe.voiceState} micDbfs={loupe.micDbfs} />
          <TranscriptStream lines={loupe.transcripts} partial={loupe.partialTranscript} />
        </section>

        <TaskPanel tasks={loupe.tasks} />
      </main>

      {/* Collapsible-style preview & diff drawer */}
      <BottomDrawer
        tabs={loupe.drawerTabs}
        activeId={loupe.activeDrawerId}
        onSelect={loupe.setActiveDrawerId}
      />

      {loupe.confirmPrompt && <ConfirmCard prompt={loupe.confirmPrompt} />}
    </div>
  );
}

export default App;
