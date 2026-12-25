"""Idempotent database seed script for twiggy_genie_v1 JSON files.

Reads ONLY from:
- twiggy_genie_v1/restaurants.json
- twiggy_genie_v1/dishes.json

Never modifies the source dataset files and preserves exact IDs (R001-R120, D0001-D3000).
"""

from __future__ import annotations

import json
import re
from datetime import time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.database import PROJECT_ROOT, get_session_factory, init_db
from backend.models import Allergen, Dish, DishAllergen, Restaurant

DATASET_DIR = PROJECT_ROOT / "twiggy_genie_v1"
RESTAURANTS_FILE = DATASET_DIR / "restaurants.json"
DISHES_FILE = DATASET_DIR / "dishes.json"

OPEN_HOURS_PATTERN = re.compile(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$")


def parse_open_hours(open_hours: str) -> tuple[time, time, bool]:
    """Parse HH:MM-HH:MM into (open_time, close_time, is_overnight)."""
    match = OPEN_HOURS_PATTERN.match(open_hours.strip())
    if not match:
        raise ValueError(f"Invalid open_hours format: {open_hours!r}")
    start_h, start_m, end_h, end_m = (int(part) for part in match.groups())
    open_time = time(hour=start_h, minute=start_m)
    close_time = time(hour=end_h, minute=end_m)
    is_overnight = close_time < open_time
    return open_time, close_time, is_overnight


def _allergen_label(code: str) -> str:
    """Convert snake_case allergen code to a human-readable label."""
    return code.replace("_", " ").title()


def seed_database(session: Session) -> dict[str, int]:
    """Seed restaurants, allergens, dishes, and dish_allergens idempotently.

    Returns counts of records loaded from JSON.
    """
    with RESTAURANTS_FILE.open("r", encoding="utf-8") as f:
        restaurants_data = json.load(f)

    with DISHES_FILE.open("r", encoding="utf-8") as f:
        dishes_data = json.load(f)

    # 1. Upsert restaurants (preserve exact IDs and verbatim description text).
    existing_restaurants = {
        row.id: row for row in session.scalars(select(Restaurant)).all()
    }
    for item in restaurants_data:
        open_time, close_time, is_overnight = parse_open_hours(item["open_hours"])
        payload = {
            "name": item["name"],
            "city": item["city"],
            "cuisine": item["cuisine"],
            "description": item["description"],  # Untrusted data; store verbatim.
            "lat": float(item["lat"]),
            "lng": float(item["lng"]),
            "rating": Decimal(str(item["rating"])),
            "open_hours": item["open_hours"],
            "open_time": open_time,
            "close_time": close_time,
            "is_overnight": is_overnight,
            "is_open": bool(item["is_open"]),
            "price_band": int(item["price_band"]),
        }
        restaurant = existing_restaurants.get(item["id"])
        if restaurant is None:
            session.add(Restaurant(id=item["id"], **payload))
        else:
            for field, value in payload.items():
                setattr(restaurant, field, value)

    session.flush()

    # 2. Upsert allergens reference table.
    all_allergen_codes = sorted(
        {code for dish in dishes_data for code in dish.get("allergens", [])}
    )
    existing_allergens = {
        row.code: row for row in session.scalars(select(Allergen)).all()
    }
    for code in all_allergen_codes:
        label = _allergen_label(code)
        allergen = existing_allergens.get(code)
        if allergen is None:
            session.add(Allergen(code=code, label=label))
        else:
            allergen.label = label

    session.flush()

    # 3. Upsert dishes (preserve exact IDs; duplicate names per restaurant allowed).
    existing_dishes = {row.id: row for row in session.scalars(select(Dish)).all()}
    desired_allergen_links: set[tuple[str, str]] = set()

    for item in dishes_data:
        payload = {
            "restaurant_id": item["restaurant_id"],
            "name": item["name"],
            "veg_type": item["veg_type"],
            "jain_friendly": bool(item["jain_friendly"]),
            "spice_level": int(item["spice_level"]),
            "price": int(item["price"]),
            "prep_minutes": int(item["prep_minutes"]),
            "rating": Decimal(str(item["rating"])),
        }
        dish = existing_dishes.get(item["id"])
        if dish is None:
            session.add(Dish(id=item["id"], **payload))
        else:
            for field, value in payload.items():
                setattr(dish, field, value)

        for code in set(item.get("allergens", [])):
            desired_allergen_links.add((item["id"], code))

    session.flush()

    # 4. Sync dish_allergens join rows idempotently.
    existing_links = {
        (row.dish_id, row.allergen_code)
        for row in session.scalars(select(DishAllergen)).all()
    }

    links_to_add = desired_allergen_links - existing_links
    links_to_remove = existing_links - desired_allergen_links

    if links_to_remove:
        for dish_id, allergen_code in links_to_remove:
            session.execute(
                delete(DishAllergen).where(
                    DishAllergen.dish_id == dish_id,
                    DishAllergen.allergen_code == allergen_code,
                )
            )

    if links_to_add:
        session.add_all(
            [
                DishAllergen(dish_id=dish_id, allergen_code=allergen_code)
                for dish_id, allergen_code in sorted(links_to_add)
            ]
        )

    session.commit()

    return {
        "restaurants": len(restaurants_data),
        "allergens": len(all_allergen_codes),
        "dishes": len(dishes_data),
        "dish_allergens": len(desired_allergen_links),
    }


def main() -> None:
    """Create tables if needed and run the idempotent seed."""
    init_db()
    session_factory = get_session_factory()
    with session_factory() as session:
        counts = seed_database(session)
    print(
        "Seed completed successfully: "
        f"{counts['restaurants']} restaurants, "
        f"{counts['dishes']} dishes, "
        f"{counts['allergens']} allergens, "
        f"{counts['dish_allergens']} dish-allergen links."
    )


if __name__ == "__main__":
    main()
