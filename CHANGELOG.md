# Changelog

All notable changes to **Loupe** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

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
