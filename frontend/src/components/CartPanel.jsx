import { Clock, Minus, Plus, ShoppingBag, Trash2, X } from "lucide-react";

export default function CartPanel({
  cart,
  etaMinutes,
  loading,
  onUpdateQty,
  onRemove,
  onClear,
  onPreviewOrder,
  previewLoading,
  isOpenMobile = false,
  onCloseMobile,
}) {
  const items = cart?.items || [];

  return (
    <aside className={`cart-panel ${isOpenMobile ? "open" : ""}`} aria-label="Shopping cart">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
          <ShoppingBag size={18} className="brand-icon" />
          <span>Your Cart</span>
        </div>
        <div style={{ display: "flex", gap: "0.4rem" }}>
          {items.length > 0 && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onClear}
              disabled={loading}
              title="Clear cart"
            >
              <Trash2 size={14} />
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              className="btn btn-secondary btn-sm mobile-cart-toggle"
              onClick={onCloseMobile}
              aria-label="Close cart"
            >
              <X size={15} />
            </button>
          )}
        </div>
      </div>

      {items.length === 0 ? (
        <div className="muted" style={{ marginTop: "2rem", textAlign: "center" }}>
          Your cart is empty. Ask Genie or browse restaurants to add dishes.
        </div>
      ) : (
        <>
          <div className="muted" style={{ fontSize: "0.84rem" }}>
            Restaurant(s):{" "}
            <strong>
              {(cart.restaurant_ids && cart.restaurant_ids.length > 0
                ? cart.restaurant_ids
                : [cart.restaurant_id]
              )
                .filter(Boolean)
                .join(", ")}
            </strong>
          </div>

          <div style={{ display: "grid", gap: "0.65rem", flex: 1, overflowY: "auto" }}>
            {items.map((item) => (
              <div
                key={item.dish_id}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: "10px",
                  padding: "0.65rem",
                  display: "grid",
                  gap: "0.35rem",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600, fontSize: "0.9rem" }}>
                  <span>{item.dish_name}</span>
                  <span>₹{Number(item.subtotal).toFixed(2)}</span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="muted" style={{ fontSize: "0.8rem" }}>
                    ₹{Number(item.unit_price).toFixed(2)} each
                  </span>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={loading}
                      onClick={() =>
                        item.quantity > 1
                          ? onUpdateQty(item.dish_id, item.quantity - 1)
                          : onRemove(item.dish_id)
                      }
                      aria-label="Decrease quantity"
                    >
                      <Minus size={12} />
                    </button>
                    <span style={{ minWidth: 20, textAlign: "center", fontWeight: 600 }}>
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={loading}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                      aria-label="Increase quantity"
                    >
                      <Plus size={12} />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.75rem", display: "grid", gap: "0.3rem", fontSize: "0.88rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span className="muted">Subtotal</span>
              <span>₹{Number(cart.total_price || 0).toFixed(2)}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span className="muted">Delivery Fee</span>
              <span>₹0.00</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: "0.96rem" }}>
              <span>Total</span>
              <span>₹{Number(cart.total_price || 0).toFixed(2)}</span>
            </div>
            {etaMinutes != null && (
              <div className="muted" style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.8rem" }}>
                <Clock size={13} /> Estimated ETA: ~{etaMinutes} mins
              </div>
            )}
          </div>

          <button
            type="button"
            className="btn"
            disabled={loading || previewLoading}
            onClick={onPreviewOrder}
          >
            {previewLoading ? "Validating..." : "Preview Order"}
          </button>
        </>
      )}
    </aside>
  );
}
