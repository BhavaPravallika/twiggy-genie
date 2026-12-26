import { useCallback, useEffect, useState } from "react";
import {
  addCartItem,
  advanceOrder,
  cancelOrder,
  clearCart,
  getCart,
  getProfile,
  getRestaurantMenu,
  listOrders,
  listRestaurants,
  logout,
  placeOrder,
  previewOrder,
  removeCartItem,
  streamGenieChat,
  updateCartItem,
} from "./api";
import { AuthPanel } from "./components/AuthPanel";
import { CartPanel } from "./components/CartPanel";
import { ChatPanel } from "./components/ChatPanel";
import {
  IconBag,
  IconPin,
  IconSearch,
  IconShield,
  IconUser,
} from "./components/Icons";
import { OrderPreviewModal } from "./components/OrderPreviewModal";
import { OrdersTracker } from "./components/OrdersTracker";
import { ProfileModal } from "./components/ProfileModal";
import { RestaurantGrid } from "./components/RestaurantGrid";
import { RestaurantMenu } from "./components/RestaurantMenu";
import { SidebarNav } from "./components/SidebarNav";
import { ToastContainer, type ToastItem } from "./components/ToastContainer";
import type {
  Cart,
  ChatTurn,
  Dish,
  NavView,
  Order,
  OrderPreview,
  Restaurant,
  RestaurantMenu as RestaurantMenuData,
  ToolActivity,
  UserProfile,
} from "./types";

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function App() {
  // Keep Bearer token strictly in memory (never in localStorage).
  const [token, setToken] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<NavView>("discover");
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [loadingRestaurants, setLoadingRestaurants] = useState(false);
  const [restaurantsError, setRestaurantsError] = useState<string | null>(null);
  const [selectedMenu, setSelectedMenu] = useState<RestaurantMenuData | null>(null);
  const [loadingMenu, setLoadingMenu] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCuisine, setSelectedCuisine] = useState("All");
  const [openOnly, setOpenOnly] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);

  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [loadingCart, setLoadingCart] = useState(false);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [placingOrder, setPlacingOrder] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const pushToast = useCallback(
    (type: ToastItem["type"], message: string) => {
      const id = makeId();
      setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 3600);
    },
    []
  );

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

  const loadRestaurants = useCallback(async (city?: string | null) => {
    setLoadingRestaurants(true);
    setRestaurantsError(null);
    try {
      const data = await listRestaurants(city ? { city } : undefined);
      setRestaurants(data);
    } catch (err) {
      setRestaurantsError(
        err instanceof Error ? err.message : "Failed to load restaurants."
      );
    } finally {
      setLoadingRestaurants(false);
    }
  }, []);

  useEffect(() => {
    if (token) {
      void refreshWorkspace(token);
    }
  }, [token, refreshWorkspace]);

  useEffect(() => {
    if (token && profile) {
      void loadRestaurants(profile.city);
    }
  }, [token, profile?.city, loadRestaurants]);

  async function handleLogout() {
    const activeToken = token;
    try {
      if (activeToken) {
        await logout(activeToken);
      }
    } catch (err) {
      pushToast(
        "error",
        err instanceof Error
          ? `Server logout failed (${err.message}); local session cleared.`
          : "Server logout failed; local session cleared."
      );
    } finally {
      setToken(null);
      setProfile(null);
      setCart(null);
      setOrders([]);
      setRestaurants([]);
      setSelectedMenu(null);
      setTurns([]);
      setPreview(null);
      setGlobalError(null);
      setActiveView("discover");
      setMobileCartOpen(false);
    }
  }

  async function handleSelectRestaurant(restaurant: Restaurant) {
    setLoadingMenu(true);
    setGlobalError(null);
    try {
      const menu = await getRestaurantMenu(restaurant.id);
      setSelectedMenu(menu);
      setActiveView("discover");
    } catch (err) {
      setGlobalError(
        err instanceof Error ? err.message : "Failed to load restaurant menu."
      );
    } finally {
      setLoadingMenu(false);
    }
  }

  async function handleAddDish(dish: Dish) {
    if (!token) return;
    setAddingDishId(dish.id);
    setGlobalError(null);
    try {
      const updated = await addCartItem(token, { dish_id: dish.id, quantity: 1 });
      setCart(updated);
      pushToast("success", `Added ${dish.name} to cart.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not add dish to cart.";
      setGlobalError(msg);
      pushToast("error", msg);
    } finally {
      setAddingDishId(null);
    }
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
            args: event.args,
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
                  data: event.data,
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
    setGlobalError(null);
    try {
      setCart(await updateCartItem(token, itemId, qty));
      pushToast("success", "Cart quantity updated.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Cart update failed.";
      setGlobalError(msg);
      pushToast("error", msg);
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleRemoveItem(itemId: string) {
    if (!token) return;
    setLoadingCart(true);
    setGlobalError(null);
    try {
      setCart(await removeCartItem(token, itemId));
      pushToast("info", "Item removed from cart.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Remove failed.";
      setGlobalError(msg);
      pushToast("error", msg);
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleClearCart() {
    if (!token) return;
    setLoadingCart(true);
    setGlobalError(null);
    try {
      setCart(await clearCart(token));
      pushToast("info", "Cart cleared.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Clear cart failed.";
      setGlobalError(msg);
      pushToast("error", msg);
    } finally {
      setLoadingCart(false);
    }
  }

  async function handleOpenPreview() {
    if (!token) return;
    setLoadingCart(true);
    setPreviewError(null);
    setGlobalError(null);
    try {
      setPreview(await previewOrder(token));
      setMobileCartOpen(false);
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
      setActiveView("orders");
      pushToast("success", "Order placed! Track live progress in My Orders.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to place order.";
      setPreviewError(msg);
      pushToast("error", msg);
    } finally {
      setPlacingOrder(false);
    }
  }

  async function handleAdvanceOrder(orderId: string) {
    if (!token) return;
    setGlobalError(null);
    try {
      const updated = await advanceOrder(token, orderId);
      setOrders(await listOrders(token));
      pushToast("info", `Order status updated to ${updated.status.replaceAll("_", " ")}.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Advance failed.";
      setGlobalError(msg);
      pushToast("error", msg);
    }
  }

  async function handleCancelOrder(orderId: string) {
    if (!token) return;
    setGlobalError(null);
    try {
      await cancelOrder(token, orderId);
      setOrders(await listOrders(token));
      pushToast("info", "Order cancelled.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Cancel failed.";
      setGlobalError(msg);
      pushToast("error", msg);
    }
  }

  if (!token) {
    return <AuthPanel onAuthenticated={setToken} />;
  }

  const activeOrderCount = orders.filter(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  ).length;
  const cartCount = cart?.total_items ?? 0;

  return (
    <div className="dashboard-shell">
      <SidebarNav
        activeView={activeView}
        activeOrderCount={activeOrderCount}
        onSelect={(view) => {
          setActiveView(view);
          if (view !== "discover") {
            setSelectedMenu(null);
          }
        }}
        onLogout={handleLogout}
      />

      <div className="dashboard-center">
        <header className="dash-header">
          <div className="search-field">
            <IconSearch size={17} />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                if (activeView !== "discover") setActiveView("discover");
                if (selectedMenu) setSelectedMenu(null);
              }}
              placeholder="Search restaurants or cuisines..."
              aria-label="Search restaurants"
            />
          </div>

          <div className="header-meta">
            {profile && (
              <>
                <span className="header-pill city">
                  <IconPin size={14} />
                  {profile.city ?? "All cities"}
                </span>
                <span className="header-pill diet">
                  <IconShield size={14} />
                  {profile.diet}
                  {profile.allergens.length > 0
                    ? ` · No ${profile.allergens.join(", ")}`
                    : ""}
                </span>
              </>
            )}

            <button
              type="button"
              className="profile-shortcut"
              onClick={() => setActiveView("profile")}
              aria-label="Open profile settings"
            >
              <IconUser size={16} />
              <span>{profile?.full_name?.split(" ")[0] ?? "Profile"}</span>
            </button>

            <button
              type="button"
              className="cart-toggle-btn mobile-only"
              onClick={() => setMobileCartOpen(true)}
              aria-label="Open cart"
            >
              <IconBag size={18} />
              {cartCount > 0 && <span className="badge-dot">{cartCount}</span>}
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

        <main className="dash-main">
          {activeView === "discover" &&
            (selectedMenu ? (
              <RestaurantMenu
                menu={selectedMenu}
                loading={loadingMenu}
                addingDishId={addingDishId}
                onBack={() => setSelectedMenu(null)}
                onAddDish={handleAddDish}
              />
            ) : (
              <RestaurantGrid
                restaurants={restaurants}
                loading={loadingRestaurants}
                error={restaurantsError}
                city={profile?.city ?? null}
                diet={profile?.diet ?? null}
                searchQuery={searchQuery}
                selectedCuisine={selectedCuisine}
                openOnly={openOnly}
                onSelectCuisine={setSelectedCuisine}
                onToggleOpenOnly={() => setOpenOnly((prev) => !prev)}
                onSelectRestaurant={handleSelectRestaurant}
                onOpenGenie={() => setActiveView("chat")}
              />
            ))}

          {activeView === "chat" && (
            <ChatPanel
              turns={turns}
              streaming={streaming}
              city={profile?.city}
              diet={profile?.diet}
              onSend={handleSendChat}
              onClear={() => setTurns([])}
            />
          )}

          {activeView === "orders" && (
            <OrdersTracker
              orders={orders}
              onAdvanceOrder={handleAdvanceOrder}
              onCancelOrder={handleCancelOrder}
              onBrowseRestaurants={() => setActiveView("discover")}
            />
          )}

          {activeView === "profile" && profile && (
            <ProfileModal
              token={token}
              profile={profile}
              inline
              onUpdated={(updated) => setProfile(updated)}
            />
          )}
        </main>
      </div>

      <CartPanel
        cart={cart}
        loadingCart={loadingCart}
        mobileOpen={mobileCartOpen}
        onCloseMobile={() => setMobileCartOpen(false)}
        onUpdateQty={handleUpdateQty}
        onRemoveItem={handleRemoveItem}
        onClearCart={handleClearCart}
        onPreviewOrder={handleOpenPreview}
      />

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

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) =>
          setToasts((prev) => prev.filter((item) => item.id !== id))
        }
      />
    </div>
  );
}
