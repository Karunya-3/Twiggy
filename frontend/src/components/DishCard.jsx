import { AlertTriangle, Clock, Flame, Plus } from "lucide-react";

export default function DishCard({ dish, onAdd, adding = false }) {
  const isUnknownAllergen = dish.allergen_status !== "known_allergens";
  const blocked = dish.safe_for_user === false;

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <h4 style={{ fontSize: "0.98rem" }}>{dish.name}</h4>
        <strong>₹{dish.price}</strong>
      </div>

      <div className="chip-group">
        <span className="badge">{dish.veg_type}</span>
        {dish.jain_friendly && <span className="badge badge-ok">Jain-friendly</span>}
        <span className="badge">
          <Flame size={12} /> Spice {dish.spice_level}/5
        </span>
        <span className="badge">
          <Clock size={12} /> {dish.prep_minutes}m prep
        </span>
      </div>

      {isUnknownAllergen ? (
        <div className="alert alert-warn" style={{ padding: "0.45rem 0.65rem", fontSize: "0.78rem" }}>
          <AlertTriangle size={14} />
          <span>Allergen metadata unknown — not verified allergen-free.</span>
        </div>
      ) : (
        <div className="muted" style={{ fontSize: "0.8rem" }}>
          Allergens: {dish.allergens.join(", ")}
        </div>
      )}

      {blocked && dish.safety_reasons?.length > 0 && (
        <div className="alert alert-error" style={{ padding: "0.45rem 0.65rem", fontSize: "0.78rem" }}>
          <span>{dish.safety_reasons.join(" ")}</span>
        </div>
      )}

      {onAdd && (
        <button
          type="button"
          className="btn btn-sm"
          style={{ marginTop: "auto" }}
          disabled={adding || blocked}
          onClick={() => onAdd(dish.id)}
        >
          <Plus size={15} />
          {adding ? "Adding..." : blocked ? "Restricted" : "Add to Cart"}
        </button>
      )}
    </div>
  );
}
