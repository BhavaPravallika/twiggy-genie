import { useState } from "react";
import type { Restaurant } from "../types";
import { getCuisineImageUrl } from "../utils/foodImages";
import {
  getCuisineEmoji,
  getCuisineTone,
  IconClock,
  IconStar,
} from "./Icons";

interface RestaurantCardProps {
  restaurant: Restaurant;
  onSelect: (restaurant: Restaurant) => void;
}

export function RestaurantCard({ restaurant, onSelect }: RestaurantCardProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const priceLabel = "₹".repeat(Math.max(1, Math.min(3, restaurant.price_band)));
  const tone = getCuisineTone(restaurant.cuisine);
  const imageUrl = !imgFailed ? getCuisineImageUrl(restaurant.cuisine) : null;

  return (
    <button
      type="button"
      className={`restaurant-card ${restaurant.is_open ? "" : "closed"}`}
      onClick={() => onSelect(restaurant)}
    >
      <div className={`restaurant-visual ${tone}`}>
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={`${restaurant.name} — ${restaurant.cuisine}`}
            className="restaurant-photo"
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
        ) : (
          <span className="restaurant-emoji" aria-hidden="true">
            {getCuisineEmoji(restaurant.cuisine)}
          </span>
        )}
        <span className={`open-badge ${restaurant.is_open ? "open" : "closed"}`}>
          {restaurant.is_open ? "Open" : "Closed"}
        </span>
        <span className="rating-badge">
          <IconStar size={12} />
          {restaurant.rating.toFixed(1)}
        </span>
      </div>

      <div className="restaurant-body">
        <div className="restaurant-title-row">
          <h3>{restaurant.name}</h3>
          <span className="price-band" title={`Price band ${restaurant.price_band}`}>
            {priceLabel}
          </span>
        </div>

        <p className="restaurant-meta">
          <span>{restaurant.cuisine}</span>
          <span className="dot">•</span>
          <span>{restaurant.city}</span>
        </p>

        <div className="restaurant-footer">
          <span className="hours-pill">
            <IconClock size={12} />
            {restaurant.open_hours}
          </span>
          <span className="view-menu-link">View Menu →</span>
        </div>
      </div>
    </button>
  );
}
