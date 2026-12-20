<div align="center">

# Loupe

**A voice-first, keyboard-optional AI agent that listens, plans, operates your files, documents, shell, screen, and video — and answers out loud.**

*Successor to **Lathe**, rebuilt from the ground up for hands-free control with an Antigravity-style desktop UI.*

<p>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/badge/License-MIT-10B981?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Platform-macOS-111827?style=for-the-badge&logo=apple&logoColor=white" alt="macOS" />
</p>

<p>
  <a href="#what-loupe-does">What Loupe Does</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#project-structure">Structure</a> •
  <a href="#roadmap">Roadmap</a> •
  <a href="#safety">Safety</a>
</p>

</div>

---

> **Phase 1 — Documentation & Repository Foundation (`v0.1.0`)**  
> This repository currently defines the architecture, design system, roadmap, and safety contract for Loupe. Implementation begins in Phase 2.

---

## Why Loupe?

**Lathe** proved that a focused local agent can inspect repositories, run tools, and get real work done from a terminal. **Loupe** takes that loop off the keyboard entirely:

- **Voice-first, local-first** — wake word, VAD, speech-to-text, LLM reasoning, vision, and TTS all run locally on your Mac.
- **Multimodal hands** — manipulates code, shell commands, `.pptx` decks, `.xlsx` spreadsheets, `.docx` reports, live screen context, and indexed video recordings.
- **Calm desktop UI** — a sleek, Antigravity-inspired Tauri overlay displaying live waveform state, transcripts, visual frames, diffs, and confirmation prompts.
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
| **Pink** | UI (Tauri, React, Live Transcript, Overlays) |

### 1. Full System Architecture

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

    subgraph Desktop["Desktop Interface"]
        API["FastAPI + WebSocket"]:::ui
        UI["Tauri + React + Vite + Tailwind UI"]:::ui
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

### 2. Voice State Machine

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

### 3. Agent Loop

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

### 4. Video Understanding Pipeline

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
| **Server** | Backend Bridge | `FastAPI` + `WebSocket` | Real-time state, audio events, transcripts, tool diffs, and confirmation streaming |
| **UI** | Frontend | `React` + `Vite` + `Tailwind` | Antigravity-inspired command surface, waveform, timeline, and diff viewer |
| **UI** | Desktop Shell | `Tauri` | Lightweight native macOS desktop wrapper and always-available overlay |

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
│   ├── src/             # React + Vite + Tailwind desktop interface
│   ├── index.html
│   ├── package.json
│   └── src-tauri/       # Tauri macOS shell (target/ ignored)
└── tests/
    └── fixtures/        # Tracked sample audio, docs, and media fixtures
```

---

## Roadmap

17 focused phases from foundation (`v0.1.0`) to production release (`v1.0.0`).

| Phase | Tag | Milestone | Status |
| :---: | :---: | :--- | :---: |
| 1 | `v0.1.0` | Repo foundation, architecture, README & `.gitignore` | Done |
| 2 | `v0.1.1` | Audio capture & neural VAD (`sounddevice` + `silero-vad`) | Planned |
| 3 | `v0.1.2` | Local wake-word detection (`openWakeWord`) | Planned |
| 4 | `v0.2.0` | Speech-to-text (`faster-whisper` & `mlx-whisper` on Apple Silicon) | Planned |
| 5 | `v0.2.1` | Offline speech synthesis (`Piper TTS`) & instant barge-in | Planned |
| 6 | `v0.3.0` | Voice state machine (`Idle` → `Wake` → `Listening` → `Thinking` → `Acting` → `Speaking`) | Planned |
| 7 | `v0.4.0` | Brain planner & local model routing (`Ollama` + Hugging Face LLMs) | Planned |
| 8 | `v0.4.1` | Safety gate & spoken `"confirm"` protocol | Planned |
| 9 | `v0.5.0` | Core developer tools — filesystem & shell execution | Planned |
| 10 | `v0.5.1` | Office document tools — `python-pptx`, `openpyxl`, `python-docx` | Planned |
| 11 | `v0.6.0` | Persistent memory & embeddings (`ChromaDB`) | Planned |
| 12 | `v0.7.0` | Screen vision — active window capture & visual grounding | Planned |
| 13 | `v0.8.0` | Video ingestion pipeline — `ffmpeg` scenes, Whisper, VLM captions | Planned |
| 14 | `v0.8.1` | Video retrieval tools — `search`, `look`, and `clip` | Planned |
| 15 | `v0.9.0` | Backend event bridge — `FastAPI` + `WebSocket` | Planned |
| 16 | `v0.9.1` | Desktop UI — `React` + `Vite` + `Tailwind` + `Tauri` | Planned |
| 17 | `v1.0.0` | End-to-end evaluation, latency tuning, polish & first stable release | Planned |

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
- **Concrete previews** — Loupe summarizes *what* will change (path, command, diff size, or recipient) and renders it in the desktop UI before asking.
- **Instant cancel** — saying `"cancel"`, `"stop"`, or `"no"` aborts the pending action immediately and returns to `Idle`.
- **No chained bypasses** — each distinct destructive call gets its own confirmation token; approving one write never silently authorizes a shell command or send.
- **Local audit trail** — every proposed, confirmed, denied, and executed action is logged locally under `data/` (gitignored).

---

## License

Released under the **MIT License**. Built for local, hands-free work on macOS.
