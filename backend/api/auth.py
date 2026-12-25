"""Authentication and evaluation token API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import (
    generate_token,
    hash_password,
    issue_auth_token,
    verify_password,
)
from backend.database import get_db
from backend.models import User, UserProfile
from backend.schemas import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    SignupRequest,
    TokenResponse,
)

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
eval_router = APIRouter(prefix="/api/eval", tags=["eval"])


@auth_router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Register a new user account, create profile, and return a Bearer token."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(
        UserProfile(
            user_id=user.id,
            diet=payload.diet,
            allergens=payload.allergens,
            city=payload.city,
            default_address=payload.default_address,
            address_lat=payload.address_lat,
            address_lng=payload.address_lng,
            budget=payload.budget,
        )
    )

    token = issue_auth_token(db, user, is_eval=False)
    db.commit()

    return TokenResponse(token=token, token_type="bearer", user_id=user.id)


@auth_router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate an existing user and return a fresh Bearer token."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    token = issue_auth_token(db, user, is_eval=False)
    db.commit()

    return TokenResponse(token=token, token_type="bearer", user_id=user.id)


@eval_router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh isolated evaluation user/profile and return a Bearer token."""
    unique_suffix = uuid.uuid4().hex
    eval_user = User(
        email=f"eval-{unique_suffix}@eval.twiggy-genie.local",
        password_hash=hash_password(generate_token()),
        full_name="Evaluation User",
        is_active=True,
    )
    db.add(eval_user)
    db.flush()

    db.add(
        UserProfile(
            user_id=eval_user.id,
            diet=payload.diet,
            allergens=payload.allergens,
            city=payload.city,
            budget=payload.budget,
        )
    )

    token = issue_auth_token(db, eval_user, is_eval=True)
    db.commit()

    return EvalTokenResponse(token=token)
