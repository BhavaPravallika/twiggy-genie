import type { Order } from "../types";
import { IconCheck, IconClock, IconPin } from "./Icons";

const STEPS: Array<{ key: Order["status"]; label: string }> = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "On the way" },
  { key: "DELIVERED", label: "Delivered" },
];

interface OrderCardProps {
  order: Order;
  onAdvance: (orderId: string) => void;
  onCancel: (orderId: string) => void;
}

export function OrderCard({ order, onAdvance, onCancel }: OrderCardProps) {
  const isCancelled = order.status === "CANCELLED";
  const isDelivered = order.status === "DELIVERED";
  const currentIdx = STEPS.findIndex((s) => s.key === order.status);
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

  return (
    <article className={`tracker-card ${isCancelled ? "cancelled" : ""}`}>
      <div className="tracker-card-header">
        <div>
          <span className="order-id-label">
            Order #{order.id.slice(0, 8).toUpperCase()}
          </span>
          <h3>{order.restaurant_name}</h3>
        </div>
        <span className={`status-pill ${order.status.toLowerCase()}`}>
          {order.status.replaceAll("_", " ")}
        </span>
      </div>

      {isCancelled ? (
        <div className="cancelled-banner">
          This order was cancelled and will not proceed further.
        </div>
      ) : (
        <div className="stepper" role="list" aria-label="Order progress">
          {STEPS.map((step, idx) => {
            const done = idx < currentIdx || isDelivered;
            const active = idx === currentIdx && !isDelivered;
            return (
              <div
                key={step.key}
                role="listitem"
                className={`stepper-step ${done ? "done" : ""} ${active ? "active" : ""}`}
              >
                <div className="stepper-node">
                  {done ? <IconCheck size={12} /> : idx + 1}
                </div>
                <span className="stepper-label">{step.label}</span>
              </div>
            );
          })}
        </div>
      )}

      <div className="tracker-items">
        {order.items.map((item) => (
          <div key={item.id} className="tracker-item-row">
            <span>
              {item.dish_name} × {item.quantity}
            </span>
            <strong>₹{item.line_total}</strong>
          </div>
        ))}
      </div>

      <div className="tracker-footer">
        <div className="tracker-meta">
          <span className="muted-inline">
            <IconPin size={13} /> {order.delivery_address}
          </span>
          {order.estimated_eta_minutes != null && !isDelivered && !isCancelled && (
            <span className="muted-inline">
              <IconClock size={13} /> ETA ~{order.estimated_eta_minutes} min
            </span>
          )}
        </div>

        <div className="tracker-actions">
          <strong className="tracker-total">₹{order.total_amount}</strong>
          {!isDelivered && !isCancelled && (
            <button
              type="button"
              className="btn secondary sm"
              onClick={() => onAdvance(order.id)}
            >
              Advance Status
            </button>
          )}
          {canCancel && (
            <button
              type="button"
              className="btn danger sm"
              onClick={() => onCancel(order.id)}
            >
              Cancel Order
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
