"""Restaurant and menu API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.models import Dish, Restaurant
from backend.schemas import DishResponse, RestaurantMenuResponse, RestaurantResponse

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=list[RestaurantResponse])
def list_restaurants(
    city: str | None = Query(default=None, description="Optional city filter"),
    cuisine: str | None = Query(default=None, description="Optional cuisine filter"),
    is_open: bool | None = Query(default=None, description="Optional open status filter"),
    db: Session = Depends(get_db),
) -> list[RestaurantResponse]:
    """List restaurants from the database, ordered by ID."""
    stmt = select(Restaurant).order_by(Restaurant.id)
    if city is not None:
        stmt = stmt.where(Restaurant.city == city)
    if cuisine is not None:
        stmt = stmt.where(Restaurant.cuisine == cuisine)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))

    restaurants = db.scalars(stmt).all()
    return [RestaurantResponse.model_validate(restaurant) for restaurant in restaurants]


@router.get("/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
) -> RestaurantMenuResponse:
    """Retrieve a restaurant's details and all of its dishes."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    stmt = (
        select(Dish)
        .options(selectinload(Dish.allergen_links))
        .where(Dish.restaurant_id == restaurant_id)
        .order_by(Dish.id)
    )
    dishes = db.scalars(stmt).all()

    return RestaurantMenuResponse(
        restaurant=RestaurantResponse.model_validate(restaurant),
        dishes=[
            DishResponse(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=dish.allergen_codes,
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=float(dish.rating),
            )
            for dish in dishes
        ],
    )
