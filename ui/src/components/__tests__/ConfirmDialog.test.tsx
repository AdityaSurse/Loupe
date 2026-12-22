import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ConfirmDialog } from "../ConfirmDialog";

const SAMPLE_PROMPT = {
  tool: "delete",
  risk: "destructive",
  summary: "Delete 3 files?",
  targets: ["src/old_a.py", "src/old_b.py", "src/old_c.py"],
  timeoutS: 30,
};

describe("ConfirmDialog", () => {
  it("confirms on Enter and cancels on Escape", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();

    render(
      <ConfirmDialog
        prompt={SAMPLE_PROMPT}
        voiceConfirmedToken={0}
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );

    expect(screen.getByText("Delete 3 files?")).toBeInTheDocument();
    expect(screen.getByText("src/old_a.py")).toBeInTheDocument();
    expect(screen.getByText(/or say 'confirm' \/ 'cancel'/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Enter" });
    expect(onConfirm).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});