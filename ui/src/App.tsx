import { useState, type FormEvent } from "react";
import { Mic, MicOff, Send, WifiOff } from "lucide-react";
import { BottomDrawer } from "./components/BottomDrawer";
import { ConfirmCard } from "./components/ConfirmCard";
import { FileTree } from "./components/FileTree";
import { TaskPanel } from "./components/TaskPanel";
import { TranscriptStream } from "./components/TranscriptStream";
import { VoiceOrb } from "./components/VoiceOrb";
import { useLoupeSocket } from "./hooks/useLoupeSocket";

export function App() {
  const loupe = useLoupeSocket();
  const [draft, setDraft] = useState("");

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned) return;
    loupe.sendMessage(cleaned);
    setDraft("");
  };

  const isVoice = loupe.mode === "voice";

  return (
    <div className="flex h-screen w-screen flex-col bg-[#09090b] text-zinc-100">
      {/* Red Disconnected bar while WebSocket is down */}
      {!loupe.connected && (
        <div className="flex h-8 shrink-0 items-center justify-center gap-2 bg-rose-600/90 px-4 text-xs font-semibold text-white">
          <WifiOff className="h-3.5 w-3.5" />
          <span>Disconnected — reconnecting to Loupe server…</span>
        </div>
      )}

      {/* Top status bar with Mode pill */}
      <header className="flex h-11 shrink-0 items-center justify-between border-b border-white/[0.07] bg-[#0c0d11] px-4">
        <div className="flex items-center gap-2.5">
          <span className="h-2.5 w-2.5 rounded-full bg-violet-400 shadow-[0_0_10px_#a78bfa]" />
          <span className="text-sm font-semibold tracking-tight text-white">Loupe</span>
          <button
            type="button"
            onClick={loupe.toggleMic}
            title="Switch between Typing and Voice mode"
            className={[
              "ml-2 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors",
              isVoice
                ? "border-violet-400/50 bg-violet-500/20 text-violet-200"
                : "border-white/15 bg-white/[0.05] text-zinc-200 hover:bg-white/[0.1]",
            ].join(" ")}
          >
            {isVoice ? "Voice" : "Typing"}
          </button>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span
            className={`h-2 w-2 rounded-full ${
              loupe.connected
                ? "bg-emerald-400 shadow-[0_0_8px_#34d399]"
                : "animate-pulse bg-rose-400"
            }`}
          />
          <span className="font-mono text-[11px] text-zinc-400">
            {loupe.connected ? "127.0.0.1:7420" : "disconnected"}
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

        <section className="relative flex min-w-0 flex-1 flex-col items-center justify-between overflow-hidden bg-[radial-gradient(ellipse_at_top,rgba(124,58,237,0.10),transparent_55%)] pt-8">
          <VoiceOrb state={loupe.voiceState} micDbfs={loupe.micDbfs} />
          <TranscriptStream lines={loupe.transcripts} partial={loupe.partialTranscript} />

          {/* Bottom chat composer + server-side mic toggle (never uses browser mic) */}
          <form
            onSubmit={handleSubmit}
            className="mx-auto flex w-full max-w-2xl items-center gap-2 px-6 pb-4"
          >
            <button
              type="button"
              onClick={loupe.toggleMic}
              aria-label={isVoice ? "Turn server microphone off" : "Turn server microphone on"}
              title={
                isVoice
                  ? "Stop Python server mic (switch to Typing)"
                  : "Start Python server mic (switch to Voice)"
              }
              className={[
                "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition-colors",
                isVoice
                  ? "border-violet-400/60 bg-violet-500/25 text-violet-200 hover:bg-violet-500/35"
                  : "border-white/10 bg-white/[0.04] text-zinc-300 hover:bg-white/[0.08]",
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
                  ? "Voice active — or type a message for the same session…"
                  : "Message Loupe…"
              }
              className="h-10 flex-1 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 text-sm text-zinc-100 placeholder-zinc-500 outline-none transition-colors focus:border-violet-400/60 focus:bg-white/[0.06]"
            />

            <button
              type="submit"
              disabled={!draft.trim()}
              className="flex h-10 items-center gap-1.5 rounded-xl border border-violet-400/40 bg-violet-600 px-4 text-sm font-medium text-white transition-colors hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
              <span>Send</span>
            </button>
          </form>
        </section>

        <TaskPanel tasks={loupe.tasks} />
      </main>

      {/* Preview & diff drawer */}
      <BottomDrawer
        tabs={loupe.drawerTabs}
        activeId={loupe.activeDrawerId}
        onSelect={loupe.setActiveDrawerId}
      />

      {loupe.confirmPrompt && (
        <ConfirmCard
          prompt={loupe.confirmPrompt}
          onConfirm={() => loupe.sendConfirm(true)}
          onCancel={() => loupe.sendConfirm(false)}
        />
      )}
    </div>
  );
}

export default App;
