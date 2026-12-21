from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from .service import DemoCompany, DemoProfile, get_demo_profile, list_demo_companies

RouteId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def demo_router(get_session: Callable[[], Iterator[Session]]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/demo/companies", tags=["demo company data"])

    @router.get("")
    def companies(session: Session = Depends(get_session)) -> list[DemoCompany]:
        try:
            return list_demo_companies(session)
        except (OperationalError, TimeoutError):
            raise HTTPException(503, "Database temporarily unavailable") from None

    @router.get("/{company_id}/statements/{statement_id}/profile")
    def profile(
        company_id: RouteId, statement_id: RouteId, session: Session = Depends(get_session),
    ) -> DemoProfile:
        try:
            result = get_demo_profile(session, company_id, statement_id)
        except (OperationalError, TimeoutError):
            raise HTTPException(503, "Database temporarily unavailable") from None
        if result is None:
            raise HTTPException(404, "Demo company or statement not found")
        return result

    return router
