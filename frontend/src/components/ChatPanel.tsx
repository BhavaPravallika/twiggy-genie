import { useEffect, useRef, useState, type FormEvent } from "react";
import type { ChatTurn } from "../types";

interface ChatPanelProps {
  turns: ChatTurn[];
  streaming: boolean;
  onSend: (text: string) => void;
  onClear: () => void;
}

const STARTER_PROMPTS = [
  "Find vegetarian restaurants in Hyderabad",
  "Show me a Jain-friendly menu",
  "What is in my cart?",
  "Preview my order",
];

export function ChatPanel({
  turns,
  streaming,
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
    <section className="panel chat-panel">
      <div className="panel-header">
        <div>
          <h2>Genie Assistant</h2>
          <span className="muted">
            Powered by Gemini + authenticated MCP tools
          </span>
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
          <div className="empty-chat">
            <p>
              Ask Genie to search restaurants, inspect menus, manage your cart,
              or preview an order.
            </p>
            <div className="starter-row">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="chip"
                  disabled={streaming}
                  onClick={() => onSend(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) => (
          <div key={turn.id} className={`chat-turn ${turn.role}`}>
            <div className="turn-role">
              {turn.role === "user" ? "You" : "Genie"}
            </div>

            {turn.tools && turn.tools.length > 0 && (
              <div className="tool-list">
                {turn.tools.map((tool) => (
                  <div key={tool.id} className={`tool-card ${tool.status}`}>
                    <div className="tool-card-head">
                      <span className="tool-name">{tool.tool}</span>
                      <span className={`tool-badge ${tool.status}`}>
                        {tool.status === "running"
                          ? "Running"
                          : tool.status === "success"
                          ? "Done"
                          : "Blocked"}
                      </span>
                    </div>
                    <div className="tool-summary">
                      {tool.summary ?? tool.label}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {turn.error && <div className="alert error">{turn.error}</div>}

            {(turn.content || (turn.role === "assistant" && streaming)) && (
              <div className="turn-bubble">
                {turn.content || (
                  <span className="typing">Genie is thinking...</span>
                )}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSubmit} className="chat-input-bar">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie (e.g., Find spicy veg dishes under 300)..."
          disabled={streaming}
        />
        <button
          type="submit"
          className="btn primary"
          disabled={streaming || !input.trim()}
        >
          {streaming ? "Streaming..." : "Send"}
        </button>
      </form>
    </section>
  );
}
