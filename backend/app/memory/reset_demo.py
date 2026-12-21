"""Reset only one synthetic demo company's business memory."""
import argparse
import json

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Database
from app.financial.demos import DEMO_ACCESS
from app.financial.models import BusinessContext, BusinessContextProposal

from .service import CUSTOMER_SOURCE, owner


def reset_demo_memory(session: Session, company_id: str) -> dict:
    with session.begin():
        company = owner(session, company_id, lock=True)
        removed_proposals = session.execute(delete(BusinessContextProposal).where(
            BusinessContextProposal.company_id == company_id,
        )).rowcount
        removed_facts = session.execute(delete(BusinessContext).where(
            BusinessContext.company_id == company_id, BusinessContext.source == CUSTOMER_SOURCE,
        )).rowcount
        restored = session.execute(update(BusinessContext).where(
            BusinessContext.company_id == company_id, BusinessContext.source == company.source,
            (BusinessContext.state != "active") | BusinessContext.closed_on.is_not(None),
        ).values(state="active", closed_on=None)).rowcount
    return {"company_id": company_id, "removed_proposals": removed_proposals,
            "removed_customer_revisions": removed_facts, "restored_seeded_versions": restored}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", required=True, choices=DEMO_ACCESS)
    parser.add_argument("--confirm", required=True, choices=DEMO_ACCESS, help="Repeat the demo ID to permanently clear its memory changes.")
    args = parser.parse_args()
    if args.company != args.confirm:
        parser.error("The confirmation must match the selected demo company.")
    database = Database(Settings())
    try:
        with database.sessions() as session:
            print(json.dumps(reset_demo_memory(session, args.company)))
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
