import type { Cart, Order } from "../types";

interface CartPanelProps {
  cart: Cart | null;
  orders: Order[];
  loadingCart: boolean;
  onUpdateQty: (itemId: string, quantity: number) => void;
  onRemoveItem: (itemId: string) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  onAdvanceOrder: (orderId: string) => void;
  onCancelOrder: (orderId: string) => void;
}

export function CartPanel({
  cart,
  orders,
  loadingCart,
  onUpdateQty,
  onRemoveItem,
  onClearCart,
  onPreviewOrder,
  onAdvanceOrder,
  onCancelOrder,
}: CartPanelProps) {
  const hasItems = Boolean(cart && cart.items.length > 0);

  return (
    <aside className="side-column">
      <section className="panel cart-panel">
        <div className="panel-header">
          <div>
            <h2>Live Cart</h2>
            <span className="muted">
              {cart?.restaurant_name ?? "No restaurant selected"}
            </span>
          </div>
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
        </div>

        {!hasItems ? (
          <div className="empty-state">
            Your cart is empty. Ask Genie to add dishes from a restaurant menu.
          </div>
        ) : (
          <>
            <ul className="cart-items">
              {cart!.items.map((item) => (
                <li key={item.id} className="cart-item">
                  <div className="cart-item-info">
                    <strong>{item.dish_name}</strong>
                    <span className="muted">
                      ₹{item.unit_price} each · {item.veg_type}
                    </span>
                  </div>
                  <div className="cart-item-controls">
                    <button
                      type="button"
                      className="btn qty"
                      disabled={loadingCart}
                      onClick={() =>
                        item.quantity > 1
                          ? onUpdateQty(item.id, item.quantity - 1)
                          : onRemoveItem(item.id)
                      }
                    >
                      −
                    </button>
                    <span className="qty-val">{item.quantity}</span>
                    <button
                      type="button"
                      className="btn qty"
                      disabled={loadingCart}
                      onClick={() => onUpdateQty(item.id, item.quantity + 1)}
                    >
                      +
                    </button>
                    <button
                      type="button"
                      className="btn ghost sm"
                      disabled={loadingCart}
                      onClick={() => onRemoveItem(item.id)}
                    >
                      Remove
                    </button>
                  </div>
                  <div className="cart-item-total">₹{item.line_total}</div>
                </li>
              ))}
            </ul>

            <div className="cart-footer">
              <div className="subtotal-row">
                <span>Subtotal ({cart!.total_items} items)</span>
                <strong>₹{cart!.total_amount}</strong>
              </div>
              <button
                type="button"
                className="btn primary full"
                disabled={loadingCart}
                onClick={onPreviewOrder}
              >
                Preview Order
              </button>
            </div>
          </>
        )}
      </section>

      <section className="panel orders-panel">
        <div className="panel-header">
          <h2>Your Orders</h2>
          <span className="muted">{orders.length} total</span>
        </div>

        {orders.length === 0 ? (
          <div className="empty-state">No orders placed yet.</div>
        ) : (
          <ul className="orders-list">
            {orders.slice(0, 5).map((order) => (
              <li key={order.id} className="order-card">
                <div className="order-card-top">
                  <strong>{order.restaurant_name}</strong>
                  <span className={`status-pill ${order.status.toLowerCase()}`}>
                    {order.status}
                  </span>
                </div>
                <div className="muted">
                  ₹{order.total_amount} · ETA{" "}
                  {order.estimated_eta_minutes ?? "?"} min
                </div>
                <div className="order-actions">
                  {order.status !== "DELIVERED" &&
                    order.status !== "CANCELLED" && (
                      <button
                        type="button"
                        className="btn ghost sm"
                        onClick={() => onAdvanceOrder(order.id)}
                      >
                        Advance Status
                      </button>
                    )}
                  {(order.status === "PLACED" ||
                    order.status === "ACCEPTED") && (
                    <button
                      type="button"
                      className="btn danger sm"
                      onClick={() => onCancelOrder(order.id)}
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </aside>
  );
}
