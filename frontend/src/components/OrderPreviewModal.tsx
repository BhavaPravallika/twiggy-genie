import { useState } from "react";
import type { OrderPreview } from "../types";
import { IconClock, IconClose, IconPin, IconShield } from "./Icons";

interface OrderPreviewModalProps {
  preview: OrderPreview;
  defaultAddress?: string | null;
  placing: boolean;
  error: string | null;
  onConfirm: (additionalConfirmation: boolean, address?: string) => void;
  onCancel: () => void;
}

export function OrderPreviewModal({
  preview,
  defaultAddress,
  placing,
  error,
  onConfirm,
  onCancel,
}: OrderPreviewModalProps) {
  const [extraConfirmed, setExtraConfirmed] = useState(false);
  const [address, setAddress] = useState(defaultAddress ?? "");

  const canPlace =
    !placing &&
    (!preview.requires_additional_confirmation || extraConfirmed);

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-card receipt-modal">
        <div className="modal-header">
          <div>
            <span className="eyebrow-coral">
              <IconShield size={13} /> Confirm Before Placing
            </span>
            <h2>Order Summary</h2>
            <span className="muted">{preview.restaurant_name}</span>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onCancel}
            aria-label="Close preview"
          >
            <IconClose size={18} />
          </button>
        </div>

        <ul className="receipt-items">
          {preview.items.map((item) => (
            <li key={item.id} className="receipt-row">
              <div>
                <strong>{item.dish_name}</strong>
                <span className="muted">
                  ₹{item.unit_price} × {item.quantity}
                </span>
              </div>
              <strong>₹{item.line_total}</strong>
            </li>
          ))}
        </ul>

        <div className="receipt-summary">
          <div className="summary-row total">
            <span>Total Amount</span>
            <strong>₹{preview.total_amount}</strong>
          </div>
          {preview.estimated_delivery_minutes != null && (
            <div className="summary-row">
              <span className="muted-inline">
                <IconClock size={14} /> Estimated Delivery
              </span>
              <span>~{preview.estimated_delivery_minutes} mins</span>
            </div>
          )}
          {preview.budget != null && (
            <div className="summary-row">
              <span>Budget (₹{preview.budget})</span>
              <span
                className={`budget-pill ${
                  preview.within_budget ? "ok" : "over"
                }`}
              >
                {preview.within_budget ? "Within budget" : "Exceeds budget"}
              </span>
            </div>
          )}
        </div>

        <label className="field">
          <span className="muted-inline">
            <IconPin size={14} /> Delivery Address
          </span>
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Confirm delivery address"
          />
        </label>

        {preview.requires_additional_confirmation && (
          <label className="alert warning checkbox-row">
            <input
              type="checkbox"
              checked={extraConfirmed}
              onChange={(e) => setExtraConfirmed(e.target.checked)}
            />
            <span>
              Order exceeds ₹2,000. I explicitly confirm placing this high-value
              order for ₹{preview.total_amount}.
            </span>
          </label>
        )}

        {error && <div className="alert error">{error}</div>}

        <div className="modal-actions">
          <button type="button" className="btn ghost" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={!canPlace}
            onClick={() =>
              onConfirm(extraConfirmed, address.trim() || undefined)
            }
          >
            {placing ? "Placing Order..." : `Place Order · ₹${preview.total_amount}`}
          </button>
        </div>
      </div>
    </div>
  );
}
