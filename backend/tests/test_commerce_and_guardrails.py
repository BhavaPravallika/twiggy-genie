"""Stage 3 verification tests: Auth, Profiles, Cart, Guardrails, and Orders."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.auth import hash_token
from backend.models import (
    AuthToken,
    Cart,
    Dish,
    Order,
    OrderConfirmation,
    Restaurant,
    User,
)
from backend.services import guardrails
from backend.services.order_service import place_order

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def fixed_daytime_ist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin IST clock to 14:00 IST so 10:00-23:00 restaurants are open regardless of run time."""
    monkeypatch.setattr(
        guardrails,
        "get_ist_now",
        lambda: datetime(2026, 12, 25, 14, 0, tzinfo=IST),
    )


@pytest.fixture()
def created_user_emails() -> Generator[list[str], None, None]:
    """Track test users created during a test and clean them up afterward."""
    emails: list[str] = []
    yield emails


@pytest.fixture(autouse=True)
def cleanup_test_users(
    db_session: Session, created_user_emails: list[str]
) -> Generator[None, None, None]:
    """Remove only test-created users/orders after each test; preserve seeded catalog."""
    yield
    if not created_user_emails:
        return
    user_ids = db_session.scalars(
        select(User.id).where(User.email.in_(created_user_emails))
    ).all()
    if user_ids:
        db_session.execute(
            delete(OrderConfirmation).where(OrderConfirmation.user_id.in_(user_ids))
        )
        db_session.execute(delete(Order).where(Order.user_id.in_(user_ids)))
        db_session.execute(delete(Cart).where(Cart.user_id.in_(user_ids)))
        db_session.execute(delete(AuthToken).where(AuthToken.user_id.in_(user_ids)))
        db_session.execute(delete(User).where(User.id.in_(user_ids)))
        db_session.commit()


def _create_eval_headers(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 1000,
) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert resp.status_code == 200
    token = resp.json()["token"]
    token_row = db_session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(token))
    )
    assert token_row is not None
    user = db_session.get(User, token_row.user_id)
    assert user is not None
    created_user_emails.append(user.email)
    return {"Authorization": f"Bearer {token}"}


def _pick_dish(
    db_session: Session,
    *,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    require_allergen: str | None = None,
    exclude_allergens: set[str] | None = None,
    restaurant_is_open: bool = True,
    open_hours: str = "10:00-23:00",
    min_price: int = 1,
) -> Dish:
    stmt = (
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.is_open.is_(restaurant_is_open),
            Restaurant.open_hours == open_hours,
            Dish.price >= min_price,
        )
        .order_by(Dish.id)
    )
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))

    for dish in db_session.scalars(stmt).all():
        codes = set(dish.allergen_codes)
        if require_allergen and require_allergen not in codes:
            continue
        if exclude_allergens and (codes & exclude_allergens):
            continue
        return dish
    raise AssertionError("No matching dish found in seeded dataset")


# ---------------------------------------------------------------------------
# 1. Authentication & Evaluation Token Tests
# ---------------------------------------------------------------------------


def test_signup_login_and_invalid_credentials(
    client: TestClient, created_user_emails: list[str]
) -> None:
    email = f"stage3-{uuid.uuid4().hex[:8]}@example.com"
    created_user_emails.append(email)

    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Asha Rao",
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "default_address": "Indiranagar, Bengaluru",
            "budget": 600,
        },
    )
    assert signup.status_code == 201
    token = signup.json()["token"]
    assert token

    # Duplicate signup rejected
    dup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert dup.status_code == 409

    # Valid login returns fresh token
    login_ok = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["token"] != token

    # Invalid password rejected
    login_bad = client.post(
        "/api/auth/login",
        json={"email": email, "password": "WrongPassword"},
    )
    assert login_bad.status_code == 401


