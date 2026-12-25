import { HelpCircle } from "lucide-react";
import OrderPreviewCard from "./OrderPreviewCard";
import ToolCallTrace from "./ToolCallTrace";

function renderInlineBold(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
}

function FormattedText({ content }) {
  const lines = String(content).split("\n");
  return (
    <div style={{ display: "grid", gap: "0.25rem" }}>
      {lines.map((line, idx) => {
        if (!line.trim()) {
          return <div key={idx} style={{ height: "0.3rem" }} />;
        }
        return <div key={idx}>{renderInlineBold(line)}</div>;
      })}
    </div>
  );
}

export default function ChatMessage({
  message,
  onConfirmPreview,
  onCancelPreview,
  confirmingOrder,
}) {
  const isUser = message.role === "user";

  return (
    <div className={`msg-row ${isUser ? "user" : "assistant"}`}>
      {!isUser && message.traces && <ToolCallTrace traces={message.traces} />}

      {message.isClarification && (
        <span className="badge badge-warn" style={{ marginBottom: "0.3rem" }}>
          <HelpCircle size={13} /> Clarification needed
        </span>
      )}

      {message.content && (
        <div className="msg-bubble">
          {isUser ? message.content : <FormattedText content={message.content} />}
        </div>
      )}

      {!isUser && message.preview && (
        <OrderPreviewCard
          preview={message.preview}
          onConfirm={onConfirmPreview}
          onCancel={onCancelPreview}
          confirming={confirmingOrder}
          disabled={message.previewConsumed}
        />
      )}
    </div>
  );
}
