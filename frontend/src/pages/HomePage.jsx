import { useEffect, useState } from "react";
import { CheckCircle2, Database, Server, XCircle } from "lucide-react";
import Loading from "../components/Loading";
import { fetchHealth } from "../services/api";

export default function HomePage() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data);
          setError("");
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err?.response?.data?.detail ||
              err?.message ||
              "Unable to reach backend API"
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <section className="card hero">
      <h1>Welcome to Twiggy Genie</h1>
      <p>
        AI-powered food ordering assistant with dietary, allergen, budget, and
        delivery-time awareness.
      </p>

      <div>
        <h2 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>
          System Status
        </h2>
        {loading && <Loading label="Checking API & MongoDB health..." />}

        {!loading && error && (
          <div className="status-pill status-error" role="alert">
            <XCircle size={16} />
            <span>Backend unreachable: {error}</span>
          </div>
        )}

        {!loading && health && (
          <div className="status-row">
            <span className="status-pill">
              <Server size={16} />
              API:{" "}
              <strong className={health.status === "ok" ? "status-ok" : "status-error"}>
                {health.status}
              </strong>
            </span>
            <span className="status-pill">
              <Database size={16} />
              MongoDB:{" "}
              <strong
                className={
                  health.database === "connected" ? "status-ok" : "status-error"
                }
              >
                {health.database}
              </strong>
            </span>
            <span className="status-pill">
              <CheckCircle2 size={16} className="status-ok" />
              Environment: <strong>{health.environment}</strong>
            </span>
          </div>
        )}
      </div>
    </section>
  );
}