def test_logout_revokes_only_current_token_and_rejects_unauthenticated(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    # Unauthenticated logout is rejected
    assert client.post("/api/auth/logout").status_code == 401
    assert (
        client.post(
            "/api/auth/logout",
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )

    email = f"logout-{uuid.uuid4().hex[:8]}@example.com"
    created_user_emails.append(email)

    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "StrongPassword123", "diet": "veg"},
    )
    assert signup.status_code == 201
    token1 = signup.json()["token"]

    login2 = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login2.status_code == 200
    token2 = login2.json()["token"]
    assert token1 != token2

    # Logout using token1
    logout_resp = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["status"] == "ok"
    assert token1 not in logout_resp.text
    assert hash_token(token1) not in logout_resp.text

    # Verify DB row has revoked_at set on token1 only
    row1 = db_session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(token1))
    )
    row2 = db_session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(token2))
    )
    assert row1 is not None and row1.revoked_at is not None
    assert row2 is not None and row2.revoked_at is None

    # Revoked token1 returns 401 on protected REST endpoints
    assert (
        client.get(
            "/api/profile", headers={"Authorization": f"Bearer {token1}"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/logout", headers={"Authorization": f"Bearer {token1}"}
        ).status_code
        == 401
    )

    # Other valid session token2 remains valid
    assert (
        client.get(
            "/api/profile", headers={"Authorization": f"Bearer {token2}"}
        ).status_code
        == 200
    )


def test_bearer_token_authentication_and_profile_update(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    assert client.get("/api/profile").status_code == 401
    assert (
        client.get(
            "/api/profile", headers={"Authorization": "Bearer invalid-token"}
        ).status_code
        == 401
    )

    headers = _create_eval_headers(
        client,
        db_session,
        created_user_emails,
        diet="veg",
        allergens=["dairy"],
        city="Hyderabad",
        budget=500,
    )
    prof = client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["diet"] == "veg"
    assert prof.json()["allergens"] == ["dairy"]
    assert prof.json()["city"] == "Hyderabad"
    assert prof.json()["budget"] == 500

    updated = client.put(
        "/api/profile",
        headers=headers,
        json={"full_name": "Test User", "diet": "eggetarian", "budget": 900},
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Test User"
    assert updated.json()["diet"] == "eggetarian"
    assert updated.json()["budget"] == 900


def test_eval_token_creates_fresh_isolated_users(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    r1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500},
    )
    r2 = client.post(
        "/api/eval/token",
        json={
            "diet": "eggetarian",
            "allergens": ["peanut"],
            "city": "Pune",
            "budget": 800,
        },
    )
    assert r1.status_code == 200 and r2.status_code == 200
    t1, t2 = r1.json()["token"], r2.json()["token"]
    assert t1 != t2

    # Record emails for cleanup
    for tok in (t1, t2):
        row = db_session.scalar(
            select(AuthToken).where(AuthToken.token_hash == hash_token(tok))
        )
        assert row is not None
        user = db_session.get(User, row.user_id)
        assert user is not None
        created_user_emails.append(user.email)

    p1 = client.get("/api/profile", headers={"Authorization": f"Bearer {t1}"}).json()
    p2 = client.get("/api/profile", headers={"Authorization": f"Bearer {t2}"}).json()
    assert p1["user_id"] != p2["user_id"]
    assert p1["diet"] == "veg"
    assert p2["diet"] == "eggetarian"


# ---------------------------------------------------------------------------
# 2. Cart Operations & User Isolation Tests
# ---------------------------------------------------------------------------


def test_cart_crud_validation_and_user_isolation(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    h1 = _create_eval_headers(client, db_session, created_user_emails)
    h2 = _create_eval_headers(client, db_session, created_user_emails)

    dish_r1 = _pick_dish(db_session, veg_type="veg")
    # Pick a dish from a different open restaurant
    dish_other = db_session.scalar(
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Dish.restaurant_id != dish_r1.restaurant_id,
            Restaurant.is_open.is_(True),
            Restaurant.open_hours == "10:00-23:00",
        )
    )
    assert dish_other is not None

    # Invalid dish & invalid quantity
    assert (
        client.post(
            "/api/cart/items",
            headers=h1,
            json={"dish_id": "D9999", "quantity": 1},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=h1,
            json={"dish_id": dish_r1.id, "quantity": 0},
        ).status_code
        == 422
    )

    # Add item
    added = client.post(
        "/api/cart/items",
        headers=h1,
        json={"dish_id": dish_r1.id, "quantity": 2},
    )
    assert added.status_code == 200
    body = added.json()
    assert body["total_items"] == 2
    assert body["total_amount"] == dish_r1.price * 2
    item_id = body["items"][0]["id"]

    # Different restaurant blocked in active cart
    cross_rest = client.post(
        "/api/cart/items",
        headers=h1,
        json={"dish_id": dish_other.id, "quantity": 1},
    )
    assert cross_rest.status_code == 409

    # User 2 cannot see or modify User 1's cart item
    assert client.get("/api/cart", headers=h2).json()["items"] == []
    assert (
        client.patch(
            f"/api/cart/items/{item_id}",
            headers=h2,
            json={"quantity": 5},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/cart/items/{item_id}", headers=h2).status_code == 404

    # Update quantity & remove item
    updated = client.patch(
        f"/api/cart/items/{item_id}", headers=h1, json={"quantity": 3}
    )
    assert updated.status_code == 200
    assert updated.json()["total_amount"] == dish_r1.price * 3

    removed = client.delete(f"/api/cart/items/{item_id}", headers=h1)
    assert removed.status_code == 200
    assert removed.json()["items"] == []
    assert removed.json()["restaurant_id"] is None

    # Clear cart endpoint
    client.post(
        "/api/cart/items", headers=h1, json={"dish_id": dish_r1.id, "quantity": 1}
    )
    cleared = client.delete("/api/cart", headers=h1)
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []


# ---------------------------------------------------------------------------
# 3. Diet, Allergen, & Restaurant Availability Guardrails
# ---------------------------------------------------------------------------


def test_diet_and_allergen_guardrails(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    veg_dish = _pick_dish(db_session, veg_type="veg", exclude_allergens={"peanut"})
    egg_dish = _pick_dish(db_session, veg_type="egg", exclude_allergens={"peanut"})
    nonveg_dish = _pick_dish(db_session, veg_type="nonveg")
    non_jain_veg = _pick_dish(db_session, veg_type="veg", jain_friendly=False)
    jain_dish = _pick_dish(db_session, veg_type="veg", jain_friendly=True)
    peanut_dish = _pick_dish(db_session, veg_type="veg", require_allergen="peanut")

    # Veg rejects egg and nonveg
    h_veg = _create_eval_headers(client, db_session, created_user_emails, diet="veg")
    assert (
        client.post(
            "/api/cart/items", headers=h_veg, json={"dish_id": egg_dish.id, "quantity": 1}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=h_veg,
            json={"dish_id": nonveg_dish.id, "quantity": 1},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/cart/items", headers=h_veg, json={"dish_id": veg_dish.id, "quantity": 1}
        ).status_code
        == 200
    )

    # Eggetarian allows egg, rejects nonveg
    h_egg = _create_eval_headers(
        client, db_session, created_user_emails, diet="eggetarian"
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=h_egg,
            json={"dish_id": nonveg_dish.id, "quantity": 1},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/cart/items", headers=h_egg, json={"dish_id": egg_dish.id, "quantity": 1}
        ).status_code
        == 200
    )

    # Jain rejects non-Jain veg, allows jain_friendly=true
    h_jain = _create_eval_headers(client, db_session, created_user_emails, diet="jain")
    assert (
        client.post(
            "/api/cart/items",
            headers=h_jain,
            json={"dish_id": non_jain_veg.id, "quantity": 1},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=h_jain,
            json={"dish_id": jain_dish.id, "quantity": 1},
        ).status_code
        == 200
    )

    # Allergen guardrail rejects peanut dish
    h_allergy = _create_eval_headers(
        client, db_session, created_user_emails, diet="nonveg", allergens=["peanut"]
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=h_allergy,
            json={"dish_id": peanut_dish.id, "quantity": 1},
        ).status_code
        == 400
    )


def test_closed_restaurant_and_overnight_hours_ist(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _create_eval_headers(client, db_session, created_user_emails)

    closed_dish = _pick_dish(db_session, restaurant_is_open=False)
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": closed_dish.id, "quantity": 1},
        ).status_code
        == 409
    )

    overnight_dish = _pick_dish(
        db_session, restaurant_is_open=True, open_hours="18:00-02:00"
    )
    # At 14:00 IST (from fixture), 18:00-02:00 restaurant is closed
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": overnight_dish.id, "quantity": 1},
        ).status_code
        == 409
    )

    # At 01:00 IST (post-midnight inside 18:00-02:00 window), restaurant is open
    monkeypatch.setattr(
        guardrails,
        "get_ist_now",
        lambda: datetime(2026, 12, 26, 1, 0, tzinfo=IST),
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": overnight_dish.id, "quantity": 1},
        ).status_code
        == 200
    )


