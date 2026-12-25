import { useState } from "react";
import type { OrderPreview } from "../types";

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
      <div className="modal-card">
        <div className="modal-header">
          <div>
            <h2>Order Preview & Confirmation</h2>
            <span className="muted">{preview.restaurant_name}</span>
          </div>
          <button type="button" className="btn ghost" onClick={onCancel}>
            Close
          </button>
        </div>

        <ul className="preview-items">
          {preview.items.map((item) => (
            <li key={item.id} className="preview-row">
              <span>
                {item.dish_name} × {item.quantity} (₹{item.unit_price})
              </span>
              <strong>₹{item.line_total}</strong>
            </li>
          ))}
        </ul>

        <div className="preview-summary">
          <div className="preview-row">
            <span>Total</span>
            <strong>₹{preview.total_amount}</strong>
          </div>
          {preview.estimated_delivery_minutes != null && (
            <div className="preview-row">
              <span>Estimated Delivery</span>
              <span>~{preview.estimated_delivery_minutes} mins</span>
            </div>
          )}
          {preview.budget != null && (
            <div className="preview-row">
              <span>Budget (₹{preview.budget})</span>
              <span>
                {preview.within_budget ? "Within budget" : "Exceeds budget"}
              </span>
            </div>
          )}
        </div>

        <label className="field">
          <span>Delivery Address</span>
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
            {placing ? "Placing Order..." : "Confirm & Place Order"}
          </button>
        </div>
      </div>
    </div>
  );
}
