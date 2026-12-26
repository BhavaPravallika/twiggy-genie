import { useState } from "react";
import type { Dish, RestaurantMenu } from "../types";
import { getCuisineImageUrl, getDishImageUrl } from "../utils/foodImages";
import {
  getCuisineEmoji,
  getCuisineTone,
  IconBack,
  IconClock,
  IconStar,
} from "./Icons";

interface RestaurantMenuProps {
  menu: RestaurantMenu;
  loading: boolean;
  addingDishId: string | null;
  onBack: () => void;
  onAddDish: (dish: Dish) => void;
}

function DishCard({
  dish,
  restaurantOpen,
  isAdding,
  onAddDish,
}: {
  dish: Dish;
  restaurantOpen: boolean;
  isAdding: boolean;
  onAddDish: (dish: Dish) => void;
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const imageUrl = !imgFailed ? getDishImageUrl(dish.name) : null;
  const vegClass =
    dish.veg_type === "veg"
      ? "veg"
      : dish.veg_type === "egg"
      ? "egg"
      : "nonveg";

  return (
    <article className="dish-card">
      <div className="dish-card-media">
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={dish.name}
            className="dish-photo"
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
        ) : (
          <div className="dish-photo-fallback" aria-hidden="true">
            🍽️
          </div>
        )}
        <span className="dish-rating-float">
          <IconStar size={11} /> {dish.rating.toFixed(1)}
        </span>
      </div>

      <div className="dish-card-top">
        <div className="dish-tags">
          <span className={`veg-dot ${vegClass}`} title={dish.veg_type} />
          <span className="dish-type-label">{dish.veg_type}</span>
          {dish.jain_friendly && <span className="tag-pill jain">Jain</span>}
          {dish.spice_level >= 3 && (
            <span className="tag-pill spice">Spice {dish.spice_level}/5</span>
          )}
        </div>
      </div>

      <h3>{dish.name}</h3>

      <div className="dish-meta-row">
        <span className="muted-inline">
          <IconClock size={12} /> ~{dish.prep_minutes} min prep
        </span>
        {dish.allergens.length > 0 && (
          <span className="allergen-note">
            Contains: {dish.allergens.join(", ")}
          </span>
        )}
      </div>

      <div className="dish-card-bottom">
        <strong className="dish-price">₹{dish.price}</strong>
        <button
          type="button"
          className="btn primary sm"
          disabled={!restaurantOpen || isAdding}
          onClick={() => onAddDish(dish)}
        >
          {isAdding ? "Adding..." : "Add to Cart"}
        </button>
      </div>
    </article>
  );
}

export function RestaurantMenu({
  menu,
  loading,
  addingDishId,
  onBack,
  onAddDish,
}: RestaurantMenuProps) {
  const [heroImgFailed, setHeroImgFailed] = useState(false);
  const { restaurant, dishes } = menu;
  const priceLabel = "₹".repeat(Math.max(1, Math.min(3, restaurant.price_band)));
  const heroImageUrl = !heroImgFailed
    ? getCuisineImageUrl(restaurant.cuisine)
    : null;

  return (
    <section className="menu-view">
      <button type="button" className="back-link" onClick={onBack}>
        <IconBack size={16} />
        Back to Restaurants
      </button>

      <div className={`menu-hero ${getCuisineTone(restaurant.cuisine)}`}>
        <div className="menu-hero-content">
          {heroImageUrl ? (
            <img
              src={heroImageUrl}
              alt={restaurant.name}
              className="menu-hero-thumb"
              onError={() => setHeroImgFailed(true)}
            />
          ) : (
            <span className="menu-hero-emoji" aria-hidden="true">
              {getCuisineEmoji(restaurant.cuisine)}
            </span>
          )}
          <div>
            <div className="menu-hero-badges">
              <span className={`open-badge inline ${restaurant.is_open ? "open" : "closed"}`}>
                {restaurant.is_open ? "Open Now" : "Currently Closed"}
              </span>
              <span className="rating-badge inline">
                <IconStar size={12} /> {restaurant.rating.toFixed(1)}
              </span>
              <span className="pill-soft">{restaurant.cuisine}</span>
              <span className="pill-soft">{priceLabel}</span>
            </div>
            <h1>{restaurant.name}</h1>
            <p className="menu-hero-sub">
              {restaurant.city} · <IconClock size={13} /> {restaurant.open_hours} IST · {dishes.length} dishes
            </p>
          </div>
        </div>
      </div>

      {!restaurant.is_open && (
        <div className="alert warning">
          This restaurant is currently marked closed and cannot accept new orders.
        </div>
      )}

      {loading ? (
        <div className="dish-grid" aria-label="Loading menu">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="skeleton-card dish-skeleton" />
          ))}
        </div>
      ) : (
        <div className="dish-grid">
          {dishes.map((dish) => (
            <DishCard
              key={dish.id}
              dish={dish}
              restaurantOpen={restaurant.is_open}
              isAdding={addingDishId === dish.id}
              onAddDish={onAddDish}
            />
          ))}
        </div>
      )}
    </section>
  );
}