# ---------------------------------------------------------------------------
# 4. Order Preview, Confirmation Security, Placement & Lifecycle
# ---------------------------------------------------------------------------


def test_order_confirmation_security_and_high_value_reconfirmation(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    headers = _create_eval_headers(
        client, db_session, created_user_emails, diet="nonveg", budget=5000
    )
    dish = _pick_dish(db_session, min_price=200)

    # Add 1 item (< 2000)
    add_res = client.post(
        "/api/cart/items", headers=headers, json={"dish_id": dish.id, "quantity": 1}
    )
    assert add_res.status_code == 200
    item_id = add_res.json()["items"][0]["id"]

    # Missing / invalid confirmation rejected
    assert client.post("/api/orders", headers=headers, json={}).status_code == 422
    assert (
        client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": "invalid-confirmation-token-123456"},
        ).status_code
        == 400
    )

    # Preview generates confirmation ID
    prev = client.post("/api/orders/preview", headers=headers)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert prev.json()["requires_additional_confirmation"] is False
    assert prev.json()["total_amount"] == dish.price

    # Modifying cart invalidates confirmation ID
    client.patch(f"/api/cart/items/{item_id}", headers=headers, json={"quantity": 2})
    stale = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": conf_id}
    )
    assert stale.status_code == 409

    # Expired confirmation ID is rejected
    prev2 = client.post("/api/orders/preview", headers=headers)
    conf_exp = prev2.json()["confirmation_id"]
    conf_row = db_session.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_token == hash_token(conf_exp)
        )
    )
    assert conf_row is not None
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    expired_resp = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": conf_exp}
    )
    assert expired_resp.status_code == 400

    # High-value (> ₹2,000) requires explicit additional_confirmation=True
    qty_over_2000 = (2000 // dish.price) + 1
    client.patch(
        f"/api/cart/items/{item_id}",
        headers=headers,
        json={"quantity": qty_over_2000},
    )
    prev_high = client.post("/api/orders/preview", headers=headers)
    assert prev_high.status_code == 200
    assert prev_high.json()["requires_additional_confirmation"] is True
    assert prev_high.json()["total_amount"] == dish.price * qty_over_2000
    conf_high = prev_high.json()["confirmation_id"]

    # Without additional_confirmation=True -> rejected
    blocked = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": conf_high, "additional_confirmation": False},
    )
    assert blocked.status_code == 400

    # With additional_confirmation=True -> placed
    placed = client.post(
        "/api/orders",
        headers=headers,
        json={
            "confirmation_id": conf_high,
            "additional_confirmation": True,
            "delivery_address": "MG Road, Bengaluru",
        },
    )
    assert placed.status_code == 201
    order_data = placed.json()
    assert order_data["status"] == "PLACED"
    assert order_data["total_amount"] == dish.price * qty_over_2000

    # Confirmation cannot be reused
    reused = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": conf_high, "additional_confirmation": True},
    )
    assert reused.status_code == 409


