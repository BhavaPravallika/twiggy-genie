import { useEffect, useRef, useState, type FormEvent } from "react";
import type { ChatTurn, ToolActivity } from "../types";
import { IconSend, IconShield, IconSparkles } from "./Icons";

interface ChatPanelProps {
  turns: ChatTurn[];
  streaming: boolean;
  city?: string | null;
  diet?: string | null;
  onSend: (text: string) => void;
  onClear: () => void;
}

const STARTER_PROMPTS = [
  "Find vegetarian restaurants in Hyderabad",
  "Show me a Jain-friendly menu",
  "What is in my cart?",
  "Preview my order",
];

function ToolTraceCard({ tool }: { tool: ToolActivity }) {
  const [expanded, setExpanded] = useState(false);
  const hasPayload = Boolean(
    (tool.args && Object.keys(tool.args).length > 0) || tool.data
  );

  return (
    <div className={`tool-trace-card ${tool.status}`}>
      <div className="tool-trace-head">
        <span className="tool-trace-name">
          {tool.status === "running" && <span className="pulse-dot" />}
          {tool.tool}
        </span>
        <div className="tool-trace-right">
          <span className={`tool-badge ${tool.status}`}>
            {tool.status === "running"
              ? "Running"
              : tool.status === "success"
              ? "Verified"
              : "Blocked"}
          </span>
          {hasPayload && (
            <button
              type="button"
              className="trace-toggle"
              onClick={() => setExpanded((prev) => !prev)}
            >
              {expanded ? "Hide" : "Details"}
            </button>
          )}
        </div>
      </div>
      <div className="tool-trace-summary">{tool.summary ?? tool.label}</div>
      {expanded && hasPayload && (
        <pre className="tool-trace-json">
          {JSON.stringify(
            {
              ...(tool.args ? { args: tool.args } : {}),
              ...(tool.data ? { result: tool.data } : {}),
            },
            null,
            2
          )}
        </pre>
      )}
    </div>
  );
}

export function ChatPanel({
  turns,
  streaming,
  city,
  diet,
  onSend,
  onClear,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, streaming]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput("");
    onSend(trimmed);
  }

  return (
    <section className="chat-shell">
      <div className="chat-topbar">
        <div className="chat-identity">
          <div className="genie-avatar" aria-hidden="true">
            <IconSparkles size={19} />
          </div>
          <div>
            <h2>Genie AI Concierge</h2>
            <span className="muted-inline">
              <IconShield size={12} /> Powered by Gemini + authenticated MCP tools
              {city ? ` · ${city}` : ""}
              {diet ? ` · ${diet}` : ""}
            </span>
          </div>
        </div>
        <button
          type="button"
          className="btn ghost sm"
          onClick={onClear}
          disabled={streaming || turns.length === 0}
        >
          Clear Chat
        </button>
      </div>

      <div className="chat-history">
        {turns.length === 0 && (
          <div className="chat-welcome">
            <div className="welcome-badge">
              <IconSparkles size={26} />
            </div>
            <h3>What are you craving today?</h3>
            <p>
              Tell Genie your mood, budget, spice preference, or allergies. It
              searches real menus and verifies every dish against your profile
              before adding to cart.
            </p>
            <div className="starter-grid">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="starter-card"
                  disabled={streaming}
                  onClick={() => onSend(prompt)}
                >
                  <IconSparkles size={14} />
                  <span>{prompt}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) => (
          <div key={turn.id} className={`chat-turn ${turn.role}`}>
            <div className="turn-meta">
              {turn.role === "user" ? "You" : "Genie AI"}
            </div>

            {turn.tools && turn.tools.length > 0 && (
              <div className="tool-trace-list">
                {turn.tools.map((tool) => (
                  <ToolTraceCard key={tool.id} tool={tool} />
                ))}
              </div>
            )}

            {turn.error && <div className="alert error">{turn.error}</div>}

            {(turn.content || (turn.role === "assistant" && streaming)) && (
              <div className="turn-bubble">
                {turn.content || (
                  <span className="typing-dots" aria-label="Genie is thinking">
                    <span />
                    <span />
                    <span />
                  </span>
                )}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSubmit} className="chat-composer">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie (e.g., Find spicy veg dishes under ₹300)..."
          disabled={streaming}
        />
        <button
          type="submit"
          className="btn primary send-btn"
          disabled={streaming || !input.trim()}
        >
          <IconSend size={16} />
          <span>{streaming ? "Thinking" : "Send"}</span>
        </button>
      </form>
    </section>
  );
}
