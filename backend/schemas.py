"""Pydantic v2 request and response schemas for the Twiggy + Genie API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]
OrderStatusType = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]

SUPPORTED_ALLERGENS = frozenset(
    {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
)


def _normalize_allergens(values: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values:
        code = raw.strip().lower()
        if code not in SUPPORTED_ALLERGENS:
            supported = ", ".join(sorted(SUPPORTED_ALLERGENS))
            raise ValueError(
                f"Unsupported allergen '{raw}'. Supported allergens: {supported}."
            )
        if code not in seen:
            seen.add(code)
            normalized.append(code)
    return normalized


class HealthResponse(BaseModel):
    """Response payload for GET /health."""

    status: str
    database: str


class RestaurantResponse(BaseModel):
    """Serialized restaurant record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_overnight: bool
    is_open: bool
    price_band: int


class DishResponse(BaseModel):
    """Serialized dish record returned by the menu endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class RestaurantMenuResponse(BaseModel):
    """Response payload for GET /api/restaurants/{restaurant_id}/menu."""

    restaurant: RestaurantResponse
    dishes: list[DishResponse]


# ---------------------------------------------------------------------------
# Auth & Profile Schemas
# ---------------------------------------------------------------------------


class SignupRequest(BaseModel):
    """User registration request."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str | None = Field(default=None, max_length=100)
    default_address: str | None = None
    address_lat: float | None = Field(default=None, ge=-90, le=90)
    address_lng: float | None = Field(default=None, ge=-180, le=180)
    budget: int | None = Field(default=None, gt=0)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergens(value)


class LoginRequest(BaseModel):
    """User login request."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class TokenResponse(BaseModel):
    """Auth token response."""

    token: str
    token_type: str = "bearer"
    user_id: uuid.UUID


class LogoutResponse(BaseModel):
    """Response payload for POST /api/auth/logout."""

    status: str
    message: str


class EvalTokenRequest(BaseModel):
    """Evaluation harness token request contract."""

    diet: DietType
    allergens: list[str] = Field(default_factory=list)
    city: str | None = Field(default=None, max_length=100)
    budget: int | None = Field(default=None, gt=0)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergens(value)


class EvalTokenResponse(BaseModel):
    """Evaluation token response contract."""

    token: str


class UserProfileResponse(BaseModel):
    """Authenticated user's profile."""

    user_id: uuid.UUID
    email: str
    full_name: str | None
    diet: DietType
    allergens: list[str]
    city: str | None
    default_address: str | None
    address_lat: float | None
    address_lng: float | None
    budget: int | None


class UserProfileUpdateRequest(BaseModel):
    """Partial or full update for the authenticated user's profile."""

    full_name: str | None = Field(default=None, max_length=255)
    diet: DietType | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, max_length=100)
    default_address: str | None = None
    address_lat: float | None = Field(default=None, ge=-90, le=90)
    address_lng: float | None = Field(default=None, ge=-180, le=180)
    budget: int | None = Field(default=None, gt=0)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_allergens(value)


# ---------------------------------------------------------------------------
# Cart Schemas
# ---------------------------------------------------------------------------


class CartItemAddRequest(BaseModel):
    """Request to add a dish to the active cart."""

    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(gt=0, le=100)
    notes: str | None = Field(default=None, max_length=500)


class CartItemUpdateRequest(BaseModel):
    """Request to update a cart item's quantity."""

    quantity: int = Field(gt=0, le=100)


class CartItemResponse(BaseModel):
    """Serialized cart line item."""

    id: uuid.UUID
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    quantity: int
    unit_price: int
    line_total: int
    notes: str | None = None


class CartResponse(BaseModel):
    """Serialized active cart for the authenticated user."""

    cart_id: uuid.UUID
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItemResponse]
    total_items: int
    total_amount: int


# ---------------------------------------------------------------------------
# Order Preview, Placement & Lifecycle Schemas
# ---------------------------------------------------------------------------


class OrderPreviewResponse(BaseModel):
    """Order preview result including single-use confirmation ID."""

    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemResponse]
    total_amount: int
    budget: int | None
    within_budget: bool | None
    requires_additional_confirmation: bool
    message: str


class OrderPlaceRequest(BaseModel):
    """Request to place an order using a valid confirmation ID."""

    confirmation_id: str = Field(min_length=16, max_length=256)
    additional_confirmation: bool = False
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)


class OrderItemResponse(BaseModel):
    """Immutable dish snapshot inside an order."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderResponse(BaseModel):
    """Serialized order record."""

    id: uuid.UUID
    user_id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    status: OrderStatusType
    total_amount: int
    delivery_address: str
    delivery_lat: float | None
    delivery_lng: float | None
    estimated_eta_minutes: int | None
    items: list[OrderItemResponse]
    created_at: datetime
    updated_at: datetime


class OrderTrackResponse(BaseModel):
    """Order tracking summary."""

    order_id: uuid.UUID
    status: OrderStatusType
    estimated_eta_minutes: int | None
    updated_at: datetime


class OrderAdvanceRequest(BaseModel):
    """Controlled order-status simulator step."""

    target_status: OrderStatusType | None = None


# ---------------------------------------------------------------------------
# Genie Agent Chat Schemas
# ---------------------------------------------------------------------------


class ChatMessage(BaseModel):
    """Single conversation turn between user and Genie assistant."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class AgentChatRequest(BaseModel):
    """Chat request payload for POST /api/agent/chat."""

    messages: list[ChatMessage] = Field(min_length=1, max_length=50)


class AgentHealthResponse(BaseModel):
    """Response payload for GET /api/agent/health."""

    status: str
    gemini_configured: bool
    model: str
    mcp_endpoint: str
