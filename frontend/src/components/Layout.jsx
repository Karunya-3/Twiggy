import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  LogOut,
  Menu,
  MessageSquare,
  Package,
  PlusCircle,
  Store,
  User,
  Users,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function Layout({
  conversations = [],
  activeConversationId = null,
  onSelectConversation,
  onNewChat,
}) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="dashboard-shell">
      <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <NavLink to="/" className="auth-brand" style={{ marginBottom: 0 }}>
            <UtensilsCrossed size={22} className="brand-icon" />
            <span>Twiggy Genie</span>
          </NavLink>
          <button
            type="button"
            className="btn btn-secondary btn-sm mobile-cart-toggle"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={16} />
          </button>
        </div>

        <button
          type="button"
          className="btn"
          onClick={() => {
            onNewChat?.();
            navigate("/");
            setSidebarOpen(false);
          }}
        >
          <PlusCircle size={17} />
          New Chat
        </button>

        <nav className="sidebar-nav" aria-label="Main navigation">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setSidebarOpen(false)}
          >
            <MessageSquare size={17} /> Genie Chat
          </NavLink>
          <NavLink
            to="/restaurants"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setSidebarOpen(false)}
          >
            <Store size={17} /> Restaurants
          </NavLink>
          <NavLink
            to="/orders"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setSidebarOpen(false)}
          >
            <Package size={17} /> My Orders
          </NavLink>
          <NavLink
            to="/group"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setSidebarOpen(false)}
          >
            <Users size={17} /> Group Orders
          </NavLink>
          <NavLink
            to="/profile"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setSidebarOpen(false)}
          >
            <User size={17} /> Profile
          </NavLink>
        </nav>

        <div className="recent-list">
          <div className="recent-title">Recent Conversations</div>
          {conversations.length === 0 ? (
            <span className="muted" style={{ fontSize: "0.8rem", paddingLeft: "0.5rem" }}>
              No conversations yet
            </span>
          ) : (
            conversations.map((c) => {
              const firstUserMsg = (c.messages || []).find((m) => m.role === "user" && m.content);
              const firstAssistantMsg = (c.messages || []).find(
                (m) => m.role === "assistant" && m.content
              );
              const label =
                firstUserMsg?.content?.trim().slice(0, 32) ||
                firstAssistantMsg?.content?.trim().slice(0, 32) ||
                "New conversation";
              return (
                <button
                  key={c.conversation_id}
                  type="button"
                  className={`nav-item ${activeConversationId === c.conversation_id ? "active" : ""}`}
                  onClick={() => {
                    onSelectConversation?.(c.conversation_id);
                    navigate("/");
                    setSidebarOpen(false);
                  }}
                >
                  <MessageSquare size={14} />
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {label}
                  </span>
                </button>
              );
            })
          )}
        </div>

        <button type="button" className="nav-item" onClick={handleLogout}>
          <LogOut size={17} />
          Logout
        </button>
      </aside>

      <div className="main-area">
        <div className="topbar">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={18} />
          </button>
          <span style={{ fontWeight: 700 }}>Twiggy Genie</span>
          <span style={{ width: 32 }} />
        </div>
        <Outlet />
      </div>
    </div>
  );
}
