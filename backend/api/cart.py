"""Authenticated shopping cart API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import User
from backend.schemas import CartItemAddRequest, CartItemUpdateRequest, CartResponse
from backend.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    get_cart_view,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """View the authenticated user's active cart."""
    return get_cart_view(db, current_user)


@router.post("/items", response_model=CartResponse)
def add_to_cart(
    payload: CartItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Add a dish to the authenticated user's active cart."""
    return add_item_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        notes=payload.notes,
    )


@router.patch("/items/{item_id}", response_model=CartResponse)
def update_item_quantity(
    item_id: uuid.UUID,
    payload: CartItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Update quantity for an item in the authenticated user's active cart."""
    return update_cart_item_quantity(
        db,
        current_user,
        item_id=item_id,
        quantity=payload.quantity,
    )


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_cart_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Remove a single item from the authenticated user's active cart."""
    return remove_cart_item(db, current_user, item_id=item_id)


@router.delete("", response_model=CartResponse)
def empty_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Clear all items from the authenticated user's active cart."""
    return clear_cart(db, current_user)
