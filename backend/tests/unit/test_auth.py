"""Unit tests for password hashing, JWT tokens, bearer extraction, and eval contract schemas."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from twiggy.api.middleware.authentication import extract_bearer_token
from twiggy.core.enums import DietType
from twiggy.core.exceptions import AuthenticationError
from twiggy.modules.auth.password_service import hash_password, verify_password
from twiggy.modules.auth.token_service import create_access_token, decode_access_token
from twiggy.schemas.evaluation import EvalTokenRequest


def test_password_hashing_round_trip() -> None:
    hashed = hash_password("StrongPass!123")
    assert hashed != "StrongPass!123"
    assert verify_password("StrongPass!123", hashed) is True
    assert verify_password("WrongPass!123", hashed) is False


def test_jwt_create_and_decode_round_trip() -> None:
    user_id = uuid4()
    token = create_access_token(user_id=user_id, is_eval_user=True, expires_minutes=15)
    payload = decode_access_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["is_eval"] is True


def test_jwt_rejects_expired_and_tampered_tokens() -> None:
    expired = create_access_token(user_id=uuid4(), expires_minutes=-5)
    with pytest.raises(AuthenticationError):
        decode_access_token(expired)

    with pytest.raises(AuthenticationError):
        decode_access_token("not.a.valid.jwt")


def test_extract_bearer_token_validation() -> None:
    assert extract_bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"
    with pytest.raises(AuthenticationError):
        extract_bearer_token(None)
    with pytest.raises(AuthenticationError):
        extract_bearer_token("Basic xyz")
    with pytest.raises(AuthenticationError):
        extract_bearer_token("Bearer   ")


def test_eval_token_request_validates_contract() -> None:
    valid = EvalTokenRequest(diet=DietType.VEG, allergens=[], city="Prayagraj", budget=500)
    assert valid.diet == DietType.VEG
    assert valid.budget == 500

    with pytest.raises(ValidationError):
        EvalTokenRequest(diet="keto", allergens=[], city="Prayagraj", budget=500)  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        EvalTokenRequest(diet=DietType.VEG, allergens=[], city="Prayagraj", budget=-10)
