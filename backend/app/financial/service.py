from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .demos import DEMO_ACCESS
from .models import Company, FinancialStatement
from .repository import get_company, get_context, get_expenses, get_statements
from .schemas import CompanyRecord, ContextRecord, ExpenseRecord, Record, StatementRecord
from .synthetic import CURRENT_PERIOD


class StatementPeriod(Record):
    statement_id: str
    period_start: date
    period_end: date


class DemoCompany(Record):
    company_id: str
    company_name: str
    periods: list[StatementPeriod]


class DemoProfile(Record):
    company: CompanyRecord
    statement: StatementRecord
    ebitda_margin: Decimal | None
    expenses: list[ExpenseRecord] | None
    context: list[ContextRecord]


def get_allowed_company(session: Session, company_id: str) -> Company | None:
    source = DEMO_ACCESS.get(company_id)
    if source is None:
        return None
    company = get_company(session, company_id)
    if company is None or not company.is_demo_customer or company.source != source:
        return None
    return company


def list_demo_companies(session: Session) -> list[DemoCompany]:
    companies = []
    for company_id in DEMO_ACCESS:
        company = get_allowed_company(session, company_id)
        if company is not None:
            companies.append(DemoCompany(
                company_id=company.company_id, company_name=company.company_name,
                periods=[
                    StatementPeriod.model_validate(row) for row in get_statements(session, company_id)
                    if row.source == company.source
                ],
            ))
    return companies


def find_demo_statement(
    session: Session, company_id: str, statement_id: str | None,
) -> tuple[Company, FinancialStatement] | None:
    company = get_allowed_company(session, company_id)
    if company is None:
        return None
    if statement_id is None:
        matches = get_statements(session, company_id, period=CURRENT_PERIOD)
        statement = matches[0] if matches else None
    else:
        statement = session.scalar(select(FinancialStatement).where(
            FinancialStatement.statement_id == statement_id,
            FinancialStatement.company_id == company_id,
            FinancialStatement.source == company.source,
        ))
    if statement is None or statement.source != company.source:
        return None
    return company, statement


def get_demo_profile(session: Session, company_id: str, statement_id: str | None = None) -> DemoProfile | None:
    match = find_demo_statement(session, company_id, statement_id)
    if match is None:
        return None
    company, row = match
    statement = StatementRecord.model_validate(row)
    return DemoProfile(
        company=CompanyRecord.model_validate(company),
        statement=statement,
        ebitda_margin=statement.ebitda_margin,
        expenses=[
            ExpenseRecord.model_validate(line) for line in get_expenses(session, row.statement_id)
        ] if statement.has_detailed_pnl else None,
        context=[
            ContextRecord.model_validate(item).model_copy(update={"effective_until": item.applicable_until})
            for item in get_context(session, company_id, row.period_start, row.period_end)
        ],
    )


def get_demo_profiles(session: Session) -> list[DemoProfile]:
    profiles = []
    for company_id in DEMO_ACCESS:
        profile = get_demo_profile(session, company_id)
        if profile is not None:
            profiles.append(profile)
    return profiles
