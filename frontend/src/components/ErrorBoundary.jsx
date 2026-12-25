import { Component } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || "An unexpected UI error occurred.",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="error-panel" role="alert">
          <div className="brand">
            <AlertTriangle size={22} className="status-error" />
            <span>Something went wrong</span>
          </div>
          <p style={{ marginTop: "0.75rem", color: "var(--text-muted)" }}>
            {this.state.message}
          </p>
          <button
            type="button"
            className="btn"
            onClick={() => window.location.reload()}
          >
            <RotateCcw size={16} />
            Reload Page
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
