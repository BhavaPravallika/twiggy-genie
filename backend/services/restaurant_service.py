"""Reusable restaurant search and menu query services."""

from __future__ import annotations

import math
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.models import Dish, Restaurant, UserProfile
from backend.services.guardrails import (
    IST_TIMEZONE,
    get_ist_now,
    is_within_open_hours,
)


def _dish_matches_diet(dish: Dish, diet: str | None) -> bool:
    if diet is None:
        return True
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "eggetarian":
        return dish.veg_type in {"veg", "egg"}
    if diet == "jain":
        return dish.jain_friendly and dish.veg_type == "veg"
    return True  # nonveg allows veg, egg, and nonveg


def _estimate_restaurant_eta(
    restaurant: Restaurant,
    prep_minutes: int,
    user_lat: float | None,
    user_lng: float | None,
) -> int:
    if user_lat is None or user_lng is None:
        return prep_minutes + 15

    lat1, lng1 = math.radians(restaurant.lat), math.radians(restaurant.lng)
    lat2, lng2 = math.radians(user_lat), math.radians(user_lng)
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    )
    distance_km = 2 * 6371.0 * math.asin(math.sqrt(a))
    travel_minutes = max(5, round((distance_km / 24.0) * 60))
    return prep_minutes + travel_minutes


def search_restaurants_for_user(
    db: Session,
    *,
    profile: UserProfile | None,
    city: str,
    cuisine: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    minimum_rating: float | None = None,
    maximum_price: int | None = None,
    maximum_eta: int | None = None,
    now_ist: datetime | None = None,
) -> list[dict[str, object]]:
    """Search currently open restaurants in a city matching dietary/filter criteria."""
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes).selectinload(Dish.allergen_links))
        .where(
            func.lower(Restaurant.city) == city.strip().lower(),
            Restaurant.is_open.is_(True),
        )
        .order_by(Restaurant.rating.desc(), Restaurant.id)
    )

    if cuisine is not None and cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if minimum_rating is not None:
        stmt = stmt.where(Restaurant.rating >= minimum_rating)

    current_dt = (now_ist or get_ist_now()).astimezone(IST_TIMEZONE)
    effective_diet = diet or (profile.diet if profile else None)
    effective_allergens = {
        code.strip().lower()
        for code in (
            allergens if allergens is not None else (profile.allergens if profile else [])
        )
    }
    user_lat = profile.address_lat if profile else None
    user_lng = profile.address_lng if profile else None

    results: list[dict[str, object]] = []
    for restaurant in db.scalars(stmt).all():
        if not is_within_open_hours(
            restaurant.open_time,
            restaurant.close_time,
            restaurant.is_overnight,
            current_dt.time(),
        ):
            continue

        matching_dishes: list[Dish] = []
        matching_etas: list[int] = []
        for dish in restaurant.dishes:
            if not _dish_matches_diet(dish, effective_diet):
                continue
            if effective_allergens and (set(dish.allergen_codes) & effective_allergens):
                continue
            if maximum_price is not None and dish.price > maximum_price:
                continue
            eta = _estimate_restaurant_eta(
                restaurant, dish.prep_minutes, user_lat, user_lng
            )
            if maximum_eta is not None and eta > maximum_eta:
                continue
            matching_dishes.append(dish)
            matching_etas.append(eta)

        if not matching_dishes:
            continue

        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": float(restaurant.rating),
                "price_band": restaurant.price_band,
                "open_hours": restaurant.open_hours,
                "is_open": restaurant.is_open,
                "matching_dish_count": len(matching_dishes),
                "min_dish_price": min(dish.price for dish in matching_dishes),
                "estimated_min_eta_minutes": min(matching_etas),
                "description": restaurant.description,
            }
        )

    return results


def get_restaurant_menu_details(
    db: Session,
    *,
    restaurant_id: str,
    now_ist: datetime | None = None,
) -> dict[str, object]:
    """Return restaurant metadata and all dishes for a restaurant."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    dishes = db.scalars(
        select(Dish)
        .options(selectinload(Dish.allergen_links))
        .where(Dish.restaurant_id == restaurant_id)
        .order_by(Dish.id)
    ).all()

    current_dt = (now_ist or get_ist_now()).astimezone(IST_TIMEZONE)
    currently_open = restaurant.is_open and is_within_open_hours(
        restaurant.open_time,
        restaurant.close_time,
        restaurant.is_overnight,
        current_dt.time(),
    )

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating),
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "is_currently_open_ist": currently_open,
            "price_band": restaurant.price_band,
            "description": restaurant.description,
        },
        "dishes": [
            {
                "dish_id": dish.id,
                "name": dish.name,
                "price": dish.price,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": dish.allergen_codes,
                "spice_level": dish.spice_level,
                "rating": float(dish.rating),
                "prep_minutes": dish.prep_minutes,
            }
            for dish in dishes
        ],
    }
