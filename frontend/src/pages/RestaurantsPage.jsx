import { useCallback, useEffect, useState } from "react";
import { AlertCircle, ArrowLeft, CheckCircle2, CloudSun, Plus, Search } from "lucide-react";
import DishCard from "../components/DishCard";
import Loading from "../components/Loading";
import RestaurantCard from "../components/RestaurantCard";
import { useAuth } from "../context/AuthContext";
import { cartApi, extractErrorMessage, restaurantsApi, suggestionsApi } from "../services/api";

export default function RestaurantsPage() {
  const { user } = useAuth();
  const [city, setCity] = useState(user?.city || "");
  const [cuisine, setCuisine] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [restaurants, setRestaurants] = useState([]);
  const [selectedRest, setSelectedRest] = useState(null);
  const [menuDishes, setMenuDishes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [addingDishId, setAddingDishId] = useState(null);
  const [suggestionsData, setSuggestionsData] = useState(null);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  useEffect(() => {
    suggestionsApi
      .get(4)
      .then(setSuggestionsData)
      .catch(() => {});
  }, []);

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await restaurantsApi.search({
        city: city || undefined,
        cuisine: cuisine || undefined,
        is_open: onlyOpen ? true : undefined,
        limit: 30,
      });
      setRestaurants(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load restaurants."));
    } finally {
      setLoading(false);
    }
  }, [city, cuisine, onlyOpen]);

  useEffect(() => {
    loadRestaurants();
  }, [loadRestaurants]);

  const openMenu = async (rest) => {
    setSelectedRest(rest);
    setLoading(true);
    setError("");
    try {
      const data = await restaurantsApi.getMenu(rest.id, { limit: 50 });
      setMenuDishes(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load menu."));
    } finally {
      setLoading(false);
    }
  };

  const handleAddToCart = async (dishId) => {
    setAddingDishId(dishId);
    setError("");
    setToast("");
    try {
      const cart = await cartApi.addItem(dishId, 1);
      setToast(`Added to cart. Current total: ₹${Number(cart.total_price).toFixed(2)}`);
    } catch (err) {
      setError(extractErrorMessage(err, "Could not add dish to cart."));
    } finally {
      setAddingDishId(null);
    }
  };

  return (
    <div className="page-container">
      {!selectedRest ? (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", marginBottom: "1.25rem", alignItems: "center" }}>
            <h1 style={{ fontSize: "1.35rem", marginRight: "auto" }}>Restaurants</h1>
            <input
              className="input"
              style={{ width: 160 }}
              placeholder="City"
              value={city}
              onChange={(e) => setCity(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 160 }}
              placeholder="Cuisine"
              value={cuisine}
              onChange={(e) => setCuisine(e.target.value)}
            />
            <label style={{ display: "flex", alignItems: "center", gap: "0.4rem", fontSize: "0.9rem" }}>
              <input
                type="checkbox"
                checked={onlyOpen}
                onChange={(e) => setOnlyOpen(e.target.checked)}
              />
              Open only
            </label>
            <button type="button" className="btn btn-sm" onClick={loadRestaurants}>
              <Search size={15} /> Search
            </button>
          </div>

          {error && (
            <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
              <AlertCircle size={18} /> <span>{error}</span>
            </div>
          )}

          {suggestionsData?.suggestions?.length > 0 && (
            <div className="card" style={{ marginBottom: "1.25rem", background: "var(--accent-soft)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                <CloudSun size={18} className="brand-icon" />
                <span>{suggestionsData.headline}</span>
              </div>
              <div className="chip-group">
                {suggestionsData.suggestions.map((s) => (
                  <button
                    key={s.dish_id}
                    type="button"
                    className="chip"
                    onClick={() => handleAddToCart(s.dish_id)}
                    disabled={addingDishId === s.dish_id}
                  >
                    <Plus size={12} style={{ verticalAlign: "middle" }} /> {s.dish_name} (₹{s.price})
                  </button>
                ))}
              </div>
            </div>
          )}

          {loading ? (
            <Loading label="Loading restaurants..." />
          ) : restaurants.length === 0 ? (
            <div className="card muted">No matching restaurants found.</div>
          ) : (
            <div className="cards-grid">
              {restaurants.map((r) => (
                <RestaurantCard key={r.id} restaurant={r} onSelect={openMenu} />
              ))}
            </div>
          )}
        </>
      ) : (
        <>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setSelectedRest(null);
              setMenuDishes([]);
              setToast("");
              setError("");
            }}
            style={{ marginBottom: "1rem" }}
          >
            <ArrowLeft size={15} /> Back to Restaurants
          </button>

          <div style={{ marginBottom: "1rem" }}>
            <h1 style={{ fontSize: "1.35rem" }}>{selectedRest.name}</h1>
            <p className="muted">
              {selectedRest.cuisine} &bull; {selectedRest.city} &bull; {selectedRest.open_hours}
            </p>
          </div>

          {toast && (
            <div className="alert alert-ok" style={{ marginBottom: "1rem" }}>
              <CheckCircle2 size={18} /> <span>{toast}</span>
            </div>
          )}
          {error && (
            <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
              <AlertCircle size={18} /> <span>{error}</span>
            </div>
          )}

          {suggestionsData?.suggestions?.length > 0 && (
            <div className="card" style={{ marginBottom: "1.25rem", background: "var(--accent-soft)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                <CloudSun size={18} className="brand-icon" />
                <span>{suggestionsData.headline}</span>
              </div>
              <div className="chip-group">
                {suggestionsData.suggestions.map((s) => (
                  <button
                    key={s.dish_id}
                    type="button"
                    className="chip"
                    onClick={() => handleAddToCart(s.dish_id)}
                    disabled={addingDishId === s.dish_id}
                  >
                    <Plus size={12} style={{ verticalAlign: "middle" }} /> {s.dish_name} (₹{s.price})
                  </button>
                ))}
              </div>
            </div>
          )}

          {loading ? (
            <Loading label="Loading menu..." />
          ) : (
            <div className="cards-grid">
              {menuDishes.map((d) => (
                <DishCard
                  key={d.id}
                  dish={d}
                  onAdd={handleAddToCart}
                  adding={addingDishId === d.id}
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
