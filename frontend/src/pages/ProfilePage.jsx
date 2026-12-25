import { useState } from "react";
import { AlertCircle, CheckCircle2, MapPin, Save, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { extractErrorMessage } from "../services/api";

const DIETS = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "shellfish", "egg", "tree_nut"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function ProfilePage() {
  const { user, updateProfile } = useAuth();
  const [form, setForm] = useState({
    address: user?.address || "",
    city: user?.city || "Bengaluru",
    lat: user?.lat ?? null,
    lng: user?.lng ?? null,
    diet: user?.diet || "veg",
    allergens: user?.allergens || [],
    default_budget: user?.default_budget ?? "",
  });
  const [locating, setLocating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [savedMsg, setSavedMsg] = useState("");

  const handleUseCurrentLocation = () => {
    setError("");
    setSavedMsg("");
    if (!navigator.geolocation) {
      setError("Geolocation is not supported by your browser.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setForm((prev) => ({
          ...prev,
          lat: Number(pos.coords.latitude.toFixed(5)),
          lng: Number(pos.coords.longitude.toFixed(5)),
        }));
        setLocating(false);
      },
      (geoErr) => {
        setError(geoErr.message || "Unable to retrieve your current location.");
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const toggleAllergen = (item) => {
    setForm((prev) => ({
      ...prev,
      allergens: prev.allergens.includes(item)
        ? prev.allergens.filter((a) => a !== item)
        : [...prev.allergens, item],
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSavedMsg("");
    setSaving(true);
    try {
      await updateProfile({
        address: form.address.trim(),
        city: form.city,
        lat: form.lat,
        lng: form.lng,
        diet: form.diet,
        allergens: form.allergens,
        default_budget: form.default_budget === "" ? null : Number(form.default_budget),
      });
      setSavedMsg("Profile updated. New safety rules apply to future orders.");
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update profile."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page-container">
      <div className="card" style={{ maxWidth: 640 }}>
        <h1 style={{ fontSize: "1.35rem", marginBottom: "0.35rem" }}>Profile & Safety Settings</h1>
        <p className="muted">Signed in as {user?.email}</p>

        <div className="alert alert-warn" style={{ marginTop: "1rem" }}>
          <ShieldCheck size={18} />
          <span>
            Changes to dietary and allergen safety preferences apply to future ordering
            operations and are strictly validated by the backend.
          </span>
        </div>

        <form className="form-grid" onSubmit={handleSubmit}>
          {error && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} />
              <span>{error}</span>
            </div>
          )}
          {savedMsg && (
            <div className="alert alert-ok" role="status">
              <CheckCircle2 size={18} />
              <span>{savedMsg}</span>
            </div>
          )}

          <div className="form-row-2">
            <div className="field">
              <label htmlFor="prof-city">City</label>
              <select
                id="prof-city"
                className="select"
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="prof-budget">Default Budget (₹)</label>
              <input
                id="prof-budget"
                type="number"
                min="0"
                className="input"
                value={form.default_budget}
                onChange={(e) => setForm({ ...form, default_budget: e.target.value })}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="prof-address">Delivery Address</label>
            <input
              id="prof-address"
              className="input"
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
            />
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginTop: "0.45rem" }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleUseCurrentLocation}
                disabled={locating}
              >
                <MapPin size={14} />
                {locating ? "Locating..." : "Use Current Location"}
              </button>
              <span className="muted" style={{ fontSize: "0.8rem" }}>
                {form.lat != null && form.lng != null
                  ? `Coordinates: ${form.lat}, ${form.lng}`
                  : "Using city-center coordinates by default"}
              </span>
            </div>
          </div>

          <div className="field">
            <label htmlFor="prof-diet">Diet Preference</label>
            <select
              id="prof-diet"
              className="select"
              value={form.diet}
              onChange={(e) => setForm({ ...form, diet: e.target.value })}
            >
              {DIETS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Allergens</label>
            <div className="chip-group">
              {ALLERGENS.map((a) => (
                <button
                  key={a}
                  type="button"
                  className={`chip ${form.allergens.includes(a) ? "selected" : ""}`}
                  onClick={() => toggleAllergen(a)}
                >
                  {a.replace("_", " ")}
                </button>
              ))}
            </div>
          </div>

          <button type="submit" className="btn" disabled={saving}>
            <Save size={18} />
            {saving ? "Saving..." : "Save Preferences"}
          </button>
        </form>
      </div>
    </div>
  );
}
