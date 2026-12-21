from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Response
from fastapi.responses import JSONResponse
from app.observability.service import TraceStore
from sqlalchemy.exc import IntegrityError, OperationalError, TimeoutError
from sqlalchemy.orm import Session

from .extraction import Extractor
from .schemas import (
    Authorise, Code, ConfirmProposals, ConfirmationResult, ContextFact, ContextView, CorrectionRequest, DetailProposalRequest, EditorField,
    DetailConfirmationRequest, ExtractionRequest, ExtractionResponse, Identifier, ProposalView,
)
from .service import (
    MemoryError, confirm, confirm_detail, correct, current_context, history, owner, pending, reject,
    stage_detail_confirmation, withdraw,
)
from .taxonomy import applicable_fields

RouteId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def scoped(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except MemoryError as error:
        raise HTTPException(error.status, error.code) from None
    except IntegrityError:
        raise HTTPException(409, "conflicting_context_write") from None
    except (OperationalError, TimeoutError):
        raise HTTPException(503, "memory_unavailable") from None


def memory_router(
    get_session: Callable[[], Iterator[Session]], extractor: Extractor, traces: TraceStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/demo/companies/{company_id}/memory", tags=["demo business memory"])

    @router.get("")
    def current(
        company_id: RouteId, statement_id: Identifier | None = None,
        fields: Annotated[list[Code] | None, Query(max_length=24)] = None,
        session: Session = Depends(get_session),
    ) -> ContextView:
        return scoped(current_context, session, company_id, statement_id, set(fields) if fields is not None else None)

    @router.get("/fields")
    def fields(company_id: RouteId, session: Session = Depends(get_session)) -> dict[str, EditorField]:
        company = scoped(owner, session, company_id)
        return {key: EditorField(kind=rule.kind, choices=rule.choices, unit=rule.unit, maximum=rule.maximum)
                for key, rule in applicable_fields(company.sic_code).items()}

    @router.get("/history")
    def get_history(company_id: RouteId, field: Code | None = None, session: Session = Depends(get_session)) -> list[ContextFact]:
        return scoped(history, session, company_id, field)

    @router.post("/proposals/extract", responses={503: {"model": ExtractionResponse}})
    async def extract(company_id: RouteId, request: ExtractionRequest, response: Response,
                      tasks: BackgroundTasks) -> ExtractionResponse:
        started = datetime.now(UTC)
        begin = monotonic()
        try:
            result, trace = await extractor.run(company_id, request)
        except MemoryError as error:
            if traces:
                traces.enqueue_memory(tasks, started=started, kind="memory_extraction", company_id=company_id,
                                      statement_id=request.statement_id, status="failed", failure=error.status,
                                      duration_ms=round((monotonic() - begin) * 1000))
            return JSONResponse({"detail": error.code}, status_code=error.status)
        if traces:
            traces.enqueue_memory(tasks, started=started, kind="memory_extraction", company_id=company_id,
                                  statement_id=request.statement_id, status=result.status, items=len(result.proposals), trace=trace)
        if result.status == "unavailable":
            response.status_code = 503
        return result

    @router.get("/proposals")
    def get_pending(company_id: RouteId, session: Session = Depends(get_session)) -> list[ProposalView]:
        return scoped(pending, session, company_id)

    def mutation(tasks, kind, company_id, success, operation, session, *args):
        started = datetime.now(UTC)
        begin = monotonic()
        try:
            result = scoped(operation, session, company_id, *args)
        except HTTPException as error:
            if traces:
                traces.enqueue_memory(tasks, started=started, kind=kind, company_id=company_id, status="failed",
                                      failure=error.status_code, duration_ms=round((monotonic() - begin) * 1000))
            return JSONResponse({"detail": error.detail}, status_code=error.status_code)
        if traces:
            items = len(result) if isinstance(result, list) else 1
            outcome = "replayed" if isinstance(result, list) and all(item.replayed for item in result) else success
            statement_id = result.statement_id if isinstance(result, ProposalView) else (
                args[-1].statement_id if isinstance(args[-1], DetailConfirmationRequest) else None
            )
            traces.enqueue_memory(tasks, started=started, kind=kind, company_id=company_id, statement_id=statement_id,
                                  status=outcome, items=items, proposal_ids=tuple(item.proposal_id for item in result) if isinstance(result, list) else (),
                                  duration_ms=round((monotonic() - begin) * 1000))
        return result

    @router.post("/proposals/confirm")
    def apply_proposals(company_id: RouteId, request: ConfirmProposals, tasks: BackgroundTasks,
                        session: Session = Depends(get_session)) -> list[ConfirmationResult]:
        return mutation(tasks, "memory_confirm", company_id, "confirmed", confirm, session, request)

    @router.post("/proposals/{proposal_id}/reject")
    def reject_proposal(company_id: RouteId, proposal_id: RouteId, tasks: BackgroundTasks,
                        session: Session = Depends(get_session)) -> ProposalView:
        return mutation(tasks, "memory_reject", company_id, "rejected", reject, session, proposal_id)

    @router.post("/facts/{context_id}/confirmation-proposal")
    def propose_confirmation(company_id: RouteId, context_id: RouteId, request: DetailProposalRequest,
                             session: Session = Depends(get_session)) -> ProposalView:
        return scoped(stage_detail_confirmation, session, company_id, request.statement_id, context_id)

    @router.post("/facts/{context_id}/correct")
    def correct_fact(company_id: RouteId, context_id: RouteId, request: CorrectionRequest, tasks: BackgroundTasks,
                     session: Session = Depends(get_session)) -> ContextFact:
        return mutation(tasks, "memory_correct", company_id, "corrected", correct, session, context_id, request)

    @router.post("/facts/{context_id}/confirm")
    def confirm_fact(company_id: RouteId, context_id: RouteId, request: DetailConfirmationRequest, tasks: BackgroundTasks,
                     session: Session = Depends(get_session)) -> ContextFact:
        return mutation(tasks, "memory_confirm", company_id, "confirmed", confirm_detail, session, context_id, request)

    @router.post("/facts/{context_id}/withdraw")
    def withdraw_fact(company_id: RouteId, context_id: RouteId, request: Authorise, tasks: BackgroundTasks,
                      session: Session = Depends(get_session)) -> ContextFact:
        return mutation(tasks, "memory_withdraw", company_id, "withdrawn", withdraw, session, context_id)

    return router
