import type {
  Cart,
  DietType,
  Order,
  OrderPreview,
  Restaurant,
  RestaurantMenu,
  SseEvent,
  UserProfile,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function signup(payload: {
  email: string;
  password: string;
  full_name?: string;
  diet: DietType;
  allergens: string[];
  city?: string;
  default_address?: string;
  budget?: number;
}): Promise<{ token: string; user_id: string }> {
  return requestJson("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function login(payload: {
  email: string;
  password: string;
}): Promise<{ token: string; user_id: string }> {
  return requestJson("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logout(
  token: string
): Promise<{ status: string; message: string }> {
  return requestJson("/api/auth/logout", { method: "POST" }, token);
}

export function getProfile(token: string): Promise<UserProfile> {
  return requestJson("/api/profile", { method: "GET" }, token);
}

export function updateProfile(
  token: string,
  payload: Partial<{
    full_name: string;
    diet: DietType;
    allergens: string[];
    city: string;
    default_address: string;
    address_lat: number;
    address_lng: number;
    budget: number;
  }>
): Promise<UserProfile> {
  return requestJson(
    "/api/profile",
    { method: "PUT", body: JSON.stringify(payload) },
    token
  );
}

export function listRestaurants(params?: {
  city?: string;
  cuisine?: string;
  is_open?: boolean;
}): Promise<Restaurant[]> {
  const qs = new URLSearchParams();
  if (params?.city) qs.set("city", params.city);
  if (params?.cuisine) qs.set("cuisine", params.cuisine);
  if (typeof params?.is_open === "boolean") qs.set("is_open", String(params.is_open));
  const query = qs.toString();
  return requestJson(`/api/restaurants${query ? `?${query}` : ""}`, {
    method: "GET",
  });
}

export function getRestaurantMenu(restaurantId: string): Promise<RestaurantMenu> {
  return requestJson(
    `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`,
    { method: "GET" }
  );
}

export function getCart(token: string): Promise<Cart> {
  return requestJson("/api/cart", { method: "GET" }, token);
}

export function addCartItem(
  token: string,
  payload: { dish_id: string; quantity: number; notes?: string }
): Promise<Cart> {
  return requestJson(
    "/api/cart/items",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function updateCartItem(
  token: string,
  itemId: string,
  quantity: number
): Promise<Cart> {
  return requestJson(
    `/api/cart/items/${itemId}`,
    { method: "PATCH", body: JSON.stringify({ quantity }) },
    token
  );
}

export function removeCartItem(token: string, itemId: string): Promise<Cart> {
  return requestJson(`/api/cart/items/${itemId}`, { method: "DELETE" }, token);
}

export function clearCart(token: string): Promise<Cart> {
  return requestJson("/api/cart", { method: "DELETE" }, token);
}

export function previewOrder(token: string): Promise<OrderPreview> {
  return requestJson("/api/orders/preview", { method: "POST" }, token);
}

export function placeOrder(
  token: string,
  payload: {
    confirmation_id: string;
    additional_confirmation: boolean;
    delivery_address?: string;
  }
): Promise<Order> {
  return requestJson(
    "/api/orders",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function listOrders(token: string): Promise<Order[]> {
  return requestJson("/api/orders", { method: "GET" }, token);
}

export function advanceOrder(token: string, orderId: string): Promise<Order> {
  return requestJson(
    `/api/orders/${orderId}/advance`,
    { method: "POST" },
    token
  );
}

export function cancelOrder(token: string, orderId: string): Promise<Order> {
  return requestJson(
    `/api/orders/${orderId}/cancel`,
    { method: "POST" },
    token
  );
}

export async function streamGenieChat(
  token: string,
  messages: Array<{ role: "user" | "assistant"; content: string }>,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const validMessages = messages.filter((m) => m.content.trim().length > 0);
  const res = await fetch(`${API_BASE}/api/agent/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ messages: validMessages }),
    signal,
  });

  if (!res.ok || !res.body) {
    let detail = `Chat request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      for (const line of part.split("\n")) {
        if (line.startsWith("data: ")) {
          const raw = line.slice(6).trim();
          if (!raw) continue;
          try {
            onEvent(JSON.parse(raw) as SseEvent);
          } catch {
            // ignore malformed frame
          }
        }
      }
    }
  }
}
