import { useCallback, useEffect, useState } from "react";
import {
  advanceOrder,
  cancelOrder,
  clearCart,
  getCart,
  getProfile,
  listOrders,
  placeOrder,
  previewOrder,
  removeCartItem,
  streamGenieChat,
  updateCartItem,
} from "./api";
import { AuthPanel } from "./components/AuthPanel";
import { CartPanel } from "./components/CartPanel";
import { ChatPanel } from "./components/ChatPanel";
import { OrderPreviewModal } from "./components/OrderPreviewModal";
import { ProfileModal } from "./components/ProfileModal";
import type {
  Cart,
  ChatTurn,
  Order,
  OrderPreview,
  ToolActivity,
  UserProfile,
} from "./types";

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function App() {
  // Keep Bearer token strictly in memory (never in localStorage).
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [loadingCart, setLoadingCart] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [placingOrder, setPlacingOrder] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const refreshWorkspace = useCallback(async (authToken: string) => {
    try {
      const [prof, cartData, orderList] = await Promise.all([
        getProfile(authToken),
        getCart(authToken),
        listOrders(authToken),
      ]);
      setProfile(prof);
      setCart(cartData);
      setOrders(orderList);
    } catch (err) {
      setGlobalError(
        err instanceof Error ? err.message : "Failed to load user workspace."
      );
    }
  }, []);

  useEffect(() => {
    if (token) {
      void refreshWorkspace(token);
    }
  }, [token, refreshWorkspace]);

  function handleLogout() {
    setToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
    setTurns([]);
    setPreview(null);
    setGlobalError(null);
  }

  async function handleSendChat(text: string) {
    const trimmed = text.trim();
    if (!token || streaming || !trimmed) return;
    setGlobalError(null);

    const userTurn: ChatTurn = { id: makeId(), role: "user", content: trimmed };
    const assistantId = makeId();
    const assistantTurn: ChatTurn = {
      id: assistantId,
      role: "assistant",
      content: "",
      tools: [],
    };

    const nextHistory = [...turns, userTurn]
      .filter((t) => t.content.trim().length > 0)
      .map((t) => ({
        role: t.role,
        content: t.content,
      }));

    setTurns((prev) => [...prev, userTurn, assistantTurn]);
    setStreaming(true);

    try {
      await streamGenieChat(token, nextHistory, (event) => {
        if (event.type === "token") {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === assistantId
                ? { ...t, content: t.content + event.text }
                : t
            )
          );
        } else if (event.type === "tool_start") {
          const activity: ToolActivity = {
            id: makeId(),
            tool: event.tool,
            label: event.label,
            status: "running",
          };
          setTurns((prev) =>
            prev.map((t) =>
              t.id === assistantId
                ? { ...t, tools: [...(t.tools ?? []), activity] }
                : t
            )
          );
        } else if (event.type === "tool_result") {
          setTurns((prev) =>
            prev.map((t) => {
              if (t.id !== assistantId) return t;
              const updatedTools = [...(t.tools ?? [])];
              const idx = updatedTools.findIndex(
                (item) => item.tool === event.tool && item.status === "running"
              );
              if (idx >= 0) {
                updatedTools[idx] = {
                  ...updatedTools[idx],
                  status: event.success ? "success" : "error",
                  summary: event.summary,
                };
              }
              return { ...t, tools: updatedTools };
            })
          );

          if (
            event.success &&
            event.tool === "preview_order" &&
            event.data &&
            typeof event.data.confirmation_id === "string"
          ) {
            setPreview(event.data as unknown as OrderPreview);
            setPreviewError(null);
          }

          if (
            event.success &&
            ["add_to_cart", "view_cart", "place_order", "cancel_order"].includes(
              event.tool
            )
          ) {
            void refreshWorkspace(token);
          }
        } else if (event.type === "error") {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === assistantId ? { ...t, error: event.message } : t
            )
          );
        }
      });
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to stream Genie response.";
      setTurns((prev) =>
        prev.map((t) => (t.id === assistantId ? { ...t, error: msg } : t))
      );
    } finally {
      setStreaming(false);
      void refreshWorkspace(token);
    }
  }

  async function handleUpdateQty(itemId: string, qty: number) {
    if (!token) return;
    setLoadingCart(true);
    try {
      setCart(await updateCartItem(token, itemId, qty));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Cart update failed.");
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleRemoveItem(itemId: string) {
    if (!token) return;
    setLoadingCart(true);
    try {
      setCart(await removeCartItem(token, itemId));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Remove failed.");
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleClearCart() {
    if (!token) return;
    setLoadingCart(true);
    try {
      setCart(await clearCart(token));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Clear cart failed.");
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleOpenPreview() {
    if (!token) return;
    setLoadingCart(true);
    setPreviewError(null);
    try {
      setPreview(await previewOrder(token));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleConfirmOrder(
    additionalConfirmation: boolean,
    address?: string
  ) {
    if (!token || !preview) return;
    setPlacingOrder(true);
    setPreviewError(null);
    try {
      await placeOrder(token, {
        confirmation_id: preview.confirmation_id,
        additional_confirmation: additionalConfirmation,
        delivery_address: address,
      });
      setPreview(null);
      await refreshWorkspace(token);
    } catch (err) {
      setPreviewError(
        err instanceof Error ? err.message : "Failed to place order."
      );
    } finally {
      setPlacingOrder(false);
    }
  }

  async function handleAdvanceOrder(orderId: string) {
    if (!token) return;
    try {
      await advanceOrder(token, orderId);
      setOrders(await listOrders(token));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Advance failed.");
    }
  }

  async function handleCancelOrder(orderId: string) {
    if (!token) return;
    try {
      await cancelOrder(token, orderId);
      setOrders(await listOrders(token));
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : "Cancel failed.");
    }
  }

  if (!token) {
    return <AuthPanel onAuthenticated={setToken} />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <span className="brand-badge">Twiggy + Genie</span>
          {profile && (
            <span className="profile-pill">
              {profile.city ?? "No city"} · {profile.diet}
              {profile.allergens.length > 0
                ? ` · No ${profile.allergens.join(", ")}`
                : ""}
            </span>
          )}
        </div>
        <div className="topbar-actions">
          <button
            type="button"
            className="btn ghost"
            onClick={() => setShowProfile(true)}
          >
            Profile Settings
          </button>
          <button type="button" className="btn ghost" onClick={handleLogout}>
            Logout
          </button>
        </div>
      </header>

      {globalError && (
        <div className="alert error banner">
          <span>{globalError}</span>
          <button
            type="button"
            className="btn ghost sm"
            onClick={() => setGlobalError(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      <main className="workspace-grid">
        <ChatPanel
          turns={turns}
          streaming={streaming}
          onSend={handleSendChat}
          onClear={() => setTurns([])}
        />

        <CartPanel
          cart={cart}
          orders={orders}
          loadingCart={loadingCart}
          onUpdateQty={handleUpdateQty}
          onRemoveItem={handleRemoveItem}
          onClearCart={handleClearCart}
          onPreviewOrder={handleOpenPreview}
          onAdvanceOrder={handleAdvanceOrder}
          onCancelOrder={handleCancelOrder}
        />
      </main>

      {showProfile && profile && (
        <ProfileModal
          token={token}
          profile={profile}
          onUpdated={(updated) => setProfile(updated)}
          onClose={() => setShowProfile(false)}
        />
      )}

      {preview && (
        <OrderPreviewModal
          preview={preview}
          defaultAddress={profile?.default_address}
          placing={placingOrder}
          error={previewError}
          onConfirm={handleConfirmOrder}
          onCancel={() => setPreview(null)}
        />
      )}
    </div>
  );
}
