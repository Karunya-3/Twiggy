import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, MapPin, UserPlus, UtensilsCrossed } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { extractErrorMessage } from "../services/api";

const DIETS = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "shellfish", "egg", "tree_nut"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

function getPasswordIssues(password) {
  const issues = [];
  if (password.length < 8) issues.push("at least 8 characters");
  if (!/[a-z]/.test(password)) issues.push("one lowercase letter (a-z)");
  if (!/[A-Z]/.test(password)) issues.push("one uppercase letter (A-Z)");
  if (!/[0-9]/.test(password)) issues.push("one number (0-9)");
  return issues;
}

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    confirmPassword: "",
    address: "",
    city: "Bengaluru",
    lat: null,
    lng: null,
    diet: "veg",
    allergens: [],
    default_budget: "500",
  });
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleUseCurrentLocation = () => {
    setError("");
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

  const passwordIssues = getPasswordIssues(form.password);
  const passwordsMismatch = Boolean(form.confirmPassword) && form.password !== form.confirmPassword;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!form.name.trim()) {
      setError("Full Name is required.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      setError("Please enter a valid email address.");
      return;
    }
    if (passwordIssues.length > 0) {
      setError(`Password must include: ${passwordIssues.join(", ")}.`);
      return;
    }
    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (!form.city.trim()) {
      setError("City is required.");
      return;
    }
    if (form.default_budget !== "" && (Number.isNaN(Number(form.default_budget)) || Number(form.default_budget) < 0)) {
      setError("Default budget must be 0 or greater.");
      return;
    }

    setSubmitting(true);
    try {
      await register({
        name: form.name.trim(),
        email: form.email.trim(),
        password: form.password,
        address: form.address.trim(),
        city: form.city,
        lat: form.lat,
        lng: form.lng,
        diet: form.diet,
        allergens: form.allergens,
        default_budget: form.default_budget ? Number(form.default_budget) : null,
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(extractErrorMessage(err, "Registration failed."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="centered-page">
      <div className="auth-card" style={{ maxWidth: 560 }}>
        <div className="auth-brand">
          <UtensilsCrossed size={24} className="brand-icon" />
          <span>Create your Twiggy Genie account</span>
        </div>
        <p className="muted">
          Set your dietary and allergen profile so Genie only recommends safe dishes.
        </p>

        <form className="form-grid" onSubmit={handleSubmit}>
          {error && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} />
              <span>{error}</span>
            </div>
          )}

          <div className="form-row-2">
            <div className="field">
              <label htmlFor="reg-name">Full Name</label>
              <input
                id="reg-name"
                className="input"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="reg-email">Email</label>
              <input
                id="reg-email"
                type="email"
                className="input"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="form-row-2">
            <div className="field">
              <label htmlFor="reg-pass">Password</label>
              <input
                id="reg-pass"
                type="password"
                className="input"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                placeholder="8+ chars, upper, lower, digit"
                required
              />
              {form.password && passwordIssues.length > 0 && (
                <span style={{ color: "var(--error)", fontSize: "0.8rem", marginTop: "0.25rem" }}>
                  Missing: {passwordIssues.join(", ")}.
                </span>
              )}
            </div>
            <div className="field">
              <label htmlFor="reg-confirm">Confirm Password</label>
              <input
                id="reg-confirm"
                type="password"
                className="input"
                value={form.confirmPassword}
                onChange={(e) => setForm({ ...form, confirmPassword: e.target.value })}
                required
              />
              {passwordsMismatch && (
                <span style={{ color: "var(--error)", fontSize: "0.8rem", marginTop: "0.25rem" }}>
                  Passwords do not match.
                </span>
              )}
            </div>
          </div>

          <div className="form-row-2">
            <div className="field">
              <label htmlFor="reg-city">City</label>
              <select
                id="reg-city"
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
              <label htmlFor="reg-budget">Default Budget (₹)</label>
              <input
                id="reg-budget"
                type="number"
                min="0"
                className="input"
                value={form.default_budget}
                onChange={(e) => setForm({ ...form, default_budget: e.target.value })}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="reg-address">Delivery Address</label>
            <input
              id="reg-address"
              className="input"
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              placeholder="Street, Area, Landmark"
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
                  ? `GPS: ${form.lat}, ${form.lng}`
                  : "Optional (uses city center if not set)"}
              </span>
            </div>
          </div>

          <div className="field">
            <label htmlFor="reg-diet">Dietary Preference</label>
            <select
              id="reg-diet"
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
            <label>Allergens to Exclude</label>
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

          <button type="submit" className="btn" disabled={submitting}>
            <UserPlus size={18} />
            {submitting ? "Creating account..." : "Create Account"}
          </button>
        </form>

        <p className="muted" style={{ marginTop: "1.25rem", textAlign: "center" }}>
          Already have an account?{" "}
          <Link to="/login" style={{ color: "var(--accent)", fontWeight: 600 }}>
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
