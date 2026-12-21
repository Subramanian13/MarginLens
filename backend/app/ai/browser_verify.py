"""Run the real API with disposable synthetic data for browser verification."""
import argparse
import asyncio
from contextlib import contextmanager
from decimal import Decimal
import json
import signal

import uvicorn

from app.config import Settings
from app.database import Database
from app.main import create_app

from .evaluation.__main__ import BudgetedProvider
from .evaluation.fixtures import isolated_sessions
from .provider import OpenAIProvider


class BrowserVerificationServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        # Keep shutdown inside the verification process so it can report cost and drop the schema.
        loop = asyncio.get_running_loop()
        signals = (signal.SIGINT, signal.SIGTERM)
        for item in signals:
            loop.add_signal_handler(item, self.handle_exit, item, None)
        try:
            yield
        finally:
            for item in signals:
                loop.remove_signal_handler(item)


async def serve(final_checks: bool = False) -> None:
    settings = Settings(
        ai_enabled=True, openai_model="gpt-6.2-sol", ai_reviewer_model="gpt-6.2-sol",
        cors_origins=["http://localhost:5174"], observability_enabled=final_checks,
    )
    if not settings.openai_api_key or not settings.openai_api_key.get_secret_value().strip():
        raise SystemExit("Configure OPENAI_API_KEY securely before browser verification.")
    raw = OpenAIProvider.create(settings.openai_api_key.get_secret_value().strip(), settings.ai_request_timeout_seconds)
    budget = BudgetedProvider(raw, cap=Decimal("1" if final_checks else "2"))
    database = Database(settings)
    try:
        model = await raw.verify_model(settings.openai_model)
        with isolated_sessions(database, with_confirmed_history=False) as sessions:
            database.sessions = sessions
            app = create_app(settings, budget, database=database)
            server = BrowserVerificationServer(uvicorn.Config(app, host="0.0.0.0", port=8000, access_log=False))
            await server.serve()
        print(json.dumps({
            "model": model, "reviewer": settings.ai_reviewer_model, "budget_usd": str(budget.cap),
            "estimated_cost_usd": str(budget.spent), "reserve_for_unknown_usage_usd": str(budget.consumed_unknown),
            "calls": budget.calls, "isolated_schema_removed": True,
        }), flush=True)
    finally:
        database.engine.dispose()
        await raw.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--final-checks", action="store_true", help="Use the $1 final integration budget and runtime traces.")
    args = parser.parse_args()
    if not args.live:
        parser.error("Explicit --live opt-in is required.")
    asyncio.run(serve(args.final_checks))


if __name__ == "__main__":
    main()
