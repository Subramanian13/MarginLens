"""Remove observability traces older than the prototype retention window."""

import argparse
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select

from app.config import Settings
from app.database import Database

from .models import RequestTrace
from .service import RETENTION_DAYS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Delete old trace metadata. By default only count it.")
    args = parser.parse_args()
    database = Database(Settings())
    expired = RequestTrace.started_at < datetime.now(UTC) - timedelta(days=RETENTION_DAYS)
    try:
        with database.sessions.begin() as session:
            if args.apply:
                print(f"Deleted traces: {session.execute(delete(RequestTrace).where(expired)).rowcount}")
            else:
                print(f"Traces eligible for pruning: {session.scalar(select(func.count()).select_from(RequestTrace).where(expired))}")
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
