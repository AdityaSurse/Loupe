# Changelog

All notable changes to **Loupe** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [1.2.0] - 2026-12-22 (Phases 24–31)
### Added
- **Obsidian Web UI Redesign** served directly from `src/loupe/server/static/` (`make ui`):
  - Design system tokens (`#07070A` / `#0E0E13` / `#15151C` / `#23232E` / `#34344A`, magenta `#E11D74` accent, `Space Grotesk` / `Inter` / `JetBrains Mono`, sharp `1px` borders, `6px`/`10px`/`16px` radii).
  - Full-screen WebGL `SilkBackground` fragment shader (30 fps cap, half-res, hidden-tab pause, static CSS fallback for no WebGL or `prefers-reduced-motion`).
  - Responsive 3-column grid shell (`56px` top bar, `280px` left sidebar, centre column, `360px` right panel, `⌘B`/`⌘J` toggles, `<=1100px` compact tabs, `<=760px` single-column layout).
  - Custom 2D-canvas 3D contour `VoiceOrb` (~24 latitude rings, depth-faded strokes, 7 WebSocket-driven states including `waiting_confirm` and `disconnected`, `300ms` eased transitions, click-to-toggle voice mode, DPR-aware, `?debug=orb` preview bar).
  - Rebuilt `Composer` (1–8 line auto-grow textarea, rotating placeholders, `@file` chips, live muted italic voice partials, `/` and `@` popups with keyboard navigation, model dropdown, pulsing server-mic button, send/stop toggle).
  - Rebuilt `Transcript` and `Message` (compact orb shift on messages, 4 empty-state suggestion chips, dependency-free Markdown with tables and copyable code blocks, streaming magenta block caret, collapsible tool summaries, hover Copy/Retry/Read aloud, error state, `"↓ New messages"` pill).
  - Rebuilt `ToolTimeline` (node-and-line vertical layout, category icons, expandable monospace args/output, Running/Done/Error/Waiting/Retried badges, slide-in animation) and `DiffViewer` (Unified/Split, word-level highlights, collapsible unchanged lines, per-hunk Accept/Reject/Undo, `j`/`k`/`a`/`r` shortcuts).
  - Rebuilt `FileTree` (`30px` rows, indent guides, extension icons, git badges, touched dots, full keyboard navigation), `CommandPalette` (`⌘K`, grouped fuzzy search with underlined matches, `150ms` transitions), and `ConfirmDialog` (`460px` card, timeout countdown bar, `Enter`/`Esc`, voice-confirm check animation).
  - Accessible `:focus-visible` magenta rings, `prefers-reduced-motion` support across shader/orb/animations, and loading/empty/error states for transcript, timeline, file tree, and diff viewer.
- Frontend component tests (`Vitest` + Testing Library) for `Composer`, `ConfirmDialog`, and `DiffViewer`, plus a server test verifying `GET /` serves the redesigned UI bundle.

## [1.1.0] - 2026-12-22 (Phases 18–23)
### Added
- Global `loupe` command (`loupe = "loupe.cli:main"`) with `--voice`, `--type`, `--web`, `--cwd PATH`, and `--version` flags while preserving `doctor`, `setup`, `hear`, `listen-test`, `run`, and `version` subcommands.
- Lathe-inspired interactive terminal UI (`src/loupe/cli/repl.py`): rounded magenta startup banner with `pyfiglet` ASCII logo and configured model list, project/git startup checks, `prompt_toolkit` `loupe>` REPL with `~/.loupe/history`, `Alt+Enter` newlines, `@file` autocomplete and attachment, `"thinking…"` spinner, progressive Markdown output, dim tool step lines, green/red diffs, and full slash commands (`/help`, `/type`, `/voice`, `/speak`, `/web`, `/models`, `/mode`, `/clear`, `/undo`, `/history`, `/exit`).
- Unified dual-mode `AgentSession` (`src/loupe/session_modes.py`) sharing history, workspace, undo stack, and SQLite memory across typing and background voice modes. Mic runs only in voice mode; replies print in typing mode (spoken only with `/speak on`) and print + speak in voice mode; confirmations route to keyboard (`Proceed? [y/N]`) or voice (`say confirm or cancel`).
- FastAPI-served local browser UI at `http://127.0.0.1:7420` (bundled into `src/loupe/server/static/` via `make ui`), synced with the terminal REPL over `/ws` and REST (`POST /message`, `POST /mode`). Added chat composer, Send button, server-side mic toggle button (no browser mic), Typing/Voice mode pill, Confirm/Cancel buttons, and red Disconnected banner.
- `tests/test_packaging.py`, `tests/test_repl.py`, `tests/test_session_modes.py`, and expanded `tests/test_server.py`.

### Removed
- Retired the `ui/src-tauri/` Tauri shell and `build-dmg` target in favour of the self-served local browser UI.

### Fixed
- `HashingEmbeddingFunction` now implements `is_legacy`, `get_config`, and `build_from_config` to eliminate ChromaDB deprecation warnings.

## [1.0.0] - 2026-12-20 (Phase 17)
### Added
- `loupe setup` first-run wizard (microphone permission check, Whisper/Piper/openWakeWord downloads, Ollama model pull, optional `HF_TOKEN` prompt saved to `.env`).
- Optional PyPI extras: `loupe-agent[vision]`, `loupe-agent[office]`, and `loupe-agent[all]`.
- PyPI classifiers and automated tag-triggered publishing workflow (`.github/workflows/publish.yml`).
- Tauri macOS `.dmg` bundle target configuration (`make build-dmg`).
- Updated `README.md` with install instructions, demo GIF placeholder, full CLI & voice command list, and troubleshooting.

