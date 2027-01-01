from fastapi import APIRouter, Depends

from ..auth import current_user

health_router = APIRouter()
router = APIRouter()


@health_router.get("/health")
def health():
    # This liveness check only confirms the application can respond.
    return {"status": "ok"}


@router.get("/me")
def me(user=Depends(current_user)):
    # Show callers which user, firm and role their key selects before they upload data.
    return user
