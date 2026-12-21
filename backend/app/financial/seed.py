from itertools import batched

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .demos import generate_meridian
from .models import BusinessContext, Company, Expense, ExpenseCategory, FinancialStatement
from .schemas import Dataset
from .validation import validate, validate_synthetic


def seed_dataset(session: Session, dataset: Dataset) -> dict[str, int]:
    """Insert a validated dataset atomically. Existing rows must match exactly."""
    report = validate_synthetic(dataset)
    if report.errors:
        raise ValueError("; ".join(report.errors))
    return insert_dataset(session, dataset)


def seed_meridian(session: Session) -> dict[str, int]:
    dataset = generate_meridian()
    report = validate(dataset)
    if report.errors:
        raise ValueError("; ".join(report.errors))
    return insert_dataset(session, dataset)


def insert_dataset(session: Session, dataset: Dataset) -> dict[str, int]:
    inserted = {}
    with session.begin():
        for model, records in (
            (Company, dataset.companies),
            (ExpenseCategory, dataset.categories),
            (FinancialStatement, dataset.statements),
            (Expense, dataset.expenses),
            (BusinessContext, dataset.contexts),
        ):
            table = model.__table__
            primary_key = next(iter(table.primary_key.columns))
            count = 0
            for batch in batched(records, 500):
                values = [row.model_dump() for row in batch]
                command = insert(table).values(values).on_conflict_do_nothing(
                    index_elements=[primary_key]
                ).returning(primary_key)
                count += len(session.scalars(command).all())
                ids = [row[primary_key.key] for row in values]
                existing = {
                    row[primary_key.key]: row
                    for row in session.execute(select(table).where(primary_key.in_(ids))).mappings()
                }
                for expected in values:
                    identifier = expected[primary_key.key]
                    if any(existing[identifier][key] != value for key, value in expected.items()):
                        raise ValueError(f"Conflicting {table.name} row {identifier}. Seed rolled back.")
            inserted[table.name] = count

        statement_ids = [row.statement_id for row in dataset.statements]
        stored_expenses = set(session.scalars(
            select(Expense.expense_id).where(Expense.statement_id.in_(statement_ids))
        ))
        if stored_expenses != {row.expense_id for row in dataset.expenses}:
            raise ValueError("Existing expense rows differ from the dataset. Seed rolled back.")
    return inserted
