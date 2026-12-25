import { CheckCircle2, Loader2, XCircle } from "lucide-react";

const TOOL_LABELS = {
  search_restaurants: {
    running: "Searching restaurants...",
    done: (res) => `Found ${res?.total ?? res?.restaurants?.length ?? 0} matching restaurants.`,
  },
  get_menu: {
    running: "Retrieving menu & checking dietary/allergen safety...",
    done: (res) => `Loaded ${res?.dishes?.length ?? 0} dishes from ${res?.restaurant_name || "restaurant"}.`,
  },
  add_to_cart: {
    running: "Adding selected dish to cart...",
    done: (res) => `Cart updated (₹${res?.total ?? 0}).`,
  },
  view_cart: {
    running: "Checking your cart...",
    done: (res) => `Cart has ${res?.items?.length ?? 0} item(s).`,
  },
  preview_order: {
    running: "Preparing order preview...",
    done: (res) => `Order preview ready (₹${res?.total_amount ?? 0}).`,
  },
  place_order: {
    running: "Placing your order...",
    done: (res) => `Order ${res?.order_id || ""} placed.`,
  },
  track_order: {
    running: "Fetching order status...",
    done: (res) => `Order status: ${res?.order?.status || "unknown"}.`,
  },
  cancel_order: {
    running: "Cancelling order...",
    done: (res) => `Order status: ${res?.status || "CANCELLED"}.`,
  },
};

export default function ToolCallTrace({ traces }) {
  if (!traces || traces.length === 0) return null;

  return (
    <div style={{ marginBottom: "0.4rem", width: "100%" }}>
      {traces.map((t, idx) => {
        const meta = TOOL_LABELS[t.tool] || {
          running: `Running ${t.tool}...`,
          done: () => `${t.tool} completed.`,
        };
        const label =
          t.status === "running"
            ? meta.running
            : t.status === "failed"
              ? `${t.tool}: ${t.error || "failed"}`
              : meta.done(t.result);

        return (
          <div key={`${t.tool}-${idx}`} className="tool-trace-card">
            {t.status === "running" && <Loader2 size={15} className="spin" />}
            {t.status === "completed" && <CheckCircle2 size={15} className="status-ok" />}
            {t.status === "failed" && <XCircle size={15} className="status-error" />}
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600 }}>{label}</div>
              <div className="muted" style={{ fontSize: "0.74rem" }}>
                Tool: {t.tool} &bull; {t.timestamp}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
