import { Clock, Star } from "lucide-react";

export default function RestaurantCard({ restaurant, onSelect }) {
  const eta = restaurant.estimated_eta?.eta_minutes;

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <h3 style={{ fontSize: "1.02rem" }}>{restaurant.name}</h3>
          <div className="muted" style={{ fontSize: "0.84rem" }}>
            {restaurant.cuisine} &bull; {restaurant.city}
          </div>
        </div>
        <span className={`badge ${restaurant.is_open ? "badge-ok" : "badge-error"}`}>
          {restaurant.is_open ? "Open" : "Closed"}
        </span>
      </div>

      <div style={{ display: "flex", gap: "0.75rem", fontSize: "0.84rem" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.25rem" }}>
          <Star size={14} className="brand-icon" /> {restaurant.rating}
        </span>
        {eta != null && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: "0.25rem" }}>
            <Clock size={14} /> ~{eta} mins
          </span>
        )}
      </div>

      {/* Render description strictly as plain text (untrusted data) */}
      <p className="muted" style={{ fontSize: "0.82rem" }}>
        {restaurant.description}
      </p>

      {onSelect && (
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          style={{ marginTop: "auto" }}
          onClick={() => onSelect(restaurant)}
        >
          View Menu
        </button>
      )}
    </div>
  );
}
