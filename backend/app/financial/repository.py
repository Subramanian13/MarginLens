from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import BusinessContext, Company, Expense, FinancialStatement


def get_company(session: Session, company_id: str) -> Company | None:
    return session.get(Company, company_id)


def get_statements(
    session: Session, company_id: str, *, period: tuple[date, date] | None = None,
) -> list[FinancialStatement]:
    query = select(FinancialStatement).where(FinancialStatement.company_id == company_id)
    if period is not None:
        query = query.where(
            FinancialStatement.period_start == period[0], FinancialStatement.period_end == period[1]
        )
    return list(session.scalars(query.order_by(FinancialStatement.period_start.desc(), FinancialStatement.period_end.desc())))


def get_expenses(session: Session, statement_id: str) -> list[Expense]:
    query = select(Expense).where(Expense.statement_id == statement_id).order_by(Expense.category_id)
    return list(session.scalars(query))


def get_context(
    session: Session, company_id: str, period_start: date, period_end: date,
) -> list[BusinessContext]:
    if period_end < period_start:
        raise ValueError("period_end precedes period_start")
    query = select(BusinessContext).where(
        BusinessContext.company_id == company_id,
        BusinessContext.state == "active",
        or_(BusinessContext.closed_on.is_(None), BusinessContext.closed_on >= period_start),
        BusinessContext.effective_from <= period_end,
        or_(BusinessContext.effective_until.is_(None), BusinessContext.effective_until >= period_start),
    ).order_by(BusinessContext.context_key, BusinessContext.effective_from.desc(), BusinessContext.context_id)
    return list(session.scalars(query))
