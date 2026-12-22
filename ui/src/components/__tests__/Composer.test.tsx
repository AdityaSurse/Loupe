import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Composer } from "../Composer";
import type { ComposerProps } from "../Composer";

function renderComposer(overrides: Partial<ComposerProps> = {}) {
  const props: ComposerProps = {
    mode: "typing",
    orbState: "idle",
    partialTranscript: "",
    modelName: "ollama:qwen2.5:7b",
    availableModels: ["qwen2.5:7b", "qwen2.5-coder:7b"],
    rootEntries: [],
    loadDirectory: vi.fn().mockResolvedValue([]),
    onSend: vi.fn(),
    onCancel: vi.fn(),
    onToggleMic: vi.fn(),
    onSetMode: vi.fn(),
    onSelectModel: vi.fn(),
    onClear: vi.fn(),
    ...overrides,
  };
  return { ...render(<Composer {...props} />), props };
}

describe("Composer", () => {
  it("opens slash command popup when typing / and switches mode", () => {
    const { props } = renderComposer();
    const input = screen.getByLabelText("Message Loupe");

    fireEvent.change(input, { target: { value: "/vo", selectionStart: 3 } });
    expect(screen.getByRole("listbox", { name: "Slash commands" })).toBeInTheDocument();
    expect(screen.getByText("/voice")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });
    expect(props.onSetMode).toHaveBeenCalledWith("voice");
  });

  it("sends typed message on Enter and clears input", () => {
    const { props } = renderComposer();
    const input = screen.getByLabelText("Message Loupe") as HTMLTextAreaElement;

    expect(screen.getByLabelText("Send message")).toBeDisabled();
    fireEvent.change(input, { target: { value: "Explain main.py", selectionStart: 15 } });
    expect(screen.getByLabelText("Send message")).not.toBeDisabled();

    fireEvent.keyDown(input, { key: "Enter" });
    expect(props.onSend).toHaveBeenCalledWith("Explain main.py");
    expect(input.value).toBe("");
  });

  it("shows stop button while working and invokes onCancel", () => {
    const { props } = renderComposer({ orbState: "thinking" });
    const stopBtn = screen.getByLabelText("Stop current task");

    fireEvent.click(stopBtn);
    expect(props.onCancel).toHaveBeenCalledTimes(1);
  });
});