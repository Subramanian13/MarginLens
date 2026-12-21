import argparse
import json
import sys
from pathlib import Path

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config import Settings
from app.database import Database

from .manifest import DatasetFile, build_manifest
from .seed import seed_dataset, seed_meridian
from .service import get_demo_profiles
from .synthetic import DEFAULT_SEED, DEMO_IDS, generate
from .validation import validate_synthetic


def read_dataset(path: str) -> DatasetFile:
    raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    document = DatasetFile.model_validate_json(raw)
    report = validate_synthetic(document.dataset)
    if report.errors:
        raise ValueError("; ".join(report.errors))
    seed = document.manifest.get("random_seed")
    if type(seed) is not int or document.manifest != build_manifest(document.dataset, seed, report):
        raise ValueError("Manifest or dataset checksum does not match this dataset")
    return document


def main() -> None:
    parser = argparse.ArgumentParser(description="MarginLens synthetic financial data")
    commands = parser.add_subparsers(dest="command", required=True)
    generation = commands.add_parser("generate")
    generation.add_argument("--seed", type=int, default=DEFAULT_SEED)
    for name in ("validate", "summary", "seed"):
        commands.add_parser(name).add_argument("file", help="Dataset JSON file, or - for stdin")
    commands.add_parser("inspect")
    commands.add_parser("seed-meridian")
    args = parser.parse_args()

    try:
        if args.command == "generate":
            dataset = generate(args.seed)
            report = validate_synthetic(dataset)
            if report.errors:
                raise ValueError("; ".join(report.errors))
            print(DatasetFile(manifest=build_manifest(dataset, args.seed, report), dataset=dataset).model_dump_json(indent=2))
            return

        document = None if args.command in ("inspect", "seed-meridian") else read_dataset(args.file)
        if args.command in ("summary", "validate"):
            result = document.manifest if args.command == "summary" else {
                "valid": True, "sha256": document.manifest["sha256"]
            }
            print(json.dumps(result, indent=2))
            return

        database = Database(Settings())
        try:
            with database.sessions() as session:
                if args.command == "seed":
                    result = {"inserted": seed_dataset(session, document.dataset)}
                elif args.command == "seed-meridian":
                    result = {"inserted": seed_meridian(session)}
                else:
                    profiles = get_demo_profiles(session)
                    if not set(DEMO_IDS).issubset(row.company.company_id for row in profiles):
                        raise ValueError("Demo profiles are missing. Apply migrations and seed the dataset.")
                    result = [row.model_dump(mode="json") for row in profiles]
        finally:
            database.engine.dispose()
        print(json.dumps(result, indent=2))
    except IntegrityError as error:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        parser.exit(1, f"Database constraint rejected the data ({constraint or 'unknown'}). Transaction rolled back.\n")
    except SQLAlchemyError as error:
        parser.exit(1, f"Database operation failed ({type(error).__name__}). Check migrations and connectivity.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
