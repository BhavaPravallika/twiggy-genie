"""Authenticated order preview, placement, tracking, and lifecycle endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import User
from backend.schemas import (
    OrderAdvanceRequest,
    OrderPlaceRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackResponse,
)
from backend.services.order_service import (
    advance_order_status,
    cancel_order,
    get_order_details,
    list_user_orders,
    place_order,
    preview_order,
    track_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_user_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    """Validate cart and guardrails, returning a single-use confirmation ID."""
    return preview_order(db, current_user)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderPlaceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Place an order using a valid, unexpired single-use confirmation ID."""
    return place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        additional_confirmation=payload.additional_confirmation,
        delivery_address=payload.delivery_address,
        delivery_lat=payload.delivery_lat,
        delivery_lng=payload.delivery_lng,
    )


@router.get("", response_model=list[OrderResponse])
def get_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderResponse]:
    """List all orders belonging to the authenticated user."""
    return list_user_orders(db, current_user)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """View details for an order belonging to the authenticated user."""
    return get_order_details(db, current_user, order_id)


@router.get("/{order_id}/track", response_model=OrderTrackResponse)
def track_user_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderTrackResponse:
    """Track current order status and estimated ETA."""
    return track_order(db, current_user, order_id)


@router.post("/{order_id}/advance", response_model=OrderResponse)
def simulate_order_progress(
    order_id: uuid.UUID,
    payload: OrderAdvanceRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Controlled order-status simulator advancing valid lifecycle states."""
    target = payload.target_status if payload is not None else None
    return advance_order_status(db, current_user, order_id, target_status=target)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_user_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Cancel an eligible order owned by the authenticated user."""
    return cancel_order(db, current_user, order_id)
