import { useMemo } from "react";
import type { Restaurant } from "../types";
import { getCuisineEmoji, IconSparkles } from "./Icons";
import { RestaurantCard } from "./RestaurantCard";

interface RestaurantGridProps {
  restaurants: Restaurant[];
  loading: boolean;
  error: string | null;
  city: string | null;
  diet: string | null;
  searchQuery: string;
  selectedCuisine: string;
  openOnly: boolean;
  onSelectCuisine: (cuisine: string) => void;
  onToggleOpenOnly: () => void;
  onSelectRestaurant: (restaurant: Restaurant) => void;
  onOpenGenie: () => void;
}

export function RestaurantGrid({
  restaurants,
  loading,
  error,
  city,
  diet,
  searchQuery,
  selectedCuisine,
  openOnly,
  onSelectCuisine,
  onToggleOpenOnly,
  onSelectRestaurant,
  onOpenGenie,
}: RestaurantGridProps) {
  const cuisines = useMemo(() => {
    const unique = Array.from(new Set(restaurants.map((r) => r.cuisine))).sort();
    return ["All", ...unique];
  }, [restaurants]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return restaurants.filter((r) => {
      if (openOnly && !r.is_open) return false;
      if (selectedCuisine !== "All" && r.cuisine !== selectedCuisine) return false;
      if (q) {
        return (
          r.name.toLowerCase().includes(q) ||
          r.cuisine.toLowerCase().includes(q) ||
          r.city.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [restaurants, searchQuery, selectedCuisine, openOnly]);

  const openCount = restaurants.filter((r) => r.is_open).length;

  return (
    <section className="discover-view">
      <div className="hero-banner">
        <div className="hero-copy">
          <span className="hero-eyebrow">
            {city ? `Delivering in ${city}` : "All Cities"} ·{" "}
            {diet ? `${diet.toUpperCase()} Guardrails Active` : "Smart Ordering"}
          </span>
          <h1>Discover fresh dishes, safely matched to your diet.</h1>
          <p>
            Browse live restaurants from the catalog or ask Genie AI to filter
            by spice, allergens, budget, and delivery time.
          </p>
          <div className="hero-actions">
            <button type="button" className="btn primary" onClick={onOpenGenie}>
              <IconSparkles size={16} />
              Ask Genie AI
            </button>
            <div className="hero-stat">
              <strong>{openCount}</strong>
              <span>open right now</span>
            </div>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="art-orb orb-1">🍛</div>
          <div className="art-orb orb-2">🥗</div>
          <div className="art-orb orb-3">🍜</div>
        </div>
      </div>

      <div className="filter-bar">
        <div className="cuisine-chips" role="tablist" aria-label="Filter by cuisine">
          {cuisines.map((c) => (
            <button
              key={c}
              type="button"
              className={`cuisine-chip ${selectedCuisine === c ? "active" : ""}`}
              onClick={() => onSelectCuisine(c)}
            >
              {c !== "All" && (
                <span aria-hidden="true">{getCuisineEmoji(c)}</span>
              )}
              <span>{c}</span>
            </button>
          ))}
        </div>

        <label className="toggle-pill">
          <input
            type="checkbox"
            checked={openOnly}
            onChange={onToggleOpenOnly}
          />
          <span>Open only</span>
        </label>
      </div>

      {error && <div className="alert error">{error}</div>}

      {loading ? (
        <div className="restaurant-grid" aria-label="Loading restaurants">
          {Array.from({ length: 8 }).map((_, idx) => (
            <div key={idx} className="skeleton-card restaurant-skeleton" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="empty-card">
          No restaurants match your current filters. Try clearing the search or
          switching cuisine.
        </div>
      ) : (
        <div className="restaurant-grid">
          {filtered.map((restaurant) => (
            <RestaurantCard
              key={restaurant.id}
              restaurant={restaurant}
              onSelect={onSelectRestaurant}
            />
          ))}
        </div>
      )}
    </section>
  );
}
