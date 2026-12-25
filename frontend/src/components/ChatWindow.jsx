import { useEffect, useRef } from "react";
import { AlertCircle, Sparkles } from "lucide-react";
import ChatInput from "./ChatInput";
import ChatMessage from "./ChatMessage";
import Loading from "./Loading";

const SUGGESTED_PROMPTS = [
  "Find spicy vegetarian food under ₹300.",
  "Show Jain-friendly meals.",
  "Find food arriving within 30 minutes.",
  "Order my previous favourite.",
  "Track my latest order.",
];

export default function ChatWindow({
  messages,
  streaming,
  error,
  onSend,
  onConfirmPreview,
  onCancelPreview,
  confirmingOrder,
}) {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  return (
    <div className="chat-column">
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="card" style={{ marginTop: "1rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
              <Sparkles size={19} className="brand-icon" />
              <span>Hi, I'm Genie!</span>
            </div>
            <p className="muted" style={{ marginTop: "0.4rem" }}>
              Tell me what you're craving, your budget, or delivery time—I'll respect your
              dietary and allergen profile automatically.
            </p>
            <div className="chip-group" style={{ marginTop: "1rem" }}>
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="chip"
                  onClick={() => onSend(prompt)}
                  disabled={streaming}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, idx) => (
          <ChatMessage
            key={idx}
            message={msg}
            onConfirmPreview={onConfirmPreview}
            onCancelPreview={onCancelPreview}
            confirmingOrder={confirmingOrder}
          />
        ))}

        {streaming && <Loading label="Genie is thinking..." />}

        {error && (
          <div className="alert alert-error" role="alert">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <ChatInput onSend={onSend} disabled={streaming} />
    </div>
  );
}
