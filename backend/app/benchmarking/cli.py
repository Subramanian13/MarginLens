import argparse
import json

from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.database import Database
from app.financial.demos import DEMO_ACCESS, MERIDIAN_ID

from .attribution import ranked_expenses
from .simulation import Adjustment, CategoryRequest, ManualRequest, benchmark_simulation, manual_simulation
from .service import get_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect internal synthetic benchmark diagnostics")
    parser.add_argument("--company", choices=DEMO_ACCESS, help="Default: all four synthetic demo companies")
    parser.add_argument("--statement", help="Default: the demo company's 2025/26 statement")
    args = parser.parse_args()
    if args.statement and not args.company:
        parser.error("--statement requires --company")

    settings = Settings()
    database = Database(settings)
    try:
        with database.sessions() as session:
            output = {}
            for company_id in (args.company,) if args.company else DEMO_ACCESS:
                result = get_benchmark(session, company_id, args.statement, settings.benchmark_policy)
                if result is None:
                    parser.exit(1, f"No matching synthetic demo statement for {company_id}.\n")
                output[company_id] = {
                    "benchmark": result.response.model_dump(mode="json"),
                    "diagnostics": result.diagnostics.model_dump(mode="json"),
                }
                if result.attribution:
                    output[company_id]["attribution"] = result.attribution.totals.model_dump(mode="json")
                    output[company_id]["expenses"] = [
                        row.model_dump(mode="json")
                        for row in ranked_expenses(
                            result.attribution, result.response.customer_turnover, "absolute", "all",
                        )
                    ]
                if company_id == MERIDIAN_ID:
                    fuel = Adjustment(category_id="fuel", reduction_percentage="0.10")
                    staff = Adjustment(category_id="staff", reduction_percentage="0.05")
                    output[company_id]["scenarios"] = {
                        "fuel_10_percent": manual_simulation(
                            result, ManualRequest(adjustments=[fuel]),
                        ).model_dump(mode="json"),
                        "staff_5_fuel_10_percent": manual_simulation(
                            result, ManualRequest(adjustments=[staff, fuel]),
                        ).model_dump(mode="json"),
                        "fuel_benchmark_reference": benchmark_simulation(
                            result, CategoryRequest(category_id="fuel"),
                        ).model_dump(mode="json"),
                    }
            print(json.dumps(output, indent=2))
    except SQLAlchemyError as error:
        parser.exit(1, f"Database operation failed ({type(error).__name__}). Check migrations and connectivity.\n")
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
