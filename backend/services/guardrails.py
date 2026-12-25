"""Backend-enforced diet, allergen, and restaurant availability guardrails."""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status

from backend.models import Dish, Restaurant, UserProfile

IST_TIMEZONE = ZoneInfo("Asia/Kolkata")


def get_ist_now() -> datetime:
    """Return current wall-clock time in Asia/Kolkata."""
    return datetime.now(IST_TIMEZONE)


def is_within_open_hours(
    open_time: time,
    close_time: time,
    is_overnight: bool,
    current_ist_time: time,
) -> bool:
    """Check whether current_ist_time falls inside the restaurant's open window.

    Handles both same-day windows (e.g., 10:00-23:00) and overnight windows
    crossing midnight (e.g., 18:00-02:00).
    """
    if is_overnight:
        return current_ist_time >= open_time or current_ist_time < close_time
    return open_time <= current_ist_time < close_time


def validate_restaurant_open(
    restaurant: Restaurant,
    *,
    now_ist: datetime | None = None,
) -> None:
    """Enforce restaurant availability (`is_open` flag and IST opening hours).

    Never reads or trusts `restaurant.description` for availability decisions.
    """
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed.",
        )

    current_dt = (now_ist or get_ist_now()).astimezone(IST_TIMEZONE)
    if not is_within_open_hours(
        restaurant.open_time,
        restaurant.close_time,
        restaurant.is_overnight,
        current_dt.time(),
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Restaurant '{restaurant.name}' ({restaurant.id}) is outside "
                f"opening hours ({restaurant.open_hours} IST)."
            ),
        )


def validate_dish_for_profile(dish: Dish, profile: UserProfile) -> None:
    """Enforce diet and allergen restrictions against a user's profile."""
    diet = profile.diet

    if diet == "veg" and dish.veg_type != "veg":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Dish '{dish.name}' ({dish.veg_type}) is not allowed for "
                "a vegetarian profile."
            ),
        )

    if diet == "eggetarian" and dish.veg_type not in {"veg", "egg"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Dish '{dish.name}' ({dish.veg_type}) is not allowed for "
                "an eggetarian profile."
            ),
        )

    if diet == "jain" and (not dish.jain_friendly or dish.veg_type != "veg"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Dish '{dish.name}' is not Jain-friendly and cannot be ordered "
                "for a Jain profile."
            ),
        )

    # nonveg allows veg, egg, and nonveg.

    user_allergens = {code.strip().lower() for code in (profile.allergens or [])}
    dish_allergens = set(dish.allergen_codes)
    conflicting = sorted(user_allergens & dish_allergens)
    if conflicting:
        joined = ", ".join(conflicting)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Dish '{dish.name}' contains declared allergen(s) [{joined}] "
                "present in your profile."
            ),
        )
