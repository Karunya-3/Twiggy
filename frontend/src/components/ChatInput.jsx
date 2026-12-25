import { useState } from "react";
import { Send } from "lucide-react";

export default function ChatInput({ onSend, disabled = false }) {
  const [text, setText] = useState("");

  const submit = (e) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setText("");
  };

  return (
    <form className="chat-input-bar" onSubmit={submit}>
      <input
        type="text"
        className="input"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Ask Genie for dishes, restaurants, or order status..."
        disabled={disabled}
        aria-label="Chat message"
      />
      <button type="submit" className="btn" disabled={disabled || !text.trim()}>
        <Send size={17} />
        Send
      </button>
    </form>
  );
}
