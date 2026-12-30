"""Standalone CLI script to seed QuotaForge demo data idempotently."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database.seed import seed_demo_database  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed QuotaForge demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Erase existing data and re-seed from scratch.",
    )
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_database(db, force_reset=args.reset)
    print("QuotaForge demo seed complete.")


if __name__ == "__main__":
    main()