## [0.9.1] - Phase 16
### Added
- Friendly single-sentence spoken error handling (`src/loupe/errors.py`) for mic unplugged, Ollama down, HF rate limits (`429`), and model timeouts.
- End-of-speech to first-word latency tracker (`src/loupe/metrics.py`, goal `< 2.0 s`).
- 20 recorded voice eval fixtures in `tests/fixtures/voice/` and `scripts/run_voice_evals.py` (`20/20` pass rate).
- GitHub Actions CI (`.github/workflows/ci.yml`) running `ruff` and `pytest --cov=loupe --cov-fail-under=70`.

## [0.9.0] - Phase 15
### Added
- Antigravity-inspired dark desktop UI in `ui/` built with React, Vite, Tailwind v4, and Tauri v2 wrapper.
- Animated centre voice orb (`idle`, `listening`, `thinking`, `speaking`), live white/purple transcript stream, workspace file tree highlighting touched files, task panel, bottom diff/office/video drawer, and voice-only `"Say confirm or cancel"` overlay.
- Zero text inputs anywhere; auto-reconnecting `ws://127.0.0.1:7420/ws` client.

## [0.8.1] - Phase 14
### Added
- FastAPI + WebSocket backend (`loupe/server`) bound strictly to `127.0.0.1:7420`.
- `/ws` streaming all EventBus events as JSON plus REST routes (`GET /sessions`, `GET /files`, `GET /raw`, `POST /workspace`, `POST /confirm`, `POST /cancel`).
- Voice loop and server run together inside `loupe run`.

## [0.8.0] - Phase 13
### Added
- Persistent SQLite store (`~/.loupe/loupe.db`) tracking sessions, messages, tool calls, and files touched.
- Per-project `LOUPE.md` notes loaded on start and updated only on `"remember that"`.
- `"What did we do yesterday?"`, `"Continue where we left off"`, and automatic context compaction keeping the last 10 messages verbatim.

## [0.7.0] - Phase 12
### Added
- Screen and front-window capture via `mss` downscaled to `1280` px wide, queried with `qwen2.5vl` (Ollama) or `Qwen2.5-VL` (Hugging Face).
- Cached video understanding pipeline (`ffmpeg` scene detection, key frames, STT with timestamps, VLM captions, ChromaDB index).
- Video tools: `search_video`, `look(t)`, `clip(t1, t2)`, and `summarize(range)` with spoken timestamps (`"at 12 minutes 43"`).

## [0.6.0] - Phase 11
### Added
- Spoken reference resolution (`"that function"`, `"the file we just made"`, `"line 40"`, `"the second slide"`, `"the last column"`) with short disambiguation questions.
- Hands-free dictation mode (`"start dictating"` / `"stop dictating"`) converting spoken symbols into code/text or `.docx` files.
- Full undo/redo snapshot stacks (`"undo that"` / `"redo that"`) and concise edit summaries.

## [0.5.1] - Phase 10
### Added
- Office tools under `loupe/tools/office/`: `python-pptx` (dark, light, ENTC blue themes + slide editing), `openpyxl` (formulas, number formats, charts, frozen header, voice cell edits), and `python-docx` (headings, paragraphs, bullets, tables, page breaks).
- Default output directory `~/Loupe/outputs/` when no workspace is open, plus `"open it"` launch helper.

## [0.5.0] - Phase 9
### Added
- Core developer tools: `files.py` (including ripgrep search and unified-diff `apply_patch`), `shell.py` (60 s timeout, streamed output, blocklist, always `DESTRUCTIVE`), and `git.py` (Conventional Commits enforcement).
- Spoken `"open project <name>"` workspace switching.

## [0.4.1] - Phase 8
### Added
- `@tool` decorator generating JSON schemas from typed Python signatures.
- Risk levels (`READ`, `WRITE`, `DESTRUCTIVE`), spoken confirmation gate (`"confirm"` / `"yes, do it"`, fail-closed timeout), workspace root guard, undo snapshots, and JSONL audit log under `~/.loupe/logs/`.

## [0.4.0] - Phase 7
### Added
- `loupe/brain` with `OllamaProvider` and `HFProvider` (streaming + JSON-schema tool calling).
- Lathe-inspired agent loop (max 15 steps) with two output channels (`say` and `show`) and voice-aware system prompt.

## [0.3.0] - Phase 6
### Added
- `loupe/mouth` with Piper TTS and macOS `say` fallback, sentence-by-sentence streaming, instant barge-in interruption, and speech sanitization replacing code blocks and long paths with `"I've put the code on screen."`.

## [0.2.1] - Phase 5
### Added
- `openWakeWord` detector (`hey_jarvis` placeholder + configurable custom `.onnx` model path) and `docs/train_wake_word.md`.
- Conversation state machine (`IDLE → LISTENING → THINKING → SPEAKING → IDLE`) with chime, 8 s follow-up window, spoken cancel, and `loupe run`.

## [0.2.0] - Phase 4
### Added
- `loupe/ears/stt.py` with auto-selected `mlx-whisper` (Apple Silicon) and `faster-whisper` (`int8`) fallback, technical initial prompt, filler filtering, and `loupe hear`.

## [0.1.2] - Phase 3
### Added
- `sounddevice` 16 kHz mono 30 ms streaming capture, `silero-vad` ONNX wrapper with 300 ms pre-roll and configurable 700 ms silence threshold, utterance recorder, and `loupe listen-test`.

## [0.1.1] - Phase 2
### Added
- Python `>=3.11` project skeleton (`loupe-agent` / `loupe`), `pydantic-settings` config, async `EventBus`, Rich logging, Typer CLI (`loupe doctor`), `Makefile`, and `tests/test_config.py`.

## [0.1.0] - Phase 1
### Added
- Repository foundation, `README.md` architecture flowcharts, 17-phase roadmap, safety contract, and `.gitignore`.
