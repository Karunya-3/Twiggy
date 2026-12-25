import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Clock, Package, XCircle } from "lucide-react";
import Loading from "../components/Loading";
import { extractErrorMessage, ordersApi } from "../services/api";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export default function OrdersPage() {
  const [orders, setOrders] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [cancelling, setCancelling] = useState(false);

  const loadOrders = useCallback(async () => {
    try {
      const data = await ordersApi.list({ limit: 20 });
      setOrders(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load orders."));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTracking = useCallback(async (orderId) => {
    try {
      const data = await ordersApi.track(orderId);
      setSelected(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to track order."));
    }
  }, []);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  // Controlled polling while selected order is active
  useEffect(() => {
    const status = selected?.order?.status;
    if (!selected?.order?.order_id || status === "DELIVERED" || status === "CANCELLED") {
      return undefined;
    }
    const timer = setInterval(() => {
      loadTracking(selected.order.order_id);
      loadOrders();
    }, 3000);
    return () => clearInterval(timer);
  }, [selected, loadTracking, loadOrders]);

  const handleCancel = async (orderId) => {
    setCancelling(true);
    setError("");
    try {
      await ordersApi.cancel(orderId);
      await loadTracking(orderId);
      await loadOrders();
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to cancel order."));
    } finally {
      setCancelling(false);
    }
  };

  return (
    <div className="page-container">
      <h1 style={{ fontSize: "1.35rem", marginBottom: "1rem" }}>My Orders</h1>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
          <AlertCircle size={18} /> <span>{error}</span>
        </div>
      )}

      {loading ? (
        <Loading label="Loading your orders..." />
      ) : orders.length === 0 ? (
        <div className="card muted">You haven't placed any orders yet.</div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "1rem" }}>
          <div style={{ display: "grid", gap: "0.75rem", alignContent: "start" }}>
            {orders.map((o) => (
              <div
                key={o.order_id}
                className="card"
                style={{
                  cursor: "pointer",
                  borderColor:
                    selected?.order?.order_id === o.order_id ? "var(--accent)" : "var(--border)",
                }}
                onClick={() => loadTracking(o.order_id)}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{o.order_id}</strong>
                  <span
                    className={`badge ${
                      o.status === "DELIVERED"
                        ? "badge-ok"
                        : o.status === "CANCELLED"
                          ? "badge-error"
                          : "badge-warn"
                    }`}
                  >
                    {o.status}
                  </span>
                </div>
                <div className="muted" style={{ fontSize: "0.84rem", marginTop: "0.3rem" }}>
                  Restaurant: {o.restaurant_id} &bull; ₹{Number(o.total_price).toFixed(2)}
                </div>
                <div className="muted" style={{ fontSize: "0.78rem", marginTop: "0.2rem" }}>
                  {new Date(o.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>

          {selected && (
            <div className="card" style={{ alignSelf: "start" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                  <Package size={18} className="brand-icon" />
                  <strong>Tracking {selected.order.order_id}</strong>
                </div>
                <span className="badge">{selected.order.status}</span>
              </div>

              <div className="muted" style={{ fontSize: "0.84rem", marginTop: "0.4rem" }}>
                Restaurant: {selected.order.restaurant_id} &bull; Last updated:{" "}
                {new Date(selected.order.updated_at).toLocaleTimeString()}
              </div>

              <div style={{ marginTop: "0.75rem", display: "grid", gap: "0.25rem", fontSize: "0.88rem" }}>
                {selected.order.items.map((item) => (
                  <div key={item.dish_id} style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>
                      {item.quantity}x {item.dish_name}
                    </span>
                    <span>₹{Number(item.subtotal).toFixed(2)}</span>
                  </div>
                ))}
              </div>

              <div style={{ marginTop: "1rem", display: "grid", gap: "0.45rem" }}>
                <strong style={{ fontSize: "0.88rem" }}>Progress</strong>
                {selected.order.status === "CANCELLED" ? (
                  <div className="alert alert-error">
                    <XCircle size={16} /> <span>Order Cancelled</span>
                  </div>
                ) : (
                  STEPS.map((step) => {
                    const currentIdx = STEPS.indexOf(selected.order.status);
                    const done = STEPS.indexOf(step) <= currentIdx;
                    return (
                      <div
                        key={step}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: "0.5rem",
                          fontSize: "0.85rem",
                          color: done ? "var(--text)" : "var(--text-muted)",
                          fontWeight: done ? 600 : 400,
                        }}
                      >
                        {done ? (
                          <CheckCircle2 size={15} className="status-ok" />
                        ) : (
                          <Clock size={15} />
                        )}
                        <span>{step.replaceAll("_", " ")}</span>
                      </div>
                    );
                  })
                )}
              </div>

              <div style={{ marginTop: "1rem", display: "grid", gap: "0.35rem" }}>
                <strong style={{ fontSize: "0.88rem" }}>Timeline</strong>
                {(selected.events || []).map((ev, idx) => (
                  <div key={idx} className="muted" style={{ fontSize: "0.8rem" }}>
                    [{new Date(ev.created_at).toLocaleTimeString()}]{" "}
                    <strong>{ev.status}</strong>: {ev.message}
                  </div>
                ))}
              </div>

              {["PLACED", "ACCEPTED"].includes(selected.order.status) && (
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  style={{ marginTop: "1rem" }}
                  disabled={cancelling}
                  onClick={() => handleCancel(selected.order.order_id)}
                >
                  {cancelling ? "Cancelling..." : "Cancel Order"}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
