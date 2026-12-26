"""Stage 4 end-to-end MCP protocol tests using the official MCP Streamable HTTP client."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import hash_token
from backend.main import create_app
from backend.models import AuthToken, Dish, Restaurant, User
from backend.services import guardrails

IST = ZoneInfo("Asia/Kolkata")

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.fixture(autouse=True)
def fixed_daytime_ist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin IST clock to 14:00 IST so 10:00-23:00 restaurants are open deterministically."""
    monkeypatch.setattr(
        guardrails,
        "get_ist_now",
        lambda: datetime(2026, 12, 25, 14, 0, tzinfo=IST),
    )


@pytest.fixture()
def created_user_emails() -> list[str]:
    return []


@pytest.fixture(autouse=True)
def cleanup_test_users(
    db_session: Session, created_user_emails: list[str]
):
    from sqlalchemy import delete
    from backend.models import Cart, Order, OrderConfirmation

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


def _issue_eval_token(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 5000,
) -> str:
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
    row = db_session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(token))
    )
    assert row is not None
    user = db_session.get(User, row.user_id)
    assert user is not None
    created_user_emails.append(user.email)
    return token


@asynccontextmanager
async def _open_mcp_session(token: str) -> AsyncIterator[ClientSession]:
    """Open a real MCP ClientSession over Streamable HTTP against a fresh FastAPI app."""
    test_app = create_app()
    async with test_app.router.lifespan_context(test_app):
        transport = httpx.ASGITransport(app=test_app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:8000",
            headers={"Authorization": f"Bearer {token}"},
        ) as http_client:
            async with streamable_http_client(
                "http://127.0.0.1:8000/mcp",
                http_client=http_client,
            ) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    yield session


def _extract_payload(call_result) -> dict:
    if call_result.structuredContent is not None:
        return call_result.structuredContent
    text = call_result.content[0].text
    return json.loads(text)


def _pick_dish(
    db_session: Session,
    *,
    veg_type: str | None = None,
    require_allergen: str | None = None,
    exclude_allergens: set[str] | None = None,
    restaurant_is_open: bool = True,
    min_price: int = 1,
) -> Dish:
    stmt = (
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.is_open.is_(restaurant_is_open),
            Restaurant.open_hours == "10:00-23:00",
            Dish.price >= min_price,
        )
        .order_by(Dish.id)
    )
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    for dish in db_session.scalars(stmt).all():
        codes = set(dish.allergen_codes)
        if require_allergen and require_allergen not in codes:
            continue
        if exclude_allergens and (codes & exclude_allergens):
            continue
        return dish
    raise AssertionError("No matching dish found")


# ---------------------------------------------------------------------------
# 1. Endpoint Availability & Authentication
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_mcp_rejects_missing_and_invalid_bearer_tokens() -> None:
    """/mcp must reject unauthenticated or invalid-token requests with 401."""
    test_app = create_app()
    async with test_app.router.lifespan_context(test_app):
        transport = httpx.ASGITransport(app=test_app)
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        }
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8000"
        ) as http_client:
            missing_resp = await http_client.post(
                "/mcp", json=init_payload, headers=headers
            )
            assert missing_resp.status_code == 401

            bad_resp = await http_client.post(
                "/mcp",
                json=init_payload,
                headers={**headers, "Authorization": "Bearer invalid-mcp-token"},
            )
            assert bad_resp.status_code == 401


