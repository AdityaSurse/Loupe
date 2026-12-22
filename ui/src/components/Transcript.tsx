import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";
import type { TranscriptLine } from "../types";
import { Message } from "./Message";

const SUGGESTION_CHIPS = [
  "Explain this repo",
  "Make a slide deck",
  "Fix the failing test",
  "What's on my screen?",
];

export interface TranscriptProps {
  messages: TranscriptLine[];
  isLoading: boolean;
  defaultModel: string;
  onSelectSuggestion: (text: string) => void;
  onRetry: (text: string) => void;
  onReadAloud: (text: string) => void;
}

export function Transcript({
  messages,
  isLoading,
  defaultModel,
  onSelectSuggestion,
  onRetry,
  onReadAloud,
}: TranscriptProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const stuckToBottomRef = useRef(true);
  const [hasNewMessages, setHasNewMessages] = useState(false);

  const lastMessage = messages[messages.length - 1];
  const scrollTrigger = `${messages.length}:${lastMessage?.text.length ?? 0}:${isLoading ? 1 : 0}`;

  const scrollToBottom = useCallback((behavior: ScrollBehavior = "smooth") => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior });
    stuckToBottomRef.current = true;
    setHasNewMessages(false);
  }, []);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distance < 64;
    stuckToBottomRef.current = nearBottom;
    if (nearBottom) {
      setHasNewMessages(false);
    }
  };

  useEffect(() => {
    if (messages.length === 0 && !isLoading) {
      setHasNewMessages(false);
      return;
    }
    if (stuckToBottomRef.current) {
      scrollToBottom(lastMessage?.streaming ? "auto" : "smooth");
    } else {
      setHasNewMessages(true);
    }
  }, [scrollTrigger, isLoading, messages.length, lastMessage?.streaming, scrollToBottom]);

  const showLoadingBubble = isLoading && !lastMessage?.streaming;

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="mx-auto flex w-full max-w-[760px] flex-1 flex-col gap-5 overflow-y-auto px-4 py-4 sm:px-6"
      >
        {/* Empty state: 4 crisp suggestion chips beneath the big orb */}
        {messages.length === 0 && !isLoading ? (
          <div className="mt-2 flex flex-wrap items-center justify-center gap-2">
            {SUGGESTION_CHIPS.map((chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => onSelectSuggestion(chip)}
                className="rounded-full border border-[#23232E] bg-[#0E0E13] px-4 py-2 text-[13px] font-medium text-[#F5F5F7] transition-colors hover:border-[#E11D74] hover:bg-[#15151C]"
              >
                {chip}
              </button>
            ))}
          </div>
        ) : (
          <>
            {messages.map((message) => (
              <Message
                key={message.id}
                message={message}
                defaultModel={defaultModel}
                onRetry={onRetry}
                onReadAloud={onReadAloud}
              />
            ))}

            {/* Loading state while waiting for Loupe's first token */}
            {showLoadingBubble && (
              <div className="flex items-start gap-3">
                <div
                  className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-[6px] bg-[#E11D74] text-[13px] font-bold text-[#F5F5F7]"
                  style={{ fontFamily: "var(--font-display)" }}
                  aria-hidden="true"
                >
                  L
                </div>
                <div className="flex items-center gap-2 pt-1 text-[14px] text-[#8B8B9A]">
                  <span>Thinking</span>
                  <span className="caret-blink inline-block h-[14px] w-[8px] rounded-[1px] bg-[#E11D74]" />
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Floating "↓ New messages" pill when user scrolled up */}
      {hasNewMessages && (
        <div className="pointer-events-none absolute inset-x-0 bottom-2 flex justify-center">
          <button
            type="button"
            onClick={() => scrollToBottom("smooth")}
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-full border border-[#E11D74] bg-[#15151C] px-3.5 py-1.5 text-xs font-semibold text-[#F5F5F7] transition-colors hover:bg-[#E11D74]"
          >
            <ArrowDown className="h-3.5 w-3.5" />
            <span>New messages</span>
          </button>
        </div>
      )}
    </div>
  );
}