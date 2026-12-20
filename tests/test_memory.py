"""Tests for loupe.memory (SQLite store, LOUPE.md, recall, resume, and compaction)."""

from __future__ import annotations

from pathlib import Path

from loupe.memory import (
    MemoryStore,
    append_project_note,
    compact_history,
    is_continue_session_phrase,
    is_yesterday_summary_phrase,
    load_project_notes,
    parse_remember_command,
)


def test_sqlite_store_persists_sessions_messages_tools_and_files(tmp_path: Path) -> None:
    db_path = tmp_path / "loupe.db"
    ws = tmp_path / "lathe"
    ws.mkdir()

    with MemoryStore(db_path) as store:
        sid = store.start_session(ws)
        store.add_message(sid, "user", "find where the planner is created")
        store.add_message(sid, "assistant", "It is in planner.py.")
        store.record_tool_call(
            sid,
            "search",
            {"query": "create_planner"},
            result="planner.py:1",
            status="executed",
        )
        store.record_file_touch(sid, ws / "planner.py", action="write")
        store.end_session(sid)

    # Re-open DB from disk and verify everything persisted.
    with MemoryStore(db_path) as store:
        summary = store.summarize_last_session()
        assert summary is not None
        assert summary.session.project == "lathe"
        assert "planner.py" in summary.say
        assert len(summary.messages) == 2
        assert len(summary.tool_calls) == 1
        assert summary.tool_calls[0].tool_name == "search"
        assert len(summary.files_touched) == 1


def test_loupe_md_loaded_and_updated_only_on_remember_that(tmp_path: Path) -> None:
    assert load_project_notes(tmp_path) == ""
    assert parse_remember_command("What is the weather?") is None

    note = parse_remember_command("Hey Loupe, remember that tests use pytest.")
    assert note == "tests use pytest"
    path = append_project_note(tmp_path, note)
    assert path == tmp_path / "LOUPE.md"

    append_project_note(tmp_path, "prefer ENTC blue theme for decks")
    loaded = load_project_notes(tmp_path)
    assert "tests use pytest" in loaded
    assert "prefer ENTC blue theme for decks" in loaded


def test_recall_and_resume_phrases_and_compaction(tmp_path: Path) -> None:
    assert is_yesterday_summary_phrase("What did we do yesterday?")
    assert is_continue_session_phrase("Continue where we left off.")
    assert not is_continue_session_phrase("open README.md")

    db_path = tmp_path / "loupe.db"
    with MemoryStore(db_path) as store:
        sid = store.start_session(tmp_path / "demo")
        for idx in range(16):
            role = "user" if idx % 2 == 0 else "assistant"
            store.add_message(sid, role, f"turn message {idx}")
        store.end_session(sid)

        resumed = store.load_context_for_resume(keep_last=10)
        assert resumed is not None
        session, history = resumed
        assert session.id == sid
        # 1 summary message + 10 verbatim recent messages.
        assert len(history) == 11
        assert history[0]["role"] == "system"
        assert "Earlier conversation summary" in history[0]["content"]
        assert history[1]["content"] == "turn message 6"
        assert history[-1]["content"] == "turn message 15"

    short = [{"role": "user", "content": "hi"}]
    assert compact_history(short, keep_last=10) == short