@pytest.mark.anyio
async def test_mcp_rejects_revoked_bearer_token(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Revoked token after POST /api/auth/logout cannot initialize or use /mcp."""
    token = _issue_eval_token(client, db_session, created_user_emails)

    # Confirm token works with real MCP client before logout
    async with _open_mcp_session(token) as session:
        tools_result = await session.list_tools()
        assert len(tools_result.tools) == 8

    # Revoke token via logout endpoint
    logout_resp = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_resp.status_code == 200

    # Confirm /mcp now rejects the revoked token with 401
    test_app = create_app()
    async with test_app.router.lifespan_context(test_app):
        transport = httpx.ASGITransport(app=test_app)
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        }
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8000"
        ) as http_client:
            revoked_resp = await http_client.post(
                "/mcp", json=init_payload, headers=headers
            )
            assert revoked_resp.status_code == 401


@pytest.mark.anyio
async def test_mcp_initialize_and_list_eight_tools(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Real MCP client connects over Streamable HTTP and lists exactly 8 tools."""
    token = _issue_eval_token(client, db_session, created_user_emails)

    async with _open_mcp_session(token) as session:
        tools_result = await session.list_tools()
        names = {tool.name for tool in tools_result.tools}
        assert names == EXPECTED_TOOLS
        assert len(tools_result.tools) == 8

        # Verify typed input schemas are present for each tool
        schemas_by_name = {tool.name: tool.inputSchema for tool in tools_result.tools}
        assert "city" in schemas_by_name["search_restaurants"]["properties"]
        assert "restaurant_id" in schemas_by_name["get_menu"]["properties"]
        assert "dish_id" in schemas_by_name["add_to_cart"]["properties"]
        assert "confirmation_id" in schemas_by_name["place_order"]["properties"]
        assert "order_id" in schemas_by_name["track_order"]["properties"]
        assert "order_id" in schemas_by_name["cancel_order"]["properties"]

        # Input schema validation error (missing required city)
        invalid_call = await session.call_tool("search_restaurants", {})
        assert invalid_call.isError is True


# ---------------------------------------------------------------------------
# 2. Search, Menu, Guardrails & Full Order Lifecycle via MCP Client
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_mcp_search_menu_and_guardrails(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Authenticated search, menu retrieval, and diet/allergen/closed guardrails."""
    token = _issue_eval_token(
        client,
        db_session,
        created_user_emails,
        diet="veg",
        allergens=["peanut"],
        city="Bengaluru",
    )
    nonveg_dish = _pick_dish(db_session, veg_type="nonveg")
    peanut_dish = _pick_dish(db_session, veg_type="veg", require_allergen="peanut")
    closed_dish = _pick_dish(db_session, restaurant_is_open=False)

    async with _open_mcp_session(token) as session:
        search_res = await session.call_tool(
            "search_restaurants",
            {"city": "Bengaluru", "minimum_rating": 3.5},
        )
        assert search_res.isError is False
        search_data = _extract_payload(search_res)
        assert search_data["count"] > 0
        assert all(r["city"] == "Bengaluru" and r["is_open"] for r in search_data["restaurants"])

        menu_res = await session.call_tool("get_menu", {"restaurant_id": "R001"})
        assert menu_res.isError is False
        menu_data = _extract_payload(menu_res)
        assert menu_data["restaurant"]["id"] == "R001"
        assert len(menu_data["dishes"]) == 25
        first_dish = menu_data["dishes"][0]
        for field in (
            "dish_id",
            "name",
            "price",
            "veg_type",
            "jain_friendly",
            "allergens",
            "spice_level",
            "rating",
            "prep_minutes",
        ):
            assert field in first_dish

        # Guardrails: veg rejects nonveg, peanut allergy rejects peanut, closed rejected
        assert (
            await session.call_tool(
                "add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1}
            )
        ).isError is True
        assert (
            await session.call_tool(
                "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1}
            )
        ).isError is True
        assert (
            await session.call_tool(
                "add_to_cart", {"dish_id": closed_dish.id, "quantity": 1}
            )
        ).isError is True


@pytest.mark.anyio
async def test_mcp_cart_preview_place_high_value_track_cancel_and_isolation(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Full MCP order flow, confirmation security, >₹2000 check, and user isolation."""
    token1 = _issue_eval_token(
        client, db_session, created_user_emails, diet="nonveg", budget=5000
    )
    token2 = _issue_eval_token(
        client, db_session, created_user_emails, diet="nonveg", budget=5000
    )
    dish = _pick_dish(db_session, veg_type="veg", min_price=200)

    async with _open_mcp_session(token1) as s1:
        # Add to cart & view cart
        added = await s1.call_tool(
            "add_to_cart", {"dish_id": dish.id, "quantity": 1}
        )
        assert added.isError is False
        cart = _extract_payload(await s1.call_tool("view_cart", {}))
        assert cart["total_items"] == 1
        assert cart["total_amount"] == dish.price

        # Order placement without valid confirmation is rejected
        bad_place = await s1.call_tool(
            "place_order", {"confirmation_id": "invalid-confirmation-token-123456"}
        )
        assert bad_place.isError is True

        # High-value (> ₹2,000) preview + additional confirmation check
        extra_qty = 2000 // dish.price
        await s1.call_tool("add_to_cart", {"dish_id": dish.id, "quantity": extra_qty})

        preview = _extract_payload(await s1.call_tool("preview_order", {}))
        assert preview["requires_additional_confirmation"] is True
        assert preview["total_amount"] == dish.price * (1 + extra_qty)
        conf_id = preview["confirmation_id"]

        # Without additional_confirmation=true -> rejected
        blocked = await s1.call_tool(
            "place_order",
            {"confirmation_id": conf_id, "additional_confirmation": False},
        )
        assert blocked.isError is True

        # With additional_confirmation=true -> succeeds
        placed = await s1.call_tool(
            "place_order",
            {"confirmation_id": conf_id, "additional_confirmation": True},
        )
        assert placed.isError is False
        order_data = _extract_payload(placed)
        order_id = order_data["order_id"]
        assert order_data["status"] == "PLACED"

        # Confirmation cannot be reused
        reused = await s1.call_tool(
            "place_order",
            {"confirmation_id": conf_id, "additional_confirmation": True},
        )
        assert reused.isError is True

        # Track order
        tracked = _extract_payload(
            await s1.call_tool("track_order", {"order_id": order_id})
        )
        assert tracked["status"] == "PLACED"

    # Second authenticated user cannot see User 1's cart or track/cancel User 1's order
    async with _open_mcp_session(token2) as s2:
        cart2 = _extract_payload(await s2.call_tool("view_cart", {}))
        assert cart2["items"] == []
        assert (
            await s2.call_tool("track_order", {"order_id": order_id})
        ).isError is True
        assert (
            await s2.call_tool("cancel_order", {"order_id": order_id})
        ).isError is True

    # User 1 cancels their own order
    async with _open_mcp_session(token1) as s1_again:
        cancelled = _extract_payload(
            await s1_again.call_tool("cancel_order", {"order_id": order_id})
        )
        assert cancelled["status"] == "CANCELLED"
