"""Order preview, confirmation security, placement, and lifecycle simulator."""

from __future__ import annotations

import hashlib
import math
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.auth import generate_token, hash_token
from backend.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from backend.schemas import (
    OrderItemResponse,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackResponse,
)
from backend.services.cart_service import (
    build_cart_response,
    invalidate_pending_confirmations,
)
from backend.services.guardrails import (
    validate_dish_for_profile,
    validate_restaurant_open,
)

CONFIRMATION_TTL_MINUTES = 15
HIGH_VALUE_THRESHOLD_INR = 2000

VALID_NEXT_STATUS: dict[str, str] = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}

CANCELLABLE_STATUSES = frozenset({"PLACED", "ACCEPTED"})


def compute_cart_fingerprint(cart: Cart) -> str:
    """Compute a deterministic SHA-256 fingerprint of cart restaurant and items."""
    parts = [cart.restaurant_id or ""]
    for item in sorted(cart.items, key=lambda row: row.dish_id):
        parts.append(f"{item.dish_id}:{item.quantity}:{item.unit_price}")
    payload = "|".join(parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _estimate_eta_minutes(
    restaurant: Restaurant,
    cart: Cart,
    delivery_lat: float | None,
    delivery_lng: float | None,
) -> int:
    max_prep = max((item.dish.prep_minutes for item in cart.items), default=15)
    if delivery_lat is None or delivery_lng is None:
        return max_prep + 15

    # Haversine distance in km at ~24 km/h average urban delivery speed.
    lat1, lng1 = math.radians(restaurant.lat), math.radians(restaurant.lng)
    lat2, lng2 = math.radians(delivery_lat), math.radians(delivery_lng)
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    )
    distance_km = 2 * 6371.0 * math.asin(math.sqrt(a))
    travel_minutes = max(5, round((distance_km / 24.0) * 60))
    return max_prep + travel_minutes


def _load_active_cart_for_order(db: Session, user_id: uuid.UUID) -> Cart | None:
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


def _serialize_order(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name,
        status=order.status,  # type: ignore[arg-type]
        total_amount=order.total_amount,
        delivery_address=order.delivery_address,
        delivery_lat=order.delivery_lat,
        delivery_lng=order.delivery_lng,
        estimated_eta_minutes=order.estimated_eta_minutes,
        items=[OrderItemResponse.model_validate(item) for item in order.items],
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def preview_order(
    db: Session,
    user: User,
    *,
    now_ist: datetime | None = None,
) -> OrderPreviewResponse:
    """Validate cart, guardrails, and budget, returning a single-use confirmation ID."""
    if user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User profile is missing.",
        )

    cart = _load_active_cart_for_order(db, user.id)
    if cart is None or not cart.items or cart.restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot preview an empty cart.",
        )

    validate_restaurant_open(cart.restaurant, now_ist=now_ist)
    for item in cart.items:
        validate_dish_for_profile(item.dish, user.profile)
        item.unit_price = item.dish.price

    total_amount = sum(item.unit_price * item.quantity for item in cart.items)
    budget = user.profile.budget
    within_budget = (total_amount <= budget) if budget is not None else None
    requires_extra = total_amount > HIGH_VALUE_THRESHOLD_INR

    invalidate_pending_confirmations(db, cart.id)

    raw_confirmation_id = generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    confirmation = OrderConfirmation(
        order_id=None,
        user_id=user.id,
        cart_id=cart.id,
        confirmation_token=hash_token(raw_confirmation_id),
        cart_fingerprint=compute_cart_fingerprint(cart),
        status="pending",
        amount_snapshot=total_amount,
        requires_reconfirmation=requires_extra,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    cart_view = build_cart_response(cart)
    if requires_extra:
        message = (
            f"Order total (INR {total_amount}) exceeds INR {HIGH_VALUE_THRESHOLD_INR}. "
            "Explicit additional confirmation is required before placing this order."
        )
    elif within_budget is False:
        message = (
            f"Order total (INR {total_amount}) exceeds your budget (INR {budget}). "
            "Confirm to proceed."
        )
    else:
        message = "Order preview ready. Confirm with confirmation_id to place order."

    return OrderPreviewResponse(
        confirmation_id=raw_confirmation_id,
        expires_at=expires_at,
        restaurant_id=cart.restaurant.id,
        restaurant_name=cart.restaurant.name,
        items=cart_view.items,
        total_amount=total_amount,
        budget=budget,
        within_budget=within_budget,
        requires_additional_confirmation=requires_extra,
        message=message,
    )


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    additional_confirmation: bool = False,
    delivery_address: str | None = None,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
    now_ist: datetime | None = None,
) -> OrderResponse:
    """Atomically validate confirmation and place an order inside a DB transaction."""
    if user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User profile is missing.",
        )

    token_hash = hash_token(confirmation_id)
    now_utc = datetime.now(timezone.utc)

    # Lock confirmation row to prevent concurrent duplicate order placement.
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.confirmation_token == token_hash)
        .with_for_update()
    )
    if confirmation is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid confirmation ID.",
        )

    if confirmation.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Confirmation ID does not belong to the authenticated user.",
        )

    if confirmation.status == "consumed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation ID has already been used.",
        )

    if confirmation.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Confirmation ID is no longer valid (status: {confirmation.status}).",
        )

    if confirmation.expires_at <= now_utc:
        confirmation.status = "expired"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation ID has expired. Generate a new order preview.",
        )

    cart = _load_active_cart_for_order(db, user.id)
    if (
        cart is None
        or cart.id != confirmation.cart_id
        or not cart.items
        or cart.restaurant is None
    ):
        confirmation.status = "invalidated"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart is empty or no longer active. Generate a new order preview.",
        )

    if compute_cart_fingerprint(cart) != confirmation.cart_fingerprint:
        confirmation.status = "invalidated"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart contents changed after preview. Generate a new order preview.",
        )

    if confirmation.requires_reconfirmation and not additional_confirmation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Order total (INR {confirmation.amount_snapshot}) exceeds "
                f"INR {HIGH_VALUE_THRESHOLD_INR}. Explicit additional_confirmation=true "
                "is required."
            ),
        )

    # Re-validate restaurant availability and dish guardrails at placement time.
    validate_restaurant_open(cart.restaurant, now_ist=now_ist)
    for item in cart.items:
        validate_dish_for_profile(item.dish, user.profile)

    # Never source delivery address from restaurant descriptions.
    resolved_address = (
        delivery_address.strip()
        if delivery_address and delivery_address.strip()
        else (user.profile.default_address or "").strip()
    )
    if not resolved_address:
        resolved_city = user.profile.city or cart.restaurant.city
        resolved_address = f"Default delivery location, {resolved_city}"

    resolved_lat = (
        delivery_lat if delivery_lat is not None else user.profile.address_lat
    )
    resolved_lng = (
        delivery_lng if delivery_lng is not None else user.profile.address_lng
    )

    total_amount = sum(item.unit_price * item.quantity for item in cart.items)
    eta_minutes = _estimate_eta_minutes(
        cart.restaurant, cart, resolved_lat, resolved_lng
    )

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant.id,
        cart_id=cart.id,
        status="PLACED",
        total_amount=total_amount,
        delivery_address=resolved_address,
        delivery_lat=resolved_lat,
        delivery_lng=resolved_lng,
        estimated_eta_minutes=eta_minutes,
    )
    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish.id,
                dish_name=item.dish.name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=item.unit_price * item.quantity,
            )
        )

    cart.status = "converted"
    confirmation.status = "consumed"
    confirmation.order_id = order.id
    confirmation.responded_at = now_utc

    db.commit()

    created = db.scalar(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.id == order.id)
    )
    assert created is not None
    return _serialize_order(created)


