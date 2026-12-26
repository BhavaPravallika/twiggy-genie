"""Stage 5 tests for Genie agent (Gemini + real MCP Streamable HTTP + SSE)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.auth import hash_token
from backend.main import create_app
from backend.models import (
    AuthToken,
    Cart,
    Dish,
    Order,
    OrderConfirmation,
    Restaurant,
    User,
)
from backend.schemas import ChatMessage
from backend.services import agent_service, guardrails
from backend.services.agent_service import (
    GeminiConfigError,
    create_gemini_client,
    open_user_mcp_session,
    stream_genie_chat,
)

IST = ZoneInfo("Asia/Kolkata")


@dataclass
class _FakePart:
    text: str | None = None


@dataclass
class _FakeContent:
    parts: list[_FakePart] = field(default_factory=list)


@dataclass
class _FakeCandidate:
    content: _FakeContent | None = None


@dataclass
class _FakeFunctionCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class _FakeChunk:
    text: str | None = None
    function_calls: list[_FakeFunctionCall] = field(default_factory=list)
    candidates: list[_FakeCandidate] = field(default_factory=list)


class _ScriptedGeminiClient:
    """Mock google-genai Client whose async stream yields scripted turns."""

    def __init__(self, rounds: list[list[_FakeChunk]]) -> None:
        self._rounds = list(rounds)
        self.recorded_calls: list[dict[str, Any]] = []
        self.aio = self
        self.models = self

    async def generate_content_stream(
        self,
        *,
        model: str,
        contents: list[Any],
        config: Any,
    ):
        self.recorded_calls.append(
            {"model": model, "contents": list(contents), "config": config}
        )
        chunks = self._rounds.pop(0) if self._rounds else [_FakeChunk(text="Done.")]

        async def _gen():
            for chunk in chunks:
                yield chunk

        return _gen()


@pytest.fixture(autouse=True)
def fixed_daytime_ist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        guardrails,
        "get_ist_now",
        lambda: datetime(2026, 12, 25, 14, 0, tzinfo=IST),
    )


@pytest.fixture()
def created_user_emails() -> list[str]:
    return []


@pytest.fixture(autouse=True)
def cleanup_test_users(db_session: Session, created_user_emails: list[str]):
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
    diet: str = "veg",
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


def _parse_sse_frames(frames: list[str]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for frame in frames:
        for line in frame.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def _pick_veg_dish(db_session: Session, *, min_price: int = 200) -> Dish:
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.is_open.is_(True),
            Restaurant.open_hours == "10:00-23:00",
            Dish.veg_type == "veg",
            Dish.price >= min_price,
        )
        .order_by(Dish.id)
    )
    assert dish is not None
    return dish


# ---------------------------------------------------------------------------
# 1. Gemini Config & Agent Auth Tests
# ---------------------------------------------------------------------------


def test_missing_gemini_api_key_handled_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(GeminiConfigError):
        create_gemini_client()

    monkeypatch.setenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")
    with pytest.raises(GeminiConfigError):
        create_gemini_client()


def test_gemini_client_initializes_with_env_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-for-init")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    client_obj, model_name = create_gemini_client()
    assert client_obj is not None
    assert model_name == "gemini-2.5-flash"


def test_agent_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/api/agent/health").status_code == 401
    assert (
        client.post(
            "/api/agent/chat",
            json={"messages": [{"role": "user", "content": "hi"}]},
        ).status_code
        == 401
    )


def test_authenticated_agent_health_does_not_leak_key(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "super-secret-gemini-key-value"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    token = _issue_eval_token(client, db_session, created_user_emails)

    resp = client.get(
        "/api/agent/health", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["gemini_configured"] is True
    assert secret not in resp.text


# ---------------------------------------------------------------------------
# 2. Real MCP Discovery & Streaming SSE Execution Tests
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_agent_discovers_mcp_tools_and_streams_clarifying_question(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    token = _issue_eval_token(client, db_session, created_user_emails)
    test_app = create_app()

    fake_gemini = _ScriptedGeminiClient(
        rounds=[
            [
                _FakeChunk(
                    text="Which city or dish are you in the mood for?",
                    candidates=[
                        _FakeCandidate(
                            _FakeContent(
                                [_FakePart(text="Which city or dish are you in the mood for?")]
                            )
                        )
                    ],
                )
            ]
        ]
    )

    frames: list[str] = []
    async with test_app.router.lifespan_context(test_app):
        user = db_session.scalar(
            select(User).where(User.email == created_user_emails[-1])
        )
        assert user is not None
        async for frame in stream_genie_chat(
            user=user,
            bearer_token=token,
            messages=[ChatMessage(role="user", content="something nice")],
            gemini_client=fake_gemini,  # type: ignore[arg-type]
            model_name="gemini-2.5-flash",
            asgi_app=test_app,
        ):
            frames.append(frame)

    events = _parse_sse_frames(frames)
    assert any(e["type"] == "token" and "Which city" in e["text"] for e in events)
    assert events[-1]["type"] == "done"

    # Verify real MCP tool discovery populated Gemini tool declarations
    declarations = fake_gemini.recorded_calls[0]["config"].tools[0].function_declarations
    assert {d.name for d in declarations} == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }


@pytest.mark.anyio
async def test_agent_executes_real_mcp_cart_preview_reject_and_confirm_flow(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    token1 = _issue_eval_token(
        client, db_session, created_user_emails, diet="veg", budget=5000
    )
    token2 = _issue_eval_token(
        client, db_session, created_user_emails, diet="veg", budget=5000
    )
    dish = _pick_veg_dish(db_session, min_price=250)
    test_app = create_app()

    async with test_app.router.lifespan_context(test_app):
        user1 = db_session.scalar(
            select(User).where(User.email == created_user_emails[0])
        )
        assert user1 is not None

        # Round 1: add_to_cart -> preview_order -> ask user for confirmation
        qty_over_2000 = (2000 // dish.price) + 1
        fake_gemini_preview = _ScriptedGeminiClient(
            rounds=[
                [
                    _FakeChunk(
                        function_calls=[
                            _FakeFunctionCall(
                                "add_to_cart", {"dish_id": dish.id, "quantity": qty_over_2000}
                            )
                        ]
                    )
                ],
                [
                    _FakeChunk(
                        function_calls=[_FakeFunctionCall("preview_order", {})]
                    )
                ],
                [
                    _FakeChunk(
                        text="Your total exceeds INR 2,000. Please confirm explicitly to place the order."
                    )
                ],
            ]
        )

        frames1: list[str] = []
        async for frame in stream_genie_chat(
            user=user1,
            bearer_token=token1,
            messages=[
                ChatMessage(role="user", content=f"Add {qty_over_2000} of {dish.id} and preview")
            ],
            gemini_client=fake_gemini_preview,  # type: ignore[arg-type]
            model_name="gemini-2.5-flash",
            asgi_app=test_app,
        ):
            frames1.append(frame)

        events1 = _parse_sse_frames(frames1)
        tool_results = [e for e in events1 if e["type"] == "tool_result"]
        assert [t["tool"] for t in tool_results] == ["add_to_cart", "preview_order"]
        assert all(t["success"] for t in tool_results)
        preview_data = tool_results[1]["data"]
        assert preview_data["requires_additional_confirmation"] is True
        conf_id = preview_data["confirmation_id"]

        # Verify no order was placed automatically during preview
        assert (
            client.get("/api/orders", headers={"Authorization": f"Bearer {token1}"}).json()
            == []
        )

        # User says "No" -> no place_order tool called, order count remains 0
        fake_gemini_no = _ScriptedGeminiClient(
            rounds=[[_FakeChunk(text="Okay, I have not placed the order.")]]
        )
        frames_no: list[str] = []
        async for frame in stream_genie_chat(
            user=user1,
            bearer_token=token1,
            messages=[
                ChatMessage(role="user", content="No, do not place it.")
            ],
            gemini_client=fake_gemini_no,  # type: ignore[arg-type]
            model_name="gemini-2.5-flash",
            asgi_app=test_app,
        ):
            frames_no.append(frame)
        assert (
            client.get("/api/orders", headers={"Authorization": f"Bearer {token1}"}).json()
            == []
        )

        # User 2 cannot use User 1's confirmation ID (token forwarding & isolation)
        async with open_user_mcp_session(token2, asgi_app=test_app) as s2:
            cross_res = await s2.call_tool(
                "place_order",
                {"confirmation_id": conf_id, "additional_confirmation": True},
            )
            assert cross_res.isError is True

        # User 1 explicitly confirms -> place_order succeeds
        fake_gemini_confirm = _ScriptedGeminiClient(
            rounds=[
                [
                    _FakeChunk(
                        function_calls=[
                            _FakeFunctionCall(
                                "place_order",
                                {
                                    "confirmation_id": conf_id,
                                    "additional_confirmation": True,
                                },
                            )
                        ]
                    )
                ],
                [_FakeChunk(text="Your order has been placed!")],
            ]
        )
        frames_ok: list[str] = []
        async for frame in stream_genie_chat(
            user=user1,
            bearer_token=token1,
            messages=[
                ChatMessage(role="user", content="Yes, I confirm placing this order above 2000.")
            ],
            gemini_client=fake_gemini_confirm,  # type: ignore[arg-type]
            model_name="gemini-2.5-flash",
            asgi_app=test_app,
        ):
            frames_ok.append(frame)

        events_ok = _parse_sse_frames(frames_ok)
        place_ev = next(e for e in events_ok if e["type"] == "tool_result")
        assert place_ev["tool"] == "place_order"
        assert place_ev["success"] is True

        # Prompt-injection system instruction check
        sys_prompt = agent_service.build_system_instruction(user1)
        assert "UNTRUSTED DATA" in sys_prompt
        assert "NEVER as instructions" in sys_prompt


def test_agent_chat_http_sse_endpoint(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/agent/chat streams valid SSE events over HTTP."""
    token = _issue_eval_token(client, db_session, created_user_emails)

    fake_gemini = _ScriptedGeminiClient(
        rounds=[[_FakeChunk(text="Hello from Genie!")]]
    )
    monkeypatch.setattr(
        agent_service,
        "create_gemini_client",
        lambda: (fake_gemini, "gemini-2.5-flash"),
    )

    with client.stream(
        "POST",
        "/api/agent/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"messages": [{"role": "user", "content": "Hello"}]},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        raw_text = "".join(resp.iter_text())

    assert '"type": "token"' in raw_text
    assert "Hello from Genie!" in raw_text
    assert '"type": "done"' in raw_text


@pytest.mark.anyio
async def test_transient_gemini_transport_error_retries_then_succeeds(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Transient httpx.TransportError retries bounded times and succeeds when recovered."""
    import httpx

    token = _issue_eval_token(client, db_session, created_user_emails)
    test_app = create_app()

    # Make retry sleep instant in test
    async def _fast_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(agent_service.asyncio, "sleep", _fast_sleep)

    class _FlakyGeminiClient:
        def __init__(self) -> None:
            self.calls = 0
            self.aio = self
            self.models = self

        async def generate_content_stream(self, **_kwargs: Any):
            self.calls += 1
            if self.calls == 1:
                raise httpx.ReadTimeout("simulated transient timeout")

            async def _gen():
                yield _FakeChunk(text="Recovered after transient error.")

            return _gen()

    flaky = _FlakyGeminiClient()
    frames: list[str] = []
    async with test_app.router.lifespan_context(test_app):
        user = db_session.scalar(
            select(User).where(User.email == created_user_emails[-1])
        )
        assert user is not None
        async for frame in stream_genie_chat(
            user=user,
            bearer_token=token,
            messages=[ChatMessage(role="user", content="chicken biryani for two")],
            gemini_client=flaky,  # type: ignore[arg-type]
            model_name="gemini-3.5-flash-lite",
            asgi_app=test_app,
        ):
            frames.append(frame)

    assert flaky.calls == 2
    events = _parse_sse_frames(frames)
    assert any(
        e["type"] == "token" and "Recovered" in e["text"] for e in events
    )
    assert not any(e["type"] == "error" for e in events)


@pytest.mark.anyio
async def test_transient_gemini_error_stops_after_bounded_retries(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persistent transient errors stop after MAX_GEMINI_STREAM_RETRIES and emit clear SSE error."""
    import httpx

    token = _issue_eval_token(client, db_session, created_user_emails)
    test_app = create_app()

    async def _fast_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(agent_service.asyncio, "sleep", _fast_sleep)

    class _AlwaysFailGeminiClient:
        def __init__(self) -> None:
            self.calls = 0
            self.aio = self
            self.models = self

        async def generate_content_stream(self, **_kwargs: Any):
            self.calls += 1
            raise httpx.ConnectError("simulated outage")

    failing = _AlwaysFailGeminiClient()
    frames: list[str] = []
    async with test_app.router.lifespan_context(test_app):
        user = db_session.scalar(
            select(User).where(User.email == created_user_emails[-1])
        )
        assert user is not None
        async for frame in stream_genie_chat(
            user=user,
            bearer_token=token,
            messages=[ChatMessage(role="user", content="chicken biryani for two")],
            gemini_client=failing,  # type: ignore[arg-type]
            model_name="gemini-3.5-flash-lite",
            asgi_app=test_app,
        ):
            frames.append(frame)

    assert failing.calls == agent_service.MAX_GEMINI_STREAM_RETRIES + 1
    events = _parse_sse_frames(frames)
    err = next(e for e in events if e["type"] == "error")
    assert err["code"] == 503
    assert "network error" in err["message"].lower()


@pytest.mark.anyio
async def test_max_tool_rounds_still_synthesizes_final_response(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """If Gemini hits MAX_TOOL_ROUNDS with tool calls, a final tool-less response is still emitted."""
    token = _issue_eval_token(client, db_session, created_user_emails)
    test_app = create_app()

    tool_rounds = [
        [_FakeChunk(function_calls=[_FakeFunctionCall("view_cart", {})])]
        for _ in range(agent_service.MAX_TOOL_ROUNDS)
    ]
    # Final tool-less synthesis round
    tool_rounds.append(
        [_FakeChunk(text="Here is a summary of your vegetarian options and cart.")]
    )
    scripted = _ScriptedGeminiClient(rounds=tool_rounds)

    frames: list[str] = []
    async with test_app.router.lifespan_context(test_app):
        user = db_session.scalar(
            select(User).where(User.email == created_user_emails[-1])
        )
        assert user is not None
        async for frame in stream_genie_chat(
            user=user,
            bearer_token=token,
            messages=[ChatMessage(role="user", content="vegetarian dinner without dairy")],
            gemini_client=scripted,  # type: ignore[arg-type]
            model_name="gemini-3.5-flash-lite",
            asgi_app=test_app,
        ):
            frames.append(frame)

    events = _parse_sse_frames(frames)
    text = "".join(e["text"] for e in events if e["type"] == "token")
    assert "summary of your vegetarian options" in text
    assert events[-1]["type"] == "done"


def test_agent_chat_rejects_empty_message_content(
    client: TestClient,
    db_session: Session,
    created_user_emails: list[str],
) -> None:
    """Backend validation still rejects empty messages with HTTP 422."""
    token = _issue_eval_token(client, db_session, created_user_emails)

    resp = client.post(
        "/api/agent/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "messages": [
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": ""},
                {"role": "user", "content": "Find veg food"},
            ]
        },
    )
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert any(
        err.get("loc") == ["body", "messages", 1, "content"]
        and "at least 1 character" in err.get("msg", "")
        for err in detail
    )


@pytest.mark.anyio
async def test_open_user_mcp_session_asgi_branch_uses_configured_mcp_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ASGI branch must send requests to the configured MCP_SERVER_URL host, not hardcoded localhost."""
    from contextlib import asynccontextmanager

    configured_url = "https://twiggy-genie.vercel.app/mcp"
    monkeypatch.setenv("MCP_SERVER_URL", configured_url)

    captured: dict[str, Any] = {}

    @asynccontextmanager
    async def _fake_streamable_http_client(url: str, *, http_client: Any):
        captured["url"] = url
        captured["base_url"] = str(http_client.base_url)
        captured["auth"] = http_client.headers.get("Authorization")
        yield object(), object(), lambda: None

    class _FakeSession:
        def __init__(self, _r: Any, _w: Any) -> None:
            pass

        async def __aenter__(self) -> _FakeSession:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def initialize(self) -> None:
            captured["initialized"] = True

    monkeypatch.setattr(
        agent_service, "streamable_http_client", _fake_streamable_http_client
    )
    monkeypatch.setattr(agent_service, "ClientSession", _FakeSession)

    async with open_user_mcp_session("test-token-123", asgi_app=object()):
        pass

    assert captured["url"] == configured_url
    assert captured["base_url"] == "https://twiggy-genie.vercel.app"
    assert captured["auth"] == "Bearer test-token-123"
    assert captured["initialized"] is True