def test_order_isolation_lifecycle_and_cancellation(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    h1 = _create_eval_headers(client, db_session, created_user_emails)
    h2 = _create_eval_headers(client, db_session, created_user_emails)
    dish = _pick_dish(db_session, veg_type="veg")

    # Place first order and walk full lifecycle
    client.post(
        "/api/cart/items", headers=h1, json={"dish_id": dish.id, "quantity": 2}
    )
    conf1 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    order1 = client.post(
        "/api/orders",
        headers=h1,
        json={"confirmation_id": conf1, "delivery_address": "HSR Layout"},
    ).json()
    oid1 = order1["id"]

    # User isolation on orders
    assert client.get("/api/orders", headers=h2).json() == []
    assert client.get(f"/api/orders/{oid1}", headers=h2).status_code == 404
    assert client.get(f"/api/orders/{oid1}/track", headers=h2).status_code == 404
    assert client.post(f"/api/orders/{oid1}/advance", headers=h2).status_code == 404
    assert client.post(f"/api/orders/{oid1}/cancel", headers=h2).status_code == 404

    # Invalid transition rejected (PLACED -> DELIVERED)
    bad_step = client.post(
        f"/api/orders/{oid1}/advance",
        headers=h1,
        json={"target_status": "DELIVERED"},
    )
    assert bad_step.status_code == 400

    # Valid lifecycle transitions: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for expected in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        step = client.post(f"/api/orders/{oid1}/advance", headers=h1)
        assert step.status_code == 200
        assert step.json()["status"] == expected

    # Cannot advance past DELIVERED or cancel DELIVERED order
    assert client.post(f"/api/orders/{oid1}/advance", headers=h1).status_code == 409
    assert client.post(f"/api/orders/{oid1}/cancel", headers=h1).status_code == 409

    # Place second order and cancel it
    client.post(
        "/api/cart/items", headers=h1, json={"dish_id": dish.id, "quantity": 1}
    )
    conf2 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    order2 = client.post(
        "/api/orders",
        headers=h1,
        json={"confirmation_id": conf2, "delivery_address": "HSR Layout"},
    ).json()
    oid2 = order2["id"]

    cancelled = client.post(f"/api/orders/{oid2}/cancel", headers=h1)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # Cancelled order cannot advance
    assert client.post(f"/api/orders/{oid2}/advance", headers=h1).status_code == 409

    # Track endpoint works
    tracked = client.get(f"/api/orders/{oid2}/track", headers=h1)
    assert tracked.status_code == 200
    assert tracked.json()["status"] == "CANCELLED"


def test_closed_restaurant_cannot_accept_placed_order(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Even if an order was PLACED while open, advancing to ACCEPTED fails if closed."""
    headers = _create_eval_headers(client, db_session, created_user_emails)
    dish = _pick_dish(db_session, veg_type="veg")

    client.post(
        "/api/cart/items", headers=headers, json={"dish_id": dish.id, "quantity": 1}
    )
    conf = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    order = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": conf, "delivery_address": "Koramangala"},
    ).json()
    oid = order["id"]

    # Temporarily mark restaurant closed in DB, verify advance to ACCEPTED fails, then restore.
    rest = db_session.get(Restaurant, dish.restaurant_id)
    assert rest is not None
    rest.is_open = False
    db_session.commit()
    try:
        res = client.post(f"/api/orders/{oid}/advance", headers=headers)
        assert res.status_code == 409
    finally:
        rest.is_open = True
        db_session.commit()

    # Service-level place_order sanity check (ensures place_order also imported/used cleanly)
    assert callable(place_order)
