import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DiffViewer } from "../DiffViewer";

const SAMPLE_DIFF = [
  "--- a/src/app.py",
  "+++ b/src/app.py",
  "@@ -1,3 +1,3 @@",
  " def greet():",
  "-    return 'hi'",
  "+    return 'hello loupe'",
].join("\n");

describe("DiffViewer", () => {
  it("accepts a hunk and shows Accepted badge with Undo", () => {
    const onAcceptAll = vi.fn();
    const onRejectAll = vi.fn();

    render(
      <DiffViewer
        diff={SAMPLE_DIFF}
        filePath="src/app.py"
        onAcceptAll={onAcceptAll}
        onRejectAll={onRejectAll}
      />,
    );

    expect(screen.getByText("app.py")).toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
    expect(screen.getByText("−1")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(screen.getByText("Accepted")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.queryByText("Accepted")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Accept" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Accept all" }));
    expect(onAcceptAll).toHaveBeenCalledTimes(1);
  });
});