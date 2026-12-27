import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import ErrorBoundary from "./components/ErrorBoundary";
import Layout from "./components/Layout";
import { AuthProvider, ProtectedRoute, useAuth } from "./context/AuthContext";
import GenieDashboardPage from "./pages/GenieDashboardPage";
import GroupOrderPage from "./pages/GroupOrderPage";
import LoginPage from "./pages/LoginPage";
import OrdersPage from "./pages/OrdersPage";
import ProfilePage from "./pages/ProfilePage";
import RegisterPage from "./pages/RegisterPage";
import RestaurantsPage from "./pages/RestaurantsPage";
import { agentApi } from "./services/api";

function AuthenticatedRoutes() {
  const { user } = useAuth();
  const userId = user?.user_id || null;
  const [conversations, setConversations] = useState([]);
  const [activeCid, setActiveCid] = useState(null);
  const [reloadTrigger, setReloadTrigger] = useState(0);

  const loadConversations = useCallback(async () => {
    if (!userId) {
      setConversations([]);
      setActiveCid(null);
      return;
    }
    try {
      const data = await agentApi.listConversations();
      setConversations(data.items || []);
    } catch {
      setConversations([]);
    }
  }, [userId]);

  useEffect(() => {
    setConversations([]);
    setActiveCid(null);
    loadConversations();
  }, [loadConversations]);

  return (
    <Routes>
      <Route
        element={
          <ProtectedRoute>
            <Layout
              key={userId || "anon"}
              conversations={conversations}
              activeConversationId={activeCid}
              onSelectConversation={(cid) => {
                setActiveCid(cid);
                setReloadTrigger((n) => n + 1);
              }}
              onNewChat={() => {
                setActiveCid(null);
                setReloadTrigger((n) => n + 1);
              }}
            />
          </ProtectedRoute>
        }
      >
        <Route
          path="/"
          element={
            <GenieDashboardPage
              conversationId={activeCid}
              initialConversation={
                conversations.find((c) => c.conversation_id === activeCid) || null
              }
              reloadTrigger={reloadTrigger}
              onConversationCreated={(cid) => {
                if (cid) setActiveCid(cid);
                loadConversations();
              }}
              onConversationUpdated={loadConversations}
            />
          }
        />
        <Route path="/restaurants" element={<RestaurantsPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/group" element={<GroupOrderPage />} />
        <Route path="/group/:shareToken" element={<GroupOrderPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/*" element={<AuthenticatedRoutes />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  );
}
