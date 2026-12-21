from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.financial.models import Company, Expense, FinancialStatement
from app.financial.demos import REFERENCE_SOURCES, SUPPLEMENTARY_IDS


def get_exact_sic_companies(session: Session, sic_code: str) -> list[Company]:
    query = select(Company).where(
        Company.sic_code == sic_code,
        Company.source.in_(REFERENCE_SOURCES),
        Company.company_id.not_in(SUPPLEMENTARY_IDS),
    )
    return list(session.scalars(query))


def get_period_statements(
    session: Session, company_ids: set[str], customer_statement: FinancialStatement,
) -> list[FinancialStatement]:
    query = select(FinancialStatement).where(
        FinancialStatement.company_id.in_(company_ids),
        FinancialStatement.period_start == customer_statement.period_start,
        FinancialStatement.period_end == customer_statement.period_end,
    )
    return list(session.scalars(query))


def get_expense_groups(session: Session, statement_ids: set[str]) -> dict[str, list[Expense]]:
    groups = defaultdict(list)
    for expense in session.scalars(select(Expense).where(Expense.statement_id.in_(statement_ids))):
        groups[expense.statement_id].append(expense)
    return dict(groups)
