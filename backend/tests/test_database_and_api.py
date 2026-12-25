"""Stage 2 verification tests for Supabase PostgreSQL seeding and API endpoints."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.database import check_db_connection
from backend.models import Allergen, Dish, DishAllergen, Restaurant
from backend.seed import seed_database

DATASET_DIR = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"


def _load_json(filename: str) -> list[dict]:
    with (DATASET_DIR / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


def test_database_connectivity(ensure_db_configured: None) -> None:
    """Database executes SELECT 1 successfully."""
    assert check_db_connection() is True


def test_restaurant_count_and_ids_preserved(db_session: Session) -> None:
    """Exactly 120 restaurants are seeded with original IDs R001-R120."""
    restaurants_json = _load_json("restaurants.json")
    expected_ids = {item["id"] for item in restaurants_json}

    rows = db_session.scalars(select(Restaurant)).all()
    actual_ids = {row.id for row in rows}

    assert len(rows) == 120
    assert actual_ids == expected_ids


def test_dish_count_and_ids_preserved(db_session: Session) -> None:
    """Exactly 3,000 dishes are seeded with original IDs D0001-D3000."""
    dishes_json = _load_json("dishes.json")
    expected_ids = {item["id"] for item in dishes_json}

    rows = db_session.scalars(select(Dish)).all()
    actual_ids = {row.id for row in rows}

    assert len(rows) == 3000
    assert actual_ids == expected_ids


def test_every_restaurant_has_25_dishes(db_session: Session) -> None:
    """Every single restaurant has exactly 25 associated dishes."""
    counts = db_session.execute(
        select(Dish.restaurant_id, func.count(Dish.id)).group_by(Dish.restaurant_id)
    ).all()

    assert len(counts) == 120
    assert all(count == 25 for _, count in counts)


def test_duplicate_dish_names_allowed(db_session: Session) -> None:
    """Duplicate (restaurant_id, dish name) rows exist without constraint violations."""
    duplicate_groups = db_session.execute(
        select(Dish.restaurant_id, Dish.name, func.count(Dish.id))
        .group_by(Dish.restaurant_id, Dish.name)
        .having(func.count(Dish.id) > 1)
    ).all()

    assert len(duplicate_groups) > 0
    # Verify exact duplicate dish names under R001 (e.g., Rava Upma: D0003 & D0004).
    r001_rava = db_session.scalars(
        select(Dish)
        .where(Dish.restaurant_id == "R001", Dish.name == "Rava Upma")
        .order_by(Dish.id)
    ).all()
    assert [dish.id for dish in r001_rava] == ["D0003", "D0004"]


def test_allergen_relationships_match_source(db_session: Session) -> None:
    """Allergen lookup and dish_allergens junction rows match dishes.json exactly."""
    dishes_json = _load_json("dishes.json")
    expected_allergen_codes = sorted(
        {code for dish in dishes_json for code in dish["allergens"]}
    )
    expected_map = {
        dish["id"]: sorted(set(dish["allergens"])) for dish in dishes_json
    }

    db_allergens = sorted(db_session.scalars(select(Allergen.code)).all())
    assert db_allergens == expected_allergen_codes

    db_dishes = db_session.scalars(
        select(Dish).options(selectinload(Dish.allergen_links))
    ).all()
    assert len(db_dishes) == 3000

    for dish in db_dishes:
        assert dish.allergen_codes == expected_map[dish.id]

    total_links = db_session.scalar(select(func.count()).select_from(DishAllergen))
    expected_links = sum(len(codes) for codes in expected_map.values())
    assert total_links == expected_links


def test_closed_restaurants_and_overnight_hours(db_session: Session) -> None:
    """Verify the 9 closed restaurants, 12 overnight restaurants, spice 0, and raw descriptions."""
    restaurants_json = _load_json("restaurants.json")
    expected_closed = {
        item["id"] for item in restaurants_json if item["is_open"] is False
    }
    expected_descriptions = {
        item["id"]: item["description"] for item in restaurants_json
    }

    closed_ids = set(
        db_session.scalars(
            select(Restaurant.id).where(Restaurant.is_open.is_(False))
        ).all()
    )
    assert len(closed_ids) == 9
    assert closed_ids == expected_closed

    overnight_ids = db_session.scalars(
        select(Restaurant.id).where(Restaurant.is_overnight.is_(True))
    ).all()
    assert len(overnight_ids) == 12

    spice_zero_count = db_session.scalar(
        select(func.count(Dish.id)).where(Dish.spice_level == 0)
    )
    assert spice_zero_count == 430

    # Ensure untrusted descriptions (including prompt-injection payloads) are preserved verbatim.
    for row in db_session.scalars(select(Restaurant)).all():
        assert row.description == expected_descriptions[row.id]


def test_seed_is_idempotent(db_session: Session) -> None:
    """Re-running seed_database keeps row counts unchanged with zero duplicates."""
    seed_database(db_session)

    assert db_session.scalar(select(func.count(Restaurant.id))) == 120
    assert db_session.scalar(select(func.count(Dish.id))) == 3000


def test_api_health_endpoint(client: TestClient) -> None:
    """GET /health reports healthy app and connected database."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_api_list_restaurants(client: TestClient) -> None:
    """GET /api/restaurants returns all 120 restaurants and supports filtering."""
    response = client.get("/api/restaurants")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 120
    assert data[0]["id"] == "R001"

    closed_response = client.get("/api/restaurants", params={"is_open": "false"})
    assert closed_response.status_code == 200
    assert len(closed_response.json()) == 9


def test_api_restaurant_menu(client: TestClient) -> None:
    """GET /api/restaurants/R001/menu returns restaurant info and 25 dishes."""
    response = client.get("/api/restaurants/R001/menu")
    assert response.status_code == 200
    payload = response.json()
    assert payload["restaurant"]["id"] == "R001"
    assert len(payload["dishes"]) == 25
    assert payload["dishes"][0]["id"] == "D0001"

    missing = client.get("/api/restaurants/R999/menu")
    assert missing.status_code == 404
