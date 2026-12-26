import type { Order } from "../types";
import { IconOrders } from "./Icons";
import { OrderCard } from "./OrderCard";

interface OrdersTrackerProps {
  orders: Order[];
  onAdvanceOrder: (orderId: string) => void;
  onCancelOrder: (orderId: string) => void;
  onBrowseRestaurants: () => void;
}

export function OrdersTracker({
  orders,
  onAdvanceOrder,
  onCancelOrder,
  onBrowseRestaurants,
}: OrdersTrackerProps) {
  const activeCount = orders.filter(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  ).length;
  const deliveredCount = orders.filter((o) => o.status === "DELIVERED").length;
  const totalSpent = orders
    .filter((o) => o.status !== "CANCELLED")
    .reduce((sum, o) => sum + o.total_amount, 0);

  return (
    <section className="orders-view">
      <div className="section-head">
        <div>
          <h1>My Orders</h1>
          <p className="muted">
            Track live fulfillment status or manage active orders.
          </p>
        </div>
      </div>

      <div className="stats-row">
        <div className="stat-card">
          <span className="stat-label">Active Orders</span>
          <strong className="stat-value">{activeCount}</strong>
        </div>
        <div className="stat-card">
          <span className="stat-label">Delivered</span>
          <strong className="stat-value">{deliveredCount}</strong>
        </div>
        <div className="stat-card">
          <span className="stat-label">Total Spent</span>
          <strong className="stat-value">₹{totalSpent}</strong>
        </div>
      </div>

      {orders.length === 0 ? (
        <div className="empty-card large">
          <div className="empty-icon">
            <IconOrders size={28} />
          </div>
          <h3>No orders yet</h3>
          <p>
            Once you confirm an order via the cart or Genie AI, you can track
            its live status here.
          </p>
          <button
            type="button"
            className="btn primary"
            onClick={onBrowseRestaurants}
          >
            Browse Restaurants
          </button>
        </div>
      ) : (
        <div className="tracker-list">
          {orders.map((order) => (
            <OrderCard
              key={order.id}
              order={order}
              onAdvance={onAdvanceOrder}
              onCancel={onCancelOrder}
            />
          ))}
        </div>
      )}
    </section>
  );
}
