import type { Cart } from "../types";
import { CartItemCard } from "./CartItemCard";
import { IconBag, IconClose } from "./Icons";

interface CartPanelProps {
  cart: Cart | null;
  loadingCart: boolean;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
  onUpdateQty: (itemId: string, quantity: number) => void;
  onRemoveItem: (itemId: string) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
}

export function CartPanel({
  cart,
  loadingCart,
  mobileOpen = false,
  onCloseMobile,
  onUpdateQty,
  onRemoveItem,
  onClearCart,
  onPreviewOrder,
}: CartPanelProps) {
  const hasItems = Boolean(cart && cart.items.length > 0);
  const itemCount = cart?.total_items ?? 0;

  return (
    <>
      {mobileOpen && (
        <div
          className="drawer-scrim"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        className={`cart-drawer ${mobileOpen ? "open" : ""}`}
        aria-label="Shopping cart"
      >
        <div className="cart-header">
          <div className="cart-header-title">
            <div className="cart-icon-wrap">
              <IconBag size={18} />
            </div>
            <div>
              <h2>Your Cart</h2>
              <span className="muted">
                {cart?.restaurant_name ?? "No restaurant selected"}
              </span>
            </div>
          </div>

          <div className="cart-header-actions">
            {itemCount > 0 && <span className="cart-count-pill">{itemCount}</span>}
            {hasItems && (
              <button
                type="button"
                className="btn ghost sm"
                onClick={onClearCart}
                disabled={loadingCart}
              >
                Clear
              </button>
            )}
            {onCloseMobile && (
              <button
                type="button"
                className="icon-btn mobile-only"
                onClick={onCloseMobile}
                aria-label="Close cart"
              >
                <IconClose size={18} />
              </button>
            )}
          </div>
        </div>

        {!hasItems ? (
          <div className="cart-empty">
            <div className="empty-bag-art" aria-hidden="true">
              <IconBag size={36} />
            </div>
            <h3>Your cart is empty</h3>
            <p>
              Add dishes from a restaurant menu or ask Genie AI to build your
              meal safely.
            </p>
          </div>
        ) : (
          <>
            <ul className="cart-items-list">
              {cart!.items.map((item) => (
                <CartItemCard
                  key={item.id}
                  item={item}
                  disabled={loadingCart}
                  onUpdateQty={onUpdateQty}
                  onRemove={onRemoveItem}
                />
              ))}
            </ul>

            <div className="cart-summary-card">
              <div className="summary-row">
                <span>Items ({itemCount})</span>
                <span>₹{cart!.total_amount}</span>
              </div>
              <div className="summary-divider" />
              <div className="summary-row total">
                <span>Subtotal</span>
                <strong>₹{cart!.total_amount}</strong>
              </div>
              <p className="summary-note">
                Prices are calculated directly from verified backend menu data.
                Confirmation required before placing any order.
              </p>
              <button
                type="button"
                className="btn primary full lg"
                disabled={loadingCart}
                onClick={onPreviewOrder}
              >
                Preview Order · ₹{cart!.total_amount}
              </button>
            </div>
          </>
        )}
      </aside>
    </>
  );
}
