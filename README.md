<div align="center">

# Loupe

**A voice-first, dual-mode AI agent that listens, types, plans, operates your files, documents, shell, screen, and video — and answers in the terminal, browser, or out loud.**

*Successor to **Lathe** — now with a global `loupe` REPL, `/type` and `/voice` modes in one session, and a local browser UI at `http://127.0.0.1:7420`.*

<p>
  <img src="https://img.shields.io/badge/Version-1.2.0-E11D74?style=for-the-badge" alt="Version 1.2.0" />
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/badge/License-MIT-10B981?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Platform-macOS-111827?style=for-the-badge&logo=apple&logoColor=white" alt="macOS" />
</p>

<p>
  <a href="#whats-new-in-v11">v1.1</a> •
  <a href="#install">Install</a> •
  <a href="#what-loupe-does">What Loupe Does</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#web-ui-v12-redesign">Web UI</a> •
  <a href="#commands">Commands</a> •
  <a href="#troubleshooting">Troubleshooting</a> •
  <a href="#safety">Safety</a>
</p>

</div>

---

## What's New in v1.1

> **Phase 18 — Documentation Spec (`v1.1.0`)**  
> This section documents the upcoming `v1.1.0` experience. No code changes are part of Phase 18.

Loupe `v1.1` brings the ergonomics of **Lathe** straight into Loupe so you can launch it anywhere and switch effortlessly between keyboard and voice:

- **Global `loupe` command** — run `loupe` inside any folder to print the ASCII logo banner, available models list, project/git status, and drop straight into the `loupe>` REPL.
- **One session, two input modes** — **typing mode** (keyboard chat at `loupe>`) and **voice mode** (wake word + speech) share the exact same conversation and tools. Switch instantly with `/type` and `/voice`.
- **Two synchronized interfaces** — the **terminal REPL** and the **local browser UI at `http://127.0.0.1:7420`** (replacing the Tauri desktop app) stay live in sync over the EventBus and WebSocket.

```text
  ██╗      ██████╗ ██╗   ██╗██████╗ ███████╗
  ██║     ██╔═══██╗██║   ██║██╔══██╗██╔════╝
  ██║     ██║   ██║██║   ██║██████╔╝█████╗
  ██║     ██║   ██║██║   ██║██╔═══╝ ██╔══╝
  ███████╗╚██████╔╝╚██████╔╝██║     ███████╗
  ╚══════╝ ╚═════╝  ╚═════╝ ╚═╝     ╚══════╝
  v1.1.0 • models: qwen2.5-coder:7b (ollama), qwen2.5vl:7b, small.en
  project: ~/Documents/lathe (git: main) • mode: typing • ui: http://127.0.0.1:7420

loupe>
```

---

<div align="center">
  <!-- Replace docs/assets/loupe-demo.gif with a recorded demo once captured -->
  <p><em><strong>Demo Preview Placeholder</strong> — drop a recorded screen capture at <code>docs/assets/loupe-demo.gif</code> to showcase the voice orb, live transcript, diff confirm card, and Office/video previews.</em></p>
</div>

---

## Install

### System Prerequisites (macOS)

```bash
brew install ffmpeg portaudio ripgrep
```

