import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL !== undefined
    ? import.meta.env.VITE_API_BASE_URL.trim()
    : import.meta.env.PROD
      ? ""
      : "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

export function extractErrorMessage(err, fallback = "Something went wrong.") {
  if (Array.isArray(err?.response?.data?.errors) && err.response.data.errors.length > 0) {
    return err.response.data.errors
      .map((e) => String(e.msg || "Invalid input").replace(/^Value error,\s*/i, ""))
      .join("; ");
  }
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  return err?.message || fallback;
}

export const authApi = {
  register: (payload) => apiClient.post("/api/auth/register", payload).then((r) => r.data),
  login: (payload) => apiClient.post("/api/auth/login", payload).then((r) => r.data),
  logout: () => apiClient.post("/api/auth/logout").then((r) => r.data),
  getMe: () => apiClient.get("/api/auth/me").then((r) => r.data),
  updateMe: (payload) => apiClient.patch("/api/auth/me", payload).then((r) => r.data),
};

export const restaurantsApi = {
  search: (params) => apiClient.get("/api/restaurants", { params }).then((r) => r.data),
  getOne: (id) => apiClient.get(`/api/restaurants/${id}`).then((r) => r.data),
  getMenu: (id, params) =>
    apiClient.get(`/api/restaurants/${id}/menu`, { params }).then((r) => r.data),
};

export const cartApi = {
  view: () => apiClient.get("/api/cart").then((r) => r.data),
  addItem: (dishId, quantity) =>
    apiClient.post("/api/cart/items", { dish_id: dishId, quantity }).then((r) => r.data),
  updateItem: (dishId, quantity) =>
    apiClient.patch(`/api/cart/items/${dishId}`, { quantity }).then((r) => r.data),
  removeItem: (dishId) => apiClient.delete(`/api/cart/items/${dishId}`).then((r) => r.data),
  clear: () => apiClient.delete("/api/cart").then((r) => r.data),
  confirm: () => apiClient.post("/api/cart/confirm").then((r) => r.data),
};

export const ordersApi = {
  create: (confirmationId, deliveryAddress) =>
    apiClient
      .post("/api/orders", {
        confirmation_id: confirmationId,
        delivery_address: deliveryAddress || undefined,
      })
      .then((r) => r.data),
  list: (params) => apiClient.get("/api/orders", { params }).then((r) => r.data),
  track: (orderId) => apiClient.get(`/api/orders/${orderId}/track`).then((r) => r.data),
  cancel: (orderId) => apiClient.post(`/api/orders/${orderId}/cancel`).then((r) => r.data),
};

export const groupOrdersApi = {
  create: (title) => apiClient.post("/api/group-orders", { title }).then((r) => r.data),
  get: (shareToken) => apiClient.get(`/api/group-orders/${shareToken}`).then((r) => r.data),
  addItem: (shareToken, payload) =>
    apiClient.post(`/api/group-orders/${shareToken}/items`, payload).then((r) => r.data),
  checkout: (shareToken) =>
    apiClient.post(`/api/group-orders/${shareToken}/checkout`).then((r) => r.data),
};

export const suggestionsApi = {
  get: (limit = 6) => apiClient.get("/api/suggestions", { params: { limit } }).then((r) => r.data),
};

export const agentApi = {
  listConversations: () =>
    apiClient.get("/api/agent/conversations").then((r) => r.data),
  getConversation: (id) =>
    apiClient.get(`/api/agent/conversations/${id}`).then((r) => r.data),

  /**
   * Stream Genie agent events via short-poll job endpoints (proxy-safe) with SSE fallback.
   */
  async streamChat({ message, conversationId, onEvent, signal }) {
    const startResp = await fetch(`${API_BASE_URL}/api/agent/chat/start`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
      }),
      signal,
    });

    if (startResp.ok) {
      const { job_id: jobId } = await startResp.json();
      let after = 0;
      while (true) {
        if (signal?.aborted) return;
        const pollResp = await fetch(
          `${API_BASE_URL}/api/agent/chat/jobs/${encodeURIComponent(jobId)}?after=${after}`,
          { credentials: "include", signal }
        );
        if (!pollResp.ok) {
          let detail = `Request failed (${pollResp.status})`;
          try {
            const json = await pollResp.json();
            if (json?.detail) detail = json.detail;
          } catch {
            // ignore
          }
          throw new Error(detail);
        }
        const data = await pollResp.json();
        for (const evt of data.events || []) {
          onEvent(evt);
        }
        after = data.next_index ?? after + (data.events?.length || 0);
        if (data.error) {
          throw new Error(data.error);
        }
        if (data.done) return;
        await new Promise((r) => setTimeout(r, 400));
      }
    }

    if (startResp.status !== 404) {
      let detail = `Request failed (${startResp.status})`;
      try {
        const json = await startResp.json();
        if (json?.detail) detail = json.detail;
      } catch {
        // ignore parse failure
      }
      throw new Error(detail);
    }

    const response = await fetch(`${API_BASE_URL}/api/agent/chat`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
      }),
      signal,
    });

    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const json = await response.json();
        if (json?.detail) detail = json.detail;
      } catch {
        // ignore parse failure
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() || "";

      for (const frame of frames) {
        const lines = frame.split("\n");
        let dataLine = "";
        for (const line of lines) {
          if (line.startsWith("data:")) {
            dataLine += line.slice(5).trim();
          }
        }
        if (dataLine) {
          try {
            const parsed = JSON.parse(dataLine);
            onEvent(parsed);
          } catch {
            // ignore malformed frame
          }
        }
      }
    }
  },
};

export async function fetchHealth() {
  const { data } = await apiClient.get("/health");
  return data;
}
