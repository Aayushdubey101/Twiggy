"""Evaluation token contract endpoint (POST /api/eval/token)."""

from fastapi import APIRouter, status

from twiggy.dependencies import DbSessionDep
from twiggy.modules.evaluation.token_service import EvalTokenService
from twiggy.schemas.evaluation import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
async def create_eval_token(
    payload: EvalTokenRequest,
    session: DbSessionDep,
) -> EvalTokenResponse:
    """Create an isolated evaluation user and return a valid Bearer token."""
    return await EvalTokenService(session).issue_eval_token(payload)
