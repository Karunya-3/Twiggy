import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Send } from "lucide-react";

export default function ChatInput({ onSend, disabled = false }) {
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [voiceError, setVoiceError] = useState("");
  const recognitionRef = useRef(null);

  const SpeechRecognition =
    typeof window !== "undefined"
      ? window.SpeechRecognition || window.webkitSpeechRecognition
      : null;

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore cleanup errors
        }
      }
    };
  }, []);

  const toggleVoice = () => {
    setVoiceError("");
    if (!SpeechRecognition) {
      setVoiceError("Voice input is not supported in this browser.");
      return;
    }

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
      }
      setText(transcript);
    };

    recognition.onerror = (event) => {
      setVoiceError(
        event.error === "not-allowed"
          ? "Microphone permission denied."
          : `Voice error: ${event.error}`
      );
      setListening(false);
    };

    recognition.onend = () => {
      setListening(false);
    };

    recognitionRef.current = recognition;
    setListening(true);
    recognition.start();
  };

  const submit = (e) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
    }
    onSend(trimmed);
    setText("");
  };

  return (
    <div>
      {voiceError && (
        <div className="muted" style={{ fontSize: "0.78rem", color: "var(--error)", marginTop: "0.4rem" }}>
          {voiceError}
        </div>
      )}
      <form className="chat-input-bar" onSubmit={submit}>
        <input
          type="text"
          className="input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={listening ? "Listening... speak your order" : "Ask Genie for dishes, restaurants, or order status..."}
          disabled={disabled}
          aria-label="Chat message"
        />
        <button
          type="button"
          className={`btn btn-sm ${listening ? "btn-danger" : "btn-secondary"}`}
          onClick={toggleVoice}
          disabled={disabled}
          title={listening ? "Stop voice input" : "Start voice input"}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
        >
          {listening ? <MicOff size={17} /> : <Mic size={17} />}
        </button>
        <button type="submit" className="btn" disabled={disabled || !text.trim()}>
          <Send size={17} />
          Send
        </button>
      </form>
    </div>
  );
}