Install [Ollama](https://ollama.com) if running fully local LLMs/VLMs.

### From PyPI

```bash
pip install loupe-agent                      # core voice + agent + file/shell/git tools
pip install "loupe-agent[office]"            # + python-pptx, openpyxl, python-docx
pip install "loupe-agent[vision]"            # + mss, Pillow, ChromaDB video index
pip install "loupe-agent[all]"               # everything
```

### From Source

```bash
git clone https://github.com/your-org/loupe.git
cd loupe
python3.11 -m venv .venv
source .venv/bin/activate
make install
cp .env.example .env
loupe setup                                  # checks mic, pulls models, optional HF_TOKEN
loupe doctor                                 # verify Python, ffmpeg, PortAudio, mic, Ollama
```

### Local Browser UI (`http://127.0.0.1:7420`)

In `v1.1.0`, Loupe serves the built React + Vite + Tailwind interface directly from FastAPI on **`http://127.0.0.1:7420`**, replacing the Tauri desktop shell:

```bash
make build-ui                                # builds ui/dist/ with React + Vite + Tailwind
loupe                                        # starts REPL + local browser UI at http://127.0.0.1:7420
```

Open **`http://127.0.0.1:7420`** in any browser (or pass `--ui` / run `/ui` inside the REPL to open it automatically).

---

## Why Loupe?

**Lathe** proved that a focused local agent can inspect repositories, run tools, and get real work done from a terminal. **Loupe** takes that loop off the keyboard entirely:

- **Voice-first, local-first** — wake word, VAD, speech-to-text, LLM reasoning, vision, and TTS all run locally on your Mac.
- **Multimodal hands** — manipulates code, shell commands, `.pptx` decks, `.xlsx` spreadsheets, `.docx` reports, live screen context, and indexed video recordings.
- **Calm browser UI** — an Antigravity-inspired React interface served at `http://127.0.0.1:7420` displaying the live voice orb, transcripts, visual frames, diffs, and confirmation prompts (replaces Tauri in `v1.1.0`).
- **Spoken safety gate** — Loupe talks before it mutates. Every write, delete, shell command, or outbound send waits for your explicit spoken `"confirm"`.

---

## What Loupe Does

Speak naturally after the wake word — interrupt mid-sentence to steer, or say `"cancel"` at any time.

| # | You Say | What Loupe Does |
| :-: | :--- | :--- |
| **1** | *"Loupe, summarize the last three test failures in this repo and patch the typo in `parser.py`."* | Reads test logs and source files, drafts a minimal diff, shows it in the UI, asks for a spoken `"confirm"`, applies the patch, and reads back the result. |
| **2** | *"Build a six-slide deck from `q4_notes.md` and save it as `q4_review.pptx`."* | Parses the markdown notes, generates a styled PowerPoint deck with `python-pptx`, asks for `"confirm"` before writing, and opens a slide summary. |
| **3** | *"Open `budget.xlsx`, add a variance column comparing Q3 and Q4, and flag anything over ten percent."* | Inspects workbook sheets via `openpyxl`, computes formulas and highlights outliers, confirms the file write out loud, and narrates the top variances. |
| **4** | *"Turn today's design meeting transcript into a one-page client memo in Word."* | Synthesizes decisions and action items, builds a formatted `.docx` document with `python-docx`, asks for `"confirm"`, and reads back the executive summary. |
| **5** | *"Look at my screen — why is this Docker build failing?"* | Captures the active window, runs local vision inspection on the error output, pinpoints the failing layer, and speaks the fix step by step. |
| **6** | *"Search yesterday's demo recording for where we discussed latency, show me that clip, and pull a ten-second highlight."* | Queries the indexed video timeline (`search` → `look` → `clip`), displays the frame and transcript snippet in the UI, and exports the clip after spoken `"confirm"`. |

---

## Architecture

Every diagram uses a consistent colour language:

| Colour | Layer |
| :---: | :--- |
| **Purple** | Voice (Ears, Wake Word, VAD, STT, TTS) |
| **Blue** | Brain (Planner, Local LLM, Memory & Index) |
| **Green** | Tools (Files, Shell, PPTX, XLSX, DOCX, Clip) |
| **Orange** | Vision (Screen Capture, Video Scenes, VLM) |
| **Pink** | UI (Terminal REPL, Browser UI, Live Transcript, Overlays) |

### 1. Startup Flow (v1.1)

Running `loupe` from any folder shows the banner and models list, inspects the current project and git repo, and enters the `loupe>` REPL in typing or voice mode.

```mermaid
flowchart LR
    Cmd["Global Command: loupe"]:::ui
    Banner["ASCII Logo Banner + Models List"]:::ui
    Folder{"Project Folder Check (LOUPE.md / Workspace)"}:::tools
    Git{"Git Check (Repo + Branch + Status)"}:::tools
    BrainInit["Load Agent + Memory + Tools"]:::brain
    EyesInit["Register Screen / Video Eyes"]:::vision
    Mode{"Start Mode?"}:::brain
    TypeREPL["loupe> REPL (Typing Mode)"]:::ui
    VoiceREPL["loupe> REPL (Voice Mode: Wake + Mic)"]:::voice

    Cmd --> Banner --> Folder --> Git --> BrainInit --> Mode
    EyesInit -.-> BrainInit
    Mode -->|"Default / --type / /type"| TypeREPL
    Mode -->|"--voice / /voice"| VoiceREPL

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 2. One Session, Two Inputs (v1.1)

Keyboard input and microphone speech share one session and one agent; switch freely with `/type` and `/voice`.

```mermaid
flowchart LR
    KB["Keyboard Input (/type at loupe>)"]:::ui
    Mic["Microphone Input (/voice: Wake + VAD + STT)"]:::voice
    Switch{"Active Mode Switch: /type | /voice"}:::brain
    Session["Shared Session + Conversation History"]:::brain
    Agent["Brain: Ollama / Hugging Face Agent"]:::brain
    Tools["Tools: Files, Shell, Git, Office"]:::tools
    Eyes["Eyes: Screen & Video Vision"]:::vision
    TermOut["Terminal REPL Output"]:::ui
    SpkOut["Speaker: Piper TTS (Voice Mode)"]:::voice
    WebOut["Browser UI (http://127.0.0.1:7420)"]:::ui

    KB --> Switch
    Mic --> Switch
    Switch --> Session --> Agent
    Agent <--> Tools
    Agent <--> Eyes
    Agent --> TermOut
    Agent -->|"voice mode"| SpkOut
    Agent --> WebOut

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 3. Terminal vs Browser (v1.1)

Both interfaces attach to the exact same running agent session through the in-process `EventBus` and `WebSocket`.

```mermaid
flowchart TD
    subgraph Core["Single Loupe Process"]
        Session["Agent Session (Brain + Memory)"]:::brain
        Tools["Tool Executor + Safety Gate"]:::tools
        Eyes["Eyes: Screen + Video Pipeline"]:::vision
        Voice["Ears + Mouth (Wake / STT / TTS)"]:::voice
        Bus["Async EventBus"]:::brain
        Server["FastAPI + WebSocket (/ws on 127.0.0.1:7420)"]:::ui
    end

    Term["Terminal Interface (loupe> REPL)"]:::ui
    Browser["Browser UI (http://127.0.0.1:7420)"]:::ui

    Session <--> Bus
    Tools <--> Bus
    Eyes <--> Bus
    Voice <--> Bus
    Bus <--> Term
    Bus <--> Server
    Server <-->|"WebSocket /ws + REST"| Browser

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 4. Full System Architecture

```mermaid
flowchart LR
    subgraph VoiceIn["Voice Input"]
        Mic["Microphone"]:::voice
        Ears["Ears: sounddevice + silero-vad + openWakeWord"]:::voice
        STT["STT: faster-whisper / mlx-whisper"]:::voice
    end

    subgraph VisionIn["Vision Input"]
        Screen["Screen Capture"]:::vision
        Video["Video Ingestion"]:::vision
        Eyes["Eyes: ffmpeg + VLM"]:::vision
    end

    subgraph Core["Reasoning & Memory"]
        Brain["Brain: Ollama / Hugging Face LLM"]:::brain
        Mem["Memory: ChromaDB Vector Store"]:::brain
    end

    subgraph Tooling["Action Layer"]
        Tools["Tools: Files, Shell, PPTX, XLSX, DOCX, Clip"]:::tools
    end

    subgraph VoiceOut["Voice Output"]
        TTS["Mouth: Piper TTS"]:::voice
        Spk["Speakers"]:::voice
    end

    subgraph Browser["Local Browser Interface"]
        API["FastAPI + WebSocket (127.0.0.1:7420)"]:::ui
        UI["React + Vite + Tailwind Browser UI"]:::ui
    end

    Mic --> Ears --> STT --> Brain
    Screen --> Eyes
    Video --> Eyes
    Eyes --> Mem
    Eyes --> Brain
    Mem <--> Brain
    Brain --> Tools
    Tools --> Brain
    Brain --> TTS --> Spk

    Ears -.-> API
    Brain <--> API
    Tools -.-> API
    Eyes -.-> API
    TTS -.-> API
    API <--> UI

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 5. Voice State Machine

Handles full-duplex hands-free flow, mid-speech **barge-in**, and instant **cancel** from any active state.

```mermaid
flowchart LR
    Idle["Idle (Waiting for Wake Word)"]:::voice
    Wake["Wake (Chime + Mic Gate Open)"]:::voice
    Listening["Listening (VAD + STT Stream)"]:::voice
    Thinking["Thinking (Planner + Context)"]:::brain
    Acting["Acting (Tool Execution / Confirm)"]:::tools
    Speaking["Speaking (Piper TTS Playback)"]:::voice
    EyesCtx["Eyes Context (Screen / Video)"]:::vision
    UISync["UI State Mirror (Waveform + Status)"]:::ui

    Idle -->|"Wake word detected"| Wake
    Wake -->|"Capture started"| Listening
    Listening -->|"End of speech"| Thinking
    Thinking -->|"Tool required"| Acting
    Acting -->|"Observation ready"| Thinking
    Thinking -->|"Final response"| Speaking
    Speaking -->|"Playback finished"| Idle

    Speaking -->|"Barge-in (speech / wake)"| Listening

    Listening -->|"cancel"| Idle
    Thinking -->|"cancel"| Idle
    Acting -->|"cancel / deny"| Idle
    Speaking -->|"cancel / stop"| Idle

    EyesCtx -.->|"Visual frame"| Thinking
    Listening -.-> UISync
    Thinking -.-> UISync
    Acting -.-> UISync
    Speaking -.-> UISync

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 6. Agent Loop

Read-only actions proceed immediately; destructive or external actions pause for a spoken `"confirm"` before execution.

```mermaid
flowchart TD
    Goal["Spoken User Request"]:::voice
    Plan["Plan Next Step"]:::brain
    Pick["Pick Tool + Arguments"]:::brain
    Check{"Destructive / Write / Shell / Send?"}:::brain
    Prompt["Speak Summary & Wait for confirm"]:::voice
    Gate{"Heard confirm?"}:::voice
    Cancel["Abort Action & Notify User"]:::voice
    Run["Run Tool"]:::tools
    Observe["Observe Output (Text / Diff)"]:::tools
    Look["Observe Visuals (Screen / Frame)"]:::vision
    UILog["Update UI Action Log & Preview"]:::ui
    Done{"Task Complete?"}:::brain
    Answer["Speak Final Answer"]:::voice

    Goal --> Plan --> Pick --> Check
    Check -->|"No (read-only)"| Run
    Check -->|"Yes"| Prompt --> Gate
    Gate -->|"No / Timeout / cancel"| Cancel --> UILog
    Gate -->|"Yes: confirm"| Run

    Run --> Observe
    Run -->|"Visual tool"| Look
    Observe --> UILog
    Look --> UILog
    Observe --> Done
    Look --> Done

    Done -->|"No (repeat)"| Plan
    Done -->|"Yes"| Answer

    Prompt -.-> UILog
    Answer -.-> UILog

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

### 7. Video Understanding Pipeline

Turns raw recordings into a searchable, inspectable, and clippable multimodal index.

```mermaid
flowchart LR
    Raw["Source Video File"]:::vision
    Scenes["ffmpeg Scene Detection & Keyframes"]:::vision
    Whisper["Whisper Transcript + Timestamps"]:::voice
    VLM["VLM Frame Captions"]:::vision
    Merge["Align Transcript + Captions"]:::brain
    Index["ChromaDB Vector Index"]:::brain
    Search["search (Semantic Query)"]:::tools
    Look["look (Inspect Keyframe)"]:::tools
    Clip["clip (Export Highlight)"]:::tools
    Viewer["UI Timeline & Clip Viewer"]:::ui

    Raw --> Scenes --> VLM --> Merge
    Raw --> Whisper --> Merge
    Merge --> Index
    Index --> Search
    Index --> Look
    Index --> Clip
    Search --> Viewer
    Look --> Viewer
    Clip --> Viewer

    classDef voice fill:#6d28d9,stroke:#a78bfa,color:#ffffff,stroke-width:2px
    classDef brain fill:#1d4ed8,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef vision fill:#c2410c,stroke:#fb923c,color:#ffffff,stroke-width:2px
    classDef ui fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
```

---

## Web UI (v1.2 Redesign)

The `v1.2` browser interface is served directly by Loupe on **`http://127.0.0.1:7420`** and stays synchronized with the terminal REPL over `/ws`.

### Screenshots (v1.2 Redesign)

| Desktop (`1440px`) | Compact / Mobile (`760px`) |
| :---: | :---: |
| *`docs/assets/ui-desktop-1440.png` placeholder — 3-column workbench, 3D contour orb, tool timeline & diff drawer* | *`docs/assets/ui-mobile-760.png` placeholder — single-column centre layout with orb, transcript & composer* |

| Diff Viewer & Confirm Dialog | Command Palette (`⌘K`) |
| :---: | :---: |
| *`docs/assets/ui-diff-confirm.png` placeholder — Unified/Split hunks, word highlights & voice-confirm countdown* | *`docs/assets/ui-palette.png` placeholder — fuzzy search across Modes, Session, Files & Recent prompts* |

### Screen Layout

```mermaid
flowchart TD
    TopBar["Top Bar (Logo · Mode Pill · WS Status · Palette Trigger)"]:::layout

    subgraph Body["3-Column Workbench"]
        Left["Left: File Tree (Workspace + Touched Highlights)"]:::tools
        subgraph Centre["Centre Column"]
            Orb["Animated Voice Orb"]:::voice
            Transcript["Live Transcript (You / Loupe)"]:::voice
            Composer["Composer (Chat Input + Send + Server Mic Toggle)"]:::voice
        end
        Right["Right: Tool Timeline (Steps · Status · Timing)"]:::tools
    end

    Drawer["Bottom Drawer: Diff Viewer / File, Office & Video Previews"]:::tools

    subgraph Overlays["Modal Overlays"]
        Palette["Command Palette (Cmd+K / Actions & Files)"]:::layout
        Confirm["Confirm Dialog (Summary · Diff · Confirm / Cancel)"]:::confirm
    end

    TopBar --> Left
    TopBar --> Orb
    TopBar --> Right
    Orb --> Transcript --> Composer
    Left --> Drawer
    Composer --> Drawer
    Right --> Drawer
    TopBar -.->|"Cmd+K"| Palette
    Right -.->|"WRITE / DESTRUCTIVE"| Confirm

    classDef voice fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
    classDef layout fill:#334155,stroke:#64748b,color:#f8fafc,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef confirm fill:#b45309,stroke:#fbbf24,color:#ffffff,stroke-width:2px
```

### Orb State Diagram

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> listening: Wake word / Mic toggle
    listening --> thinking: End of speech / Send
    thinking --> acting: Tool call emitted
    acting --> thinking: Tool result observed
    acting --> waiting_confirm: WRITE / DESTRUCTIVE tool
    waiting_confirm --> acting: Confirmed (voice or button)
    waiting_confirm --> idle: Cancelled / Timeout
    thinking --> speaking: Final answer ready
    speaking --> idle: Playback finished
    speaking --> listening: Barge-in detected

    idle --> disconnected: WebSocket closed
    listening --> disconnected: WebSocket closed
    thinking --> disconnected: WebSocket closed
    acting --> disconnected: WebSocket closed
    speaking --> disconnected: WebSocket closed
    waiting_confirm --> disconnected: WebSocket closed
    disconnected --> idle: Reconnected (/ws hello)

    classDef voice fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
    classDef layout fill:#334155,stroke:#64748b,color:#f8fafc,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef confirm fill:#b45309,stroke:#fbbf24,color:#ffffff,stroke-width:2px

    class idle,listening,thinking,speaking voice
    class acting tools
    class waiting_confirm confirm
    class disconnected layout
```

### Concurrent Event Fan-Out (`tool_call`)

One `tool_call` frame arriving on `/ws` updates the timeline, transcript, and file tree simultaneously from a single client state dispatch.

```mermaid
flowchart LR
    Agent["Python Agent / EventBus"]:::layout
    WS["WebSocket /ws: tool_call JSON"]:::layout
    Dispatch["Client Event Dispatch (useLoupeSocket)"]:::layout

    Timeline["Tool Timeline: Add Running Step + Timer"]:::tools
    Transcript["Transcript: Append Dim Tool Note"]:::voice
    Tree["File Tree: Highlight Touched Path"]:::tools
    Diff["Bottom Drawer: Open Preview (if Diff)"]:::confirm

    Agent --> WS --> Dispatch
    Dispatch --> Timeline
    Dispatch --> Transcript
    Dispatch --> Tree
    Dispatch -.->|"when preview present"| Diff

    classDef voice fill:#be185d,stroke:#f472b6,color:#ffffff,stroke-width:2px
    classDef layout fill:#334155,stroke:#64748b,color:#f8fafc,stroke-width:2px
    classDef tools fill:#047857,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef confirm fill:#b45309,stroke:#fbbf24,color:#ffffff,stroke-width:2px
```

### Design Tokens (v1.2)

These exact token values are shared between this specification and Phase 25's stylesheet.

#### Colours

| Token | Value | Usage |
| :--- | :--- | :--- |
| `--bg-canvas` | `#09090b` | Primary obsidian page background |
| `--bg-surface` | `#0f1117` | Top bar, left file tree, right timeline, bottom drawer |
| `--bg-elevated` | `#161922` | Command palette, confirm dialog, cards |
| `--bg-hover` | `rgba(255, 255, 255, 0.05)` | Hover state for rows and ghost buttons |
| `--border-subtle` | `rgba(255, 255, 255, 0.08)` | Hairline panel dividers |
| `--border-strong` | `rgba(255, 255, 255, 0.16)` | Focused inputs and active tabs |
| `--text-primary` | `#f4f4f5` | Headings, user transcript, primary labels |
| `--text-secondary` | `#a1a1aa` | Secondary metadata, inactive nav items |
| `--text-muted` | `#71717a` | Timestamps, placeholders, empty states |
| `--accent-voice` | `#d946ef` | Magenta voice accent (orb, speaking state, Loupe text) |
| `--accent-voice-soft` | `rgba(217, 70, 239, 0.16)` | Voice pill & touched tint |
| `--accent-brain` | `#38bdf8` | Thinking state & informational highlights |
| `--accent-tools` | `#10b981` | Listening level, tool done, diff additions (`+`) |
| `--accent-confirm` | `#f59e0b` | `waiting_confirm` state, amber warning & dialog border |
| `--accent-danger` | `#f43f5e` | Disconnected banner, cancel actions, errors, diff removals (`-`) |

#### Typography

| Token | Value | Usage |
| :--- | :--- | :--- |
| `--font-sans` | `"Inter", -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif` | UI labels, transcript, dialogs |
| `--font-mono` | `"JetBrains Mono", "SF Mono", "Menlo", monospace` | File paths, tool names, diffs, code |
| `--text-xs` | `11px` | Section headers, badges, timestamps |
| `--text-sm` | `12px` | File tree rows, diff lines, code previews |
| `--text-base` | `14px` | Composer input, buttons, task items |
| `--text-lg` | `15px` | Live transcript stream |
| `--text-xl` | `18px` | Confirm dialog & command palette titles |

#### Radii

| Token | Value | Usage |
| :--- | :--- | :--- |
| `--radius-sm` | `6px` | Tree rows, badges, inline pills |
| `--radius-md` | `10px` | Timeline cards, buttons, menu rows |
| `--radius-lg` | `12px` | Chat composer, code/diff blocks |
| `--radius-xl` | `16px` | Command palette, confirm dialog |
| `--radius-full` | `9999px` | Voice orb, mode pill, status dots |

#### Spacing & Layout

| Token | Value | Usage |
| :--- | :--- | :--- |
| `--space-1` | `4px` | Tight icon/text gaps |
| `--space-2` | `8px` | Compact control spacing |
| `--space-3` | `12px` | Panel header padding, card gaps |
| `--space-4` | `16px` | Standard container padding |
| `--space-6` | `24px` | Dialog & empty-state padding |
| `--space-8` | `32px` | Orb breathing margin |
| `--layout-topbar-h` | `44px` | Fixed top navigation bar height |
| `--layout-sidebar-l` | `256px` | Left file tree width |
| `--layout-sidebar-r` | `288px` | Right tool timeline width |
| `--layout-drawer-h` | `220px` | Bottom diff/preview drawer height (`32px` collapsed) |
| `--layout-composer-h` | `44px` | Bottom chat composer & mic toggle height |

---

## Tech Stack

| Layer | Component | Technology | Role |
| :--- | :--- | :--- | :--- |
| **Voice** | Audio I/O | `sounddevice` | Low-latency microphone capture and speaker playback streams |
| **Voice** | VAD | `silero-vad` | Fast neural voice activity detection for speech boundaries and barge-in |
| **Voice** | Wake Word | `openWakeWord` | Always-on, local wake-word trigger with minimal CPU overhead |
| **Voice** | Speech-to-Text | `faster-whisper` (`mlx-whisper` on Apple Silicon) | Local transcription with timestamps; Metal-accelerated on M-series Macs |
| **Voice** | Text-to-Speech | `Piper TTS` | Crisp, natural offline neural voice synthesis |
| **Brain** | LLMs & VLMs | `Ollama` + Hugging Face LLMs | Local reasoning, tool calling, and visual captioning with swappable models |
| **Tools** | Presentations | `python-pptx` | Create, read, and edit `.pptx` slide decks by voice |
| **Tools** | Spreadsheets | `openpyxl` | Read, analyze, style, and update `.xlsx` workbooks and formulas |
| **Tools** | Documents | `python-docx` | Draft, structure, and revise `.docx` memos and reports |
| **Memory** | Vector Store | `ChromaDB` | Local embeddings store for conversation memory, documents, and video segments |
| **Server** | Backend Bridge | `FastAPI` + `WebSocket` | Serves the browser UI and streams state, transcripts, diffs, and confirmations on `127.0.0.1:7420` |
| **UI** | Frontend | `React` + `Vite` + `Tailwind` | Antigravity-inspired browser UI with voice orb, live transcript, file tree, task panel, and diff viewer |
| **UI** | Terminal | `Typer` + `Rich` | Global `loupe` launcher with ASCII banner, models list, and dual-mode `loupe>` REPL |

---

## Project Structure

```text
loupe/
├── README.md
├── .gitignore
├── pyproject.toml
├── src/
│   └── loupe/
│       ├── ears/        # Microphone capture, silero-vad, openWakeWord, STT
│       ├── mouth/       # Piper TTS synthesis, playback queue, barge-in cut
│       ├── brain/       # Planner, Ollama / HF client, state machine, safety gate
│       ├── tools/       # Files, shell, python-pptx, openpyxl, python-docx, video clip
│       ├── eyes/        # Screen capture, ffmpeg scene split, VLM captioning
│       ├── memory/      # ChromaDB collections, embeddings, video/doc retrieval
│       └── server/      # FastAPI app, WebSocket event hub, confirmation protocol
├── ui/
│   ├── src/             # React + Vite + Tailwind browser interface (served at 127.0.0.1:7420)
│   ├── index.html
│   └── package.json     # (replaces legacy src-tauri/ shell in v1.1.0)
└── tests/
    └── fixtures/        # Tracked sample audio, docs, and media fixtures
```

---

## Commands

### CLI Subcommands

| Command | Description |
| :--- | :--- |
| `loupe` | Global launcher (works in any folder): prints ASCII logo banner, models list, project/git check, and opens the `loupe>` REPL + browser UI at `http://127.0.0.1:7420`. |
| `loupe run` | Starts the voice loop and localhost FastAPI + WebSocket server (`127.0.0.1:7420`). |
| `loupe setup` | First-run wizard: checks mic permission, downloads Whisper, Piper, and wake-word models, pulls the Ollama model, and optionally saves `HF_TOKEN`. |
| `loupe doctor` | Prints a coloured pass/fail table for Python, `ffmpeg`, PortAudio, microphone access, and Ollama connectivity. |
| `loupe listen-test` | Shows a live microphone dBFS/VAD level meter and logs `speech_start` / `speech_end`. |
| `loupe hear` | Listens on the mic and prints transcribed speech. |
| `loupe version` | Prints the installed `loupe-agent` version. |

### CLI Flags

| Flag | Applies To | Default | Description |
| :--- | :--- | :--- | :--- |
| `--type` | `loupe` *(v1.1)* | default | Start the `loupe>` REPL in typing mode. |
| `--voice` | `loupe` *(v1.1)* / `run` | config `voice` | In `v1.1` `loupe`, starts directly in voice mode; in `run`, sets Piper voice name or `.onnx` path. |
| `--ui` / `--no-ui` | `loupe` *(v1.1)* | `--ui` | Open `http://127.0.0.1:7420` in the default browser on startup or keep terminal-only. |
| `--provider` | `loupe`, `run` | `ollama` | LLM provider: `ollama` or `hf`. |
| `--llm-model` | `loupe`, `run` | config `llm_model` | Override the planner/chat LLM model name. |
| `--model` | `run`, `hear` | config `stt_model` | Whisper STT model size (e.g. `small.en`). |
| `--backend` | `run`, `hear` | `auto` | STT backend: `auto`, `mlx`, or `faster`. |
| `--tts` | `run` | `auto` | TTS backend: `auto`, `piper`, or `say`. |
| `--workspace` | `loupe`, `run` | current directory | Initial workspace root folder. |
| `--port` | `loupe`, `run` | `7420` | Localhost port for the FastAPI + WebSocket server (`127.0.0.1` only). |
| `--no-server` | `loupe`, `run` | `false` | Disable the localhost FastAPI + WebSocket server. |
| `--echo` / `--no-echo` | `run` | `--no-echo` | Use the legacy echo responder instead of the LLM agent. |
| `--wake-word` | `run` | config `wake_word` | `openWakeWord` built-in model name (default `hey_jarvis`). |
| `--wake-model-path` | `run` | `None` | Path to a custom `.onnx` wake-word model (overrides `--wake-word`). |
| `--wake-threshold` | `run` | `0.5` | Wake-word detection confidence threshold. |
| `--vad-threshold` | `listen-test`, `hear`, `run` | `0.5` | Silero VAD speech probability threshold. |
| `--silence-ms` | `listen-test`, `hear`, `run` | `700` | Trailing silence (ms) that ends an utterance. |
| `--pre-roll-ms` | `listen-test`, `hear`, `run` | `300` | Pre-roll audio buffer (ms) kept before `speech_start`. |
| `--follow-up-s` | `run` | `8.0` | Seconds to stay in `LISTENING` after Loupe answers. |
| `--device` | `listen-test`, `hear`, `run` | system default | Optional microphone input device index or name. |
| `--once` | `hear` | `false` | Exit after transcribing a single utterance. |
| `--skip-downloads` | `setup` | `false` | Skip downloading Whisper, Piper, wake-word, and Ollama models. |
| `--non-interactive` | `setup` | `false` | Do not prompt interactively for `HF_TOKEN`. |

### REPL Slash Commands (`loupe>` — v1.1)

| Slash Command | Description |
| :--- | :--- |
| `/type` | Switch the active session to **typing mode** (keyboard chat; mutes mic wake listener). |
| `/voice` | Switch the active session to **voice mode** (wake word + speech + spoken replies). |
| `/ui` | Open the local browser UI at `http://127.0.0.1:7420`. |
| `/models` | List configured and locally available Ollama / Hugging Face / STT / TTS models. |
| `/model <name>` | Switch the active LLM model mid-session. |
| `/provider <ollama\|hf>` | Switch between local Ollama and Hugging Face Inference API. |
| `/project <name\|path>` | Switch the active workspace root (same as spoken *"open project"*). |
| `/status` | Show mode, active model, workspace, git branch, and server status. |
| `/history` | Display recent turns in the current session. |
| `/undo` | Restore files from the most recent write snapshot. |
| `/redo` | Re-apply the most recently undone write snapshot. |
| `/remember <note>` | Append a persistent note to workspace `LOUPE.md`. |
| `/yesterday` | Summarize the previous session from `~/.loupe/loupe.db`. |
| `/continue` | Reload the previous session's compacted context. |
| `/clear` | Clear the terminal screen without wiping session memory. |
| `/help` | Show all slash commands and shortcuts. |
| `/quit` / `/exit` | Cleanly shut down the session, voice loop, and local server. |

### Key Voice Commands

| Say | Action |
| :--- | :--- |
| *"Hey Jarvis"* (or custom `hey_loupe.onnx`) | Wake Loupe and open the mic with a chime. |
| *"Open project lathe"* | Switch the active workspace root to `lathe`. |
| *"Start dictating"* / *"Stop dictating"* | Dictate directly into the open file/doc with spoken symbol conversion. |
| *"Undo that"* / *"Redo that"* | Restore or re-apply the last file write snapshot. |
| *"Remember that tests use pytest"* | Append a persistent note to workspace `LOUPE.md`. |
| *"What did we do yesterday?"* | Summarize the previous session from `~/.loupe/loupe.db`. |
| *"Continue where we left off"* | Reload the previous session's compacted context. |
| *"Look at my screen"* / *"What's this error?"* | Capture the screen (1280 px) and inspect it with the vision model. |
| *"Confirm"* / *"Yes, do it"* | Approve a pending `WRITE` or `DESTRUCTIVE` action. |
| *"Stop"* / *"Cancel"* / *"Never mind"* | Abort the active task from any state and return to `IDLE`. |
| *"Open it"* | Open the most recently created `.pptx`, `.xlsx`, or `.docx` file. |

---

## Troubleshooting

- **Microphone denied or not detected** — Grant access in **System Settings → Privacy & Security → Microphone** for Terminal / Loupe, then re-run `loupe doctor`.
- **`PortAudio` or `ffmpeg` missing** — Install via Homebrew: `brew install portaudio ffmpeg ripgrep`.
- **Ollama unreachable** — Ensure the Ollama desktop app or `ollama serve` is running on `http://127.0.0.1:11434`.
- **Piper voice missing** — If `models/<voice>.onnx` is not present, Loupe automatically falls back to macOS `say`. Run `loupe setup` to download it.
- **Hugging Face rate limit (`429`) or auth error (`401`)** — Check `HF_TOKEN` in `.env` or switch to local Ollama with `loupe run --provider ollama`.
- **Editable install `ModuleNotFoundError: No module named 'loupe'` on macOS** — If macOS applies the `UF_HIDDEN` flag inside `.venv/` under `~/Documents/`, run `PYTHONPATH=src .venv/bin/loupe doctor` or clear the flag with `chflags nohidden .venv/lib/python3.11/site-packages/__editable__.loupe_agent-*.pth`.

---

## Roadmap

18 focused phases from foundation (`v0.1.0`) through the dual-mode global REPL and browser UI (`v1.1.0`). See [CHANGELOG.md](CHANGELOG.md) for detailed release notes.

| Phase | Tag | Milestone | Status |
| :---: | :---: | :--- | :---: |
| 1 | `v0.1.0` | Repo foundation, architecture, README & `.gitignore` | Done |
| 2 | `v0.1.1` | Python skeleton, config, async event bus, Rich logs, `loupe doctor` | Done |
| 3 | `v0.1.2` | Audio capture & neural VAD (`sounddevice` + `silero-vad`) | Done |
| 4 | `v0.2.0` | Speech-to-text (`mlx-whisper` on Apple Silicon & `faster-whisper` int8) | Done |
| 5 | `v0.2.1` | Wake word (`openWakeWord`) & conversation state machine (`loupe run`) | Done |
| 6 | `v0.3.0` | Speech synthesis (`Piper TTS` + macOS `say` fallback) & barge-in | Done |
| 7 | `v0.4.0` | Brain planner & providers (`Ollama` + Hugging Face) with `say`/`show` | Done |
| 8 | `v0.4.1` | `@tool` decorator, spoken confirmation gate, workspace guard, undo & audit | Done |
| 9 | `v0.5.0` | Core developer tools — files, ripgrep, unified diffs, shell & git | Done |
| 10 | `v0.5.1` | Office tools — `python-pptx`, `openpyxl`, `python-docx` | Done |
| 11 | `v0.6.0` | Spoken reference resolution, dictation mode, undo/redo & edit summaries | Done |
| 12 | `v0.7.0` | Screen & cached video vision (`mss`, `ffmpeg`, VLM, ChromaDB) | Done |
| 13 | `v0.8.0` | SQLite memory, `LOUPE.md` notes, session recall & compaction | Done |
| 14 | `v0.8.1` | FastAPI + WebSocket server bound strictly to `127.0.0.1:7420` | Done |
| 15 | `v0.9.0` | Antigravity-style React + Vite + Tailwind + Tauri desktop UI | Done |
| 16 | `v0.9.1` | Coverage (80%+), 20 voice evals, failure handling, CI & latency tracker | Done |
| 17 | `v1.0.0` | `loupe setup`, PyPI extras, `CHANGELOG.md`, release CI & `v1.0.0` | Done |
| 18 | `v1.1.0` | Global `loupe` REPL (banner, models, `/type` & `/voice`) + browser UI at `127.0.0.1:7420` | Done |
| 19 | `v1.2.0` | Redesigned obsidian Web UI (silk shader, 3D contour orb, Composer, Transcript, Timeline, DiffViewer, FileTree, `⌘K` palette & ConfirmDialog) | Done |

---

## Safety

> [!CAUTION]
> **Mandatory Spoken Confirmation:** Every **write**, **delete**, **shell command**, or **send** action is blocked by default until Loupe describes the exact action out loud and hears an explicit spoken **`"confirm"`**.

Loupe is designed to be safe even when speech recognition mishears a word or an LLM proposes an overly broad action:

| Action Category | Examples | Gate Behavior |
| :--- | :--- | :--- |
| **Read-only** | Read files, list dirs, inspect sheets/slides/docs, capture screen, search video index | Allowed automatically |
| **Write** | Create or modify code, `.pptx`, `.xlsx`, `.docx`, or exported video clips | **Requires spoken `"confirm"`** |
| **Delete** | Remove files, directories, slides, rows, or indexed assets | **Requires spoken `"confirm"`** |
| **Shell** | Any command execution (`git`, `pytest`, `ffmpeg`, package managers, scripts) | **Requires spoken `"confirm"`** |
| **Send** | Emails, webhooks, messages, pushes, or any external network transfer | **Requires spoken `"confirm"`** |

**Guardrails built into the confirmation protocol:**

- **Fail closed** — silence, ambiguity, background noise, or a timeout always cancels the action.
- **Concrete previews** — Loupe summarizes *what* will change (path, command, diff size, or recipient) and renders it in the terminal and browser UI before asking.
- **Instant cancel** — saying `"cancel"`, `"stop"`, or `"no"` aborts the pending action immediately and returns to `Idle`.
- **No chained bypasses** — each distinct destructive call gets its own confirmation token; approving one write never silently authorizes a shell command or send.
- **Local audit trail** — every proposed, confirmed, denied, and executed action is logged locally under `data/` (gitignored).

---

## License

Released under the **MIT License**. Built for local, hands-free work on macOS.