def list_user_orders(db: Session, user: User) -> list[OrderResponse]:
    """List all orders belonging strictly to the authenticated user."""
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()
    return [_serialize_order(order) for order in orders]


def _get_owned_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    return order


def get_order_details(
    db: Session, user: User, order_id: uuid.UUID
) -> OrderResponse:
    """Return full details for a single order owned by the authenticated user."""
    return _serialize_order(_get_owned_order(db, user, order_id))


def track_order(
    db: Session, user: User, order_id: uuid.UUID
) -> OrderTrackResponse:
    """Return current status and ETA for an order owned by the user."""
    order = _get_owned_order(db, user, order_id)
    return OrderTrackResponse(
        order_id=order.id,
        status=order.status,  # type: ignore[arg-type]
        estimated_eta_minutes=order.estimated_eta_minutes,
        updated_at=order.updated_at,
    )


def advance_order_status(
    db: Session,
    user: User,
    order_id: uuid.UUID,
    *,
    target_status: str | None = None,
) -> OrderResponse:
    """Advance an order along PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    order = _get_owned_order(db, user, order_id)

    if order.status == "CANCELLED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cancelled orders cannot advance.",
        )

    if order.status == "DELIVERED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Delivered orders have already reached terminal status.",
        )

    expected_next = VALID_NEXT_STATUS.get(order.status)
    if expected_next is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot advance order from status '{order.status}'.",
        )

    if target_status is not None and target_status != expected_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid status transition: {order.status} -> {target_status}. "
                f"Expected next status: {expected_next}."
            ),
        )

    if order.status == "PLACED" and not order.restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Closed restaurant '{order.restaurant.name}' ({order.restaurant.id}) "
                "cannot accept orders."
            ),
        )

    order.status = expected_next
    db.commit()
    db.refresh(order)
    return _serialize_order(order)


def cancel_order(db: Session, user: User, order_id: uuid.UUID) -> OrderResponse:
    """Cancel an eligible order owned by the authenticated user."""
    order = _get_owned_order(db, user, order_id)

    if order.status == "CANCELLED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is already cancelled.",
        )

    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Orders in '{order.status}' status cannot be cancelled.",
        )

    order.status = "CANCELLED"
    db.commit()
    db.refresh(order)
    return _serialize_order(order)
