import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Copy, Plus, ShoppingCart, Users } from "lucide-react";
import Loading from "../components/Loading";
import { useAuth } from "../context/AuthContext";
import { extractErrorMessage, groupOrdersApi, restaurantsApi } from "../services/api";

export default function GroupOrderPage() {
  const { shareToken } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [title, setTitle] = useState("Team Lunch");
  const [group, setGroup] = useState(null);
  const [participantName, setParticipantName] = useState(user?.name || "");
  const [dishes, setDishes] = useState([]);
  const [selectedDishId, setSelectedDishId] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const loadGroup = useCallback(async (tok) => {
    try {
      const data = await groupOrdersApi.get(tok);
      setGroup(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Group order not found."));
    }
  }, []);

  useEffect(() => {
    if (!shareToken) return undefined;
    setLoading(true);
    loadGroup(shareToken).finally(() => setLoading(false));
    const timer = setInterval(() => loadGroup(shareToken), 3000);
    return () => clearInterval(timer);
  }, [shareToken, loadGroup]);

  useEffect(() => {
    if (!shareToken) return;
    restaurantsApi
      .search({ city: user?.city || "Bengaluru", is_open: true, limit: 5 })
      .then((res) => {
        const firstRest = (res.items || [])[0];
        if (!firstRest) return null;
        return restaurantsApi.getMenu(firstRest.id, { available_only: true, limit: 25 });
      })
      .then((menu) => {
        if (menu?.items) {
          setDishes(menu.items);
          if (menu.items[0]) setSelectedDishId(menu.items[0].id);
        }
      })
      .catch(() => {});
  }, [shareToken, user?.city]);

  const handleCreateGroup = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const created = await groupOrdersApi.create(title.trim() || "Group Order");
      navigate(`/group/${created.share_token}`);
    } catch (err) {
      setError(extractErrorMessage(err, "Could not create group order."));
    } finally {
      setLoading(false);
    }
  };

  const handleAddItem = async (e) => {
    e.preventDefault();
    if (!participantName.trim() || !selectedDishId) return;
    setError("");
    try {
      const updated = await groupOrdersApi.addItem(shareToken, {
        participant_name: participantName.trim(),
        dish_id: selectedDishId,
        quantity: Number(quantity),
      });
      setGroup(updated);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to add item to group order."));
    }
  };

  const handleCheckout = async () => {
    setError("");
    try {
      await groupOrdersApi.checkout(shareToken);
      navigate("/");
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to move group order to cart."));
    }
  };

  const shareUrl =
    typeof window !== "undefined" && shareToken
      ? `${window.location.origin}/group/${shareToken}`
      : "";

  return (
    <div className="page-container">
      <div className="card" style={{ maxWidth: 720 }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <Users size={22} className="brand-icon" />
          <h1 style={{ fontSize: "1.35rem" }}>Group Orders</h1>
        </div>

        {error && (
          <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
            <AlertCircle size={18} /> <span>{error}</span>
          </div>
        )}

        {!shareToken ? (
          <form className="form-grid" onSubmit={handleCreateGroup}>
            <p className="muted">
              Create a shared link so friends can add their dishes to one combined order.
            </p>
            <div className="field">
              <label htmlFor="grp-title">Group Order Name</label>
              <input
                id="grp-title"
                className="input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn" disabled={loading}>
              <Users size={17} />
              {loading ? "Creating..." : "Create Shareable Group Link"}
            </button>
          </form>
        ) : loading && !group ? (
          <Loading label="Loading group order..." />
        ) : group ? (
          <div style={{ display: "grid", gap: "1rem", marginTop: "0.75rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <div>
                <h2 style={{ fontSize: "1.1rem" }}>{group.title}</h2>
                <div className="muted" style={{ fontSize: "0.85rem" }}>
                  Host: {group.host_name} &bull; Status: <strong>{group.status}</strong>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  navigator.clipboard?.writeText(shareUrl);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                }}
              >
                {copied ? <CheckCircle2 size={15} className="status-ok" /> : <Copy size={15} />}
                {copied ? "Link Copied" : "Copy Share Link"}
              </button>
            </div>

            {group.status === "OPEN" && (
              <form
                onSubmit={handleAddItem}
                style={{
                  display: "grid",
                  gap: "0.75rem",
                  padding: "1rem",
                  background: "var(--surface-alt)",
                  borderRadius: "10px",
                }}
              >
                <div className="form-row-2">
                  <div className="field">
                    <label htmlFor="part-name">Your Name</label>
                    <input
                      id="part-name"
                      className="input"
                      value={participantName}
                      onChange={(e) => setParticipantName(e.target.value)}
                      placeholder="Friend's name"
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="part-qty">Quantity</label>
                    <input
                      id="part-qty"
                      type="number"
                      min="1"
                      max="20"
                      className="input"
                      value={quantity}
                      onChange={(e) => setQuantity(e.target.value)}
                    />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="part-dish">Select Dish</label>
                  <select
                    id="part-dish"
                    className="select"
                    value={selectedDishId}
                    onChange={(e) => setSelectedDishId(e.target.value)}
                  >
                    {dishes.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} — ₹{d.price} ({d.veg_type})
                      </option>
                    ))}
                  </select>
                </div>
                <button type="submit" className="btn btn-sm">
                  <Plus size={15} /> Add Item to Group
                </button>
              </form>
            )}

            <div>
              <strong style={{ fontSize: "0.95rem" }}>
                Group Items ({group.items.length}) — Total ₹{Number(group.total_price).toFixed(2)}
              </strong>
              <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.5rem" }}>
                {group.items.length === 0 ? (
                  <p className="muted">No items added yet. Share the link with friends!</p>
                ) : (
                  group.items.map((item, idx) => (
                    <div
                      key={idx}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        padding: "0.5rem 0.75rem",
                        border: "1px solid var(--border)",
                        borderRadius: "8px",
                        fontSize: "0.88rem",
                      }}
                    >
                      <span>
                        <strong>{item.participant_name}:</strong> {item.quantity}x {item.dish_name}
                      </span>
                      <span>₹{Number(item.subtotal).toFixed(2)}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            {user?.user_id === group.host_user_id && group.status === "OPEN" && group.items.length > 0 && (
              <button type="button" className="btn" onClick={handleCheckout}>
                <ShoppingCart size={17} />
                Move Group Items to My Cart & Preview Order
              </button>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
