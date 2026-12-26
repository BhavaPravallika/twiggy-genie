import { useState } from "react";
import type { CartItem } from "../types";
import { getDishImageUrl } from "../utils/foodImages";
import { IconTrash } from "./Icons";

interface CartItemCardProps {
  item: CartItem;
  disabled: boolean;
  onUpdateQty: (itemId: string, quantity: number) => void;
  onRemove: (itemId: string) => void;
}

export function CartItemCard({
  item,
  disabled,
  onUpdateQty,
  onRemove,
}: CartItemCardProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const thumbUrl = !imgFailed ? getDishImageUrl(item.dish_name) : null;
  const vegClass =
    item.veg_type === "veg"
      ? "veg"
      : item.veg_type === "egg"
      ? "egg"
      : "nonveg";

  return (
    <li className="cart-item-card">
      <div className="cart-item-row">
        <div className="cart-thumb-wrap">
          {thumbUrl ? (
            <img
              src={thumbUrl}
              alt={item.dish_name}
              className="cart-thumb"
              loading="lazy"
              onError={() => setImgFailed(true)}
            />
          ) : (
            <span className="cart-thumb-fallback" aria-hidden="true">
              🍽️
            </span>
          )}
        </div>

        <div className="cart-item-details">
          <div className="cart-item-head">
            <div className="cart-item-title">
              <span className={`veg-dot ${vegClass}`} title={item.veg_type} />
              <strong>{item.dish_name}</strong>
            </div>
            <button
              type="button"
              className="icon-btn"
              aria-label={`Remove ${item.dish_name}`}
              disabled={disabled}
              onClick={() => onRemove(item.id)}
            >
              <IconTrash size={14} />
            </button>
          </div>

          <div className="cart-item-meta">
            <span>₹{item.unit_price} each</span>
            {item.jain_friendly && <span className="tag-pill jain">Jain</span>}
          </div>

          <div className="cart-item-bottom">
            <div className="qty-stepper" aria-label={`Quantity for ${item.dish_name}`}>
              <button
                type="button"
                disabled={disabled}
                onClick={() =>
                  item.quantity > 1
                    ? onUpdateQty(item.id, item.quantity - 1)
                    : onRemove(item.id)
                }
              >
                −
              </button>
              <span>{item.quantity}</span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onUpdateQty(item.id, item.quantity + 1)}
              >
                +
              </button>
            </div>
            <strong className="cart-line-price">₹{item.line_total}</strong>
          </div>
        </div>
      </div>
    </li>
  );
}
