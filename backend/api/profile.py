"""Authenticated user profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import User, UserProfile
from backend.schemas import UserProfileResponse, UserProfileUpdateRequest

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _to_profile_response(user: User, profile: UserProfile) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        diet=profile.diet,  # type: ignore[arg-type]
        allergens=list(profile.allergens or []),
        city=profile.city,
        default_address=profile.default_address,
        address_lat=profile.address_lat,
        address_lng=profile.address_lng,
        budget=profile.budget,
    )


@router.get("", response_model=UserProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    profile = current_user.profile
    if profile is None:
        profile = UserProfile(user_id=current_user.id, diet="nonveg", allergens=[])
        db.add(profile)
        db.commit()
        db.refresh(profile)

    return _to_profile_response(current_user, profile)


@router.put("", response_model=UserProfileResponse)
def update_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Update the authenticated user's profile and dietary preferences."""
    user = db.get(User, current_user.id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    profile = user.profile
    if profile is None:
        profile = UserProfile(user_id=user.id, diet="nonveg", allergens=[])
        db.add(profile)
        db.flush()

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        profile.allergens = payload.allergens
    if payload.city is not None:
        profile.city = payload.city
    if payload.default_address is not None:
        profile.default_address = payload.default_address
    if payload.address_lat is not None:
        profile.address_lat = payload.address_lat
    if payload.address_lng is not None:
        profile.address_lng = payload.address_lng
    if payload.budget is not None:
        profile.budget = payload.budget

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return _to_profile_response(user, profile)
