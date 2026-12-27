import { useCallback, useEffect, useRef, useState } from "react";
import { ShoppingBag, Volume2, VolumeX } from "lucide-react";
import CartPanel from "../components/CartPanel";
import ChatWindow from "../components/ChatWindow";
import { useAuth } from "../context/AuthContext";
import {
  agentApi,
  cartApi,
  extractErrorMessage,
  ordersApi,
  restaurantsApi,
} from "../services/api";

function formatConversationMessages(conv) {
  return (conv?.messages || [])
    .filter((m) => m.role === "user" || (m.role === "assistant" && m.content))
    .map((m) => ({
      role: m.role,
      content: m.content,
    }));
}

export default function GenieDashboardPage({
  conversationId,
  initialConversation,
  onConversationCreated,
  onConversationUpdated,
  reloadTrigger,
}) {
  const { user } = useAuth();
  const [messages, setMessages] = useState([]);
  const justCreatedCidRef = useRef(null);
  const [streaming, setStreaming] = useState(false);
  const [chatError, setChatError] = useState("");
  const [cart, setCart] = useState(null);
  const [cartEta, setCartEta] = useState(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [confirmingOrder, setConfirmingOrder] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(false);

  useEffect(() => {
    return () => {
      if (typeof window !== "undefined" && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const speakText = useCallback(
    (rawText) => {
      if (!voiceReplyEnabled || typeof window === "undefined" || !window.speechSynthesis || !rawText) {
        return;
      }
      window.speechSynthesis.cancel();
      const plain = String(rawText).replace(/\*\*/g, "");
      const utterance = new SpeechSynthesisUtterance(plain);
      utterance.lang = "en-IN";
      utterance.rate = 1.2;
      window.speechSynthesis.speak(utterance);
    },
    [voiceReplyEnabled]
  );

  const loadCart = useCallback(async () => {
    try {
      const c = await cartApi.view();
      setCart(c);
      if (c?.restaurant_id) {
        const rest = await restaurantsApi.getOne(c.restaurant_id);
        setCartEta(rest?.estimated_eta?.eta_minutes ?? null);
      } else {
        setCartEta(null);
      }
    } catch {
      // ignore initial cart load error
    }
  }, []);

  useEffect(() => {
    loadCart();
  }, [loadCart]);

  useEffect(() => {
    if (!conversationId) {
      justCreatedCidRef.current = null;
      setMessages([]);
      setChatError("");
      return;
    }
    if (justCreatedCidRef.current === conversationId) {
      justCreatedCidRef.current = null;
      return;
    }
    setChatError("");
    if (initialConversation?.conversation_id === conversationId) {
      const cached = formatConversationMessages(initialConversation);
      if (cached.length > 0) {
        setMessages(cached);
      }
    }
    let active = true;
    agentApi
      .getConversation(conversationId)
      .then((conv) => {
        if (!active) return;
        setMessages(formatConversationMessages(conv));
      })
      .catch((err) => {
        if (active) {
          setChatError(extractErrorMessage(err, "Unable to load conversation."));
        }
      });
    return () => {
      active = false;
    };
  }, [conversationId, reloadTrigger]);

  const handleSend = async (text) => {
    setChatError("");
    setMessages((prev) => [
      ...prev,
      { role: "user", content: text },
      { role: "assistant", content: "", traces: [], isClarification: false, preview: null },
    ]);
    setStreaming(true);

    let activeCid = conversationId;
    let assistantReplyText = "";
    try {
      await agentApi.streamChat({
        message: text,
        conversationId,
        onEvent: (evt) => {
          const { type, data } = evt;
          if (data?.conversation_id && !activeCid) {
            activeCid = data.conversation_id;
            justCreatedCidRef.current = activeCid;
            onConversationCreated?.(activeCid);
          }
          const nowTime = new Date().toLocaleTimeString();

          setMessages((prev) => {
            const copy = [...prev];
            const last = { ...copy[copy.length - 1] };
            const traces = [...(last.traces || [])];

            if (type === "tool_call_started") {
              traces.push({
                tool: data.tool,
                status: "running",
                timestamp: nowTime,
              });
              last.traces = traces;
            } else if (type === "tool_call_completed") {
              const idx = traces.findLastIndex(
                (t) => t.tool === data.tool && t.status === "running"
              );
              if (idx >= 0) {
                traces[idx] = {
                  ...traces[idx],
                  status: "completed",
                  result: data.result,
                  timestamp: nowTime,
                };
              }
              last.traces = traces;
            } else if (type === "tool_call_failed") {
              const idx = traces.findLastIndex(
                (t) => t.tool === data.tool && t.status === "running"
              );
              if (idx >= 0) {
                traces[idx] = {
                  ...traces[idx],
                  status: "failed",
                  error: data.error,
                  timestamp: nowTime,
                };
              } else {
                traces.push({
                  tool: data.tool || "tool",
                  status: "failed",
                  error: data.error,
                  timestamp: nowTime,
                });
              }
              last.traces = traces;
            } else if (type === "clarification_required") {
              last.isClarification = true;
            } else if (type === "cart_updated") {
              setCart(data.cart);
            } else if (type === "order_preview_created") {
              last.preview = data.preview;
              last.previewConsumed = false;
            } else if (type === "order_placed") {
              last.previewConsumed = true;
              loadCart();
            } else if (type === "assistant_chunk") {
              const chunk = data.text || "";
              assistantReplyText += chunk;
              last.content = (last.content || "") + chunk;
            }

            copy[copy.length - 1] = last;
            return copy;
          });
        },
      });
      await loadCart();
      onConversationCreated?.(activeCid);
      speakText(assistantReplyText);
    } catch (err) {
      setChatError(extractErrorMessage(err, "Unable to reach Genie."));
    } finally {
      setStreaming(false);
      onConversationUpdated?.();
    }
  };

  const handleUpdateQty = async (dishId, qty) => {
    setCartLoading(true);
    setChatError("");
    try {
      const updated = await cartApi.updateItem(dishId, qty);
      setCart(updated);
    } catch (err) {
      setChatError(extractErrorMessage(err, "Failed to update cart."));
    } finally {
      setCartLoading(false);
    }
  };

  const handleRemoveItem = async (dishId) => {
    setCartLoading(true);
    try {
      const updated = await cartApi.removeItem(dishId);
      setCart(updated);
    } catch (err) {
      setChatError(extractErrorMessage(err, "Failed to remove item."));
    } finally {
      setCartLoading(false);
    }
  };

  const handleClearCart = async () => {
    setCartLoading(true);
    try {
      const updated = await cartApi.clear();
      setCart(updated);
      setCartEta(null);
    } catch (err) {
      setChatError(extractErrorMessage(err, "Failed to clear cart."));
    } finally {
      setCartLoading(false);
    }
  };

  const handlePreviewOrderFromCart = async () => {
    setPreviewLoading(true);
    setChatError("");
    try {
      const cfm = await cartApi.confirm();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Please review your order preview below and approve to place it.",
          preview: {
            ...cfm,
            total_amount: cfm.total_price,
            delivery_address: user?.address || user?.city || "",
            estimated_eta_minutes: cartEta,
          },
          previewConsumed: false,
        },
      ]);
      setMobileCartOpen(false);
    } catch (err) {
      setChatError(extractErrorMessage(err, "Unable to generate order preview."));
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleConfirmPreview = async (confirmationId, deliveryAddress) => {
    setConfirmingOrder(true);
    setChatError("");
    try {
      const order = await ordersApi.create(confirmationId, deliveryAddress);
      setMessages((prev) => [
        ...prev.map((m) => (m.preview?.confirmation_id === confirmationId ? { ...m, previewConsumed: true } : m)),
        {
          role: "assistant",
          content: `Order ${order.order_id} placed! Status: ${order.status}. You can track it in My Orders.`,
        },
      ]);
      await loadCart();
    } catch (err) {
      setChatError(extractErrorMessage(err, "Order placement failed."));
    } finally {
      setConfirmingOrder(false);
    }
  };

  const handleCancelPreview = () => {
    setMessages((prev) =>
      prev.map((m) => (m.preview ? { ...m, previewConsumed: true } : m))
    );
  };

  const cartCount = (cart?.items || []).reduce((sum, i) => sum + i.quantity, 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", flex: 1, minHeight: 0 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "flex-end",
          gap: "0.5rem",
          padding: "0.5rem 1.25rem 0",
        }}
      >
        <button
          type="button"
          className={`btn btn-sm ${voiceReplyEnabled ? "" : "btn-secondary"}`}
          onClick={() => {
            if (voiceReplyEnabled && window.speechSynthesis) {
              window.speechSynthesis.cancel();
            }
            setVoiceReplyEnabled((v) => !v);
          }}
          title="Toggle spoken Genie replies"
        >
          {voiceReplyEnabled ? <Volume2 size={15} /> : <VolumeX size={15} />}
          {voiceReplyEnabled ? "Voice On" : "Voice Off"}
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-sm mobile-cart-toggle"
          onClick={() => setMobileCartOpen(true)}
        >
          <ShoppingBag size={15} />
          Cart ({cartCount})
        </button>
      </div>

      <div className="workspace-grid">
        <ChatWindow
          messages={messages}
          streaming={streaming}
          error={chatError}
          onSend={handleSend}
          onConfirmPreview={handleConfirmPreview}
          onCancelPreview={handleCancelPreview}
          confirmingOrder={confirmingOrder}
        />

        <CartPanel
          cart={cart}
          etaMinutes={cartEta}
          loading={cartLoading}
          onUpdateQty={handleUpdateQty}
          onRemove={handleRemoveItem}
          onClear={handleClearCart}
          onPreviewOrder={handlePreviewOrderFromCart}
          previewLoading={previewLoading}
          isOpenMobile={mobileCartOpen}
          onCloseMobile={() => setMobileCartOpen(false)}
        />
      </div>
    </div>
  );
}
