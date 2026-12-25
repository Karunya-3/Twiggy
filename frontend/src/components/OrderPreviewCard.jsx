import { Check, Clock, MapPin, ShieldAlert, X } from "lucide-react";

export default function OrderPreviewCard({
  preview,
  onConfirm,
  onCancel,
  confirming = false,
  disabled = false,
}) {
  if (!preview) return null;

  return (
    <div className="card" style={{ marginTop: "0.6rem", borderColor: "var(--accent)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <strong style={{ fontSize: "1rem" }}>Order Preview</strong>
        <span className="badge badge-warn">Awaiting Confirmation</span>
      </div>

      <div className="muted" style={{ marginTop: "0.4rem", fontSize: "0.85rem" }}>
        Restaurant(s):{" "}
        <strong>
          {(preview.restaurant_ids && preview.restaurant_ids.length > 0
            ? preview.restaurant_ids
            : [preview.restaurant_id]
          )
            .filter(Boolean)
            .join(", ")}
        </strong>
      </div>

      <div style={{ marginTop: "0.65rem", display: "grid", gap: "0.35rem" }}>
        {(preview.items || []).map((item) => (
          <div
            key={item.dish_id}
            style={{ display: "flex", justifyContent: "space-between", fontSize: "0.88rem" }}
          >
            <span>
              {item.quantity}x {item.dish_name}
            </span>
            <span>₹{Number(item.subtotal).toFixed(2)}</span>
          </div>
        ))}
      </div>

      <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "0.65rem 0" }} />

      <div style={{ display: "grid", gap: "0.25rem", fontSize: "0.86rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span className="muted">Delivery Fee</span>
          <span>₹0.00</span>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
          <span>Total</span>
          <span>₹{Number(preview.total_amount ?? preview.total_price ?? 0).toFixed(2)}</span>
        </div>
      </div>

      <div className="muted" style={{ marginTop: "0.6rem", fontSize: "0.82rem", display: "grid", gap: "0.25rem" }}>
        <span style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <MapPin size={14} /> {preview.delivery_address}
        </span>
        {preview.estimated_eta_minutes != null && (
          <span style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
            <Clock size={14} /> Estimated arrival: ~{preview.estimated_eta_minutes} mins
          </span>
        )}
        <span style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <ShieldAlert size={14} /> Expires: {new Date(preview.expires_at).toLocaleTimeString()}
        </span>
      </div>

      <div style={{ display: "flex", gap: "0.6rem", marginTop: "0.85rem" }}>
        <button
          type="button"
          className="btn btn-sm"
          disabled={confirming || disabled}
          onClick={() => onConfirm(preview.confirmation_id, preview.delivery_address)}
        >
          <Check size={15} />
          {confirming ? "Placing..." : "Approve & Place Order"}
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={confirming}
          onClick={onCancel}
        >
          <X size={15} />
          Cancel
        </button>
      </div>
    </div>
  );
}
