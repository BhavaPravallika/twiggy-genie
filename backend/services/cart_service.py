"""Cart business logic with strict user isolation and guardrail enforcement."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from backend.models import Cart, CartItem, Dish, OrderConfirmation, Restaurant, User
from backend.schemas import CartItemResponse, CartResponse
from backend.services.guardrails import (
    validate_dish_for_profile,
    validate_restaurant_open,
)


def _load_active_cart(db: Session, user_id: uuid.UUID) -> Cart | None:
    stmt = (
        select(Cart)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items)
            .selectinload(CartItem.dish)
            .selectinload(Dish.allergen_links),
        )
        .where(Cart.user_id == user_id, Cart.status == "active")
        .execution_options(populate_existing=True)
    )
    return db.scalar(stmt)


def get_or_create_active_cart(db: Session, user_id: uuid.UUID) -> Cart:
    """Return the authenticated user's active cart, creating one if absent."""
    cart = _load_active_cart(db, user_id)
    if cart is None:
        cart = Cart(user_id=user_id, status="active")
        db.add(cart)
        db.flush()
        cart = _load_active_cart(db, user_id)
        assert cart is not None
    return cart


def invalidate_pending_confirmations(db: Session, cart_id: uuid.UUID) -> None:
    """Invalidate any unused confirmation tokens linked to this cart."""
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.status == "pending",
        )
        .values(status="invalidated")
    )


def build_cart_response(cart: Cart) -> CartResponse:
    """Serialize an active Cart ORM instance into CartResponse."""
    items_out: list[CartItemResponse] = []
    total_items = 0
    total_amount = 0

    for item in sorted(cart.items, key=lambda row: row.created_at):
        line_total = item.unit_price * item.quantity
        total_items += item.quantity
        total_amount += line_total
        items_out.append(
            CartItemResponse(
                id=item.id,
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                veg_type=item.dish.veg_type,
                jain_friendly=item.dish.jain_friendly,
                allergens=item.dish.allergen_codes,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=line_total,
                notes=item.notes,
            )
        )

    return CartResponse(
        cart_id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant.name if cart.restaurant else None,
        items=items_out,
        total_items=total_items,
        total_amount=total_amount,
    )


def get_cart_view(db: Session, user: User) -> CartResponse:
    """Fetch or create the user's active cart and return its serialized view."""
    cart = get_or_create_active_cart(db, user.id)
    db.commit()
    return build_cart_response(cart)


def add_item_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    notes: str | None = None,
    now_ist: datetime | None = None,
) -> CartResponse:
    """Validate guardrails and add a dish to the authenticated user's cart."""
    if user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User profile is missing.",
        )

    dish = db.scalar(
        select(Dish)
        .options(selectinload(Dish.allergen_links))
        .where(Dish.id == dish_id)
    )
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' not found.",
        )

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{dish.restaurant_id}' not found.",
        )

    validate_restaurant_open(restaurant, now_ist=now_ist)
    validate_dish_for_profile(dish, user.profile)

    cart = get_or_create_active_cart(db, user.id)
    if (
        cart.restaurant_id is not None
        and cart.restaurant_id != dish.restaurant_id
        and len(cart.items) > 0
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Your active cart contains items from another restaurant "
                f"({cart.restaurant_id}). Clear your cart before adding dishes "
                f"from {dish.restaurant_id}."
            ),
        )

    cart.restaurant_id = dish.restaurant_id
    existing_item = next(
        (item for item in cart.items if item.dish_id == dish.id), None
    )
    if existing_item is None:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
                notes=notes,
            )
        )
    else:
        existing_item.quantity += quantity
        existing_item.unit_price = dish.price
        if notes is not None:
            existing_item.notes = notes

    invalidate_pending_confirmations(db, cart.id)
    db.commit()

    refreshed = _load_active_cart(db, user.id)
    assert refreshed is not None
    return build_cart_response(refreshed)


def update_cart_item_quantity(
    db: Session,
    user: User,
    *,
    item_id: uuid.UUID,
    quantity: int,
    now_ist: datetime | None = None,
) -> CartResponse:
    """Update quantity of a cart item owned by the authenticated user."""
    if user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User profile is missing.",
        )

    cart = _load_active_cart(db, user.id)
    if cart is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    target_item = next((item for item in cart.items if item.id == item_id), None)
    if target_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    restaurant = db.get(Restaurant, target_item.dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )

    validate_restaurant_open(restaurant, now_ist=now_ist)
    validate_dish_for_profile(target_item.dish, user.profile)

    target_item.quantity = quantity
    target_item.unit_price = target_item.dish.price
    invalidate_pending_confirmations(db, cart.id)
    db.commit()

    refreshed = _load_active_cart(db, user.id)
    assert refreshed is not None
    return build_cart_response(refreshed)


def remove_cart_item(
    db: Session,
    user: User,
    *,
    item_id: uuid.UUID,
) -> CartResponse:
    """Remove a cart item owned by the authenticated user."""
    cart = _load_active_cart(db, user.id)
    if cart is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    target_item = next((item for item in cart.items if item.id == item_id), None)
    if target_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    db.delete(target_item)
    db.flush()

    remaining = db.scalars(
        select(CartItem.id).where(CartItem.cart_id == cart.id)
    ).all()
    if not remaining:
        cart.restaurant_id = None

    invalidate_pending_confirmations(db, cart.id)
    db.commit()

    refreshed = _load_active_cart(db, user.id)
    assert refreshed is not None
    return build_cart_response(refreshed)


def clear_cart(db: Session, user: User) -> CartResponse:
    """Remove all items from the authenticated user's active cart."""
    cart = get_or_create_active_cart(db, user.id)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    invalidate_pending_confirmations(db, cart.id)
    db.commit()

    refreshed = _load_active_cart(db, user.id)
    assert refreshed is not None
    return build_cart_response(refreshed)
