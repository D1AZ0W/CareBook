import argparse

from app.config import get_settings
from app.db import connect, init_schema
from app.ingest.seed import ingest_documents, seed_lane2_demo
from app.rules.conflicts import evaluate_conflicts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotently ingest Maya's 10 PDFs into SQLite + FTS5."
    )
    parser.add_argument("--force", action="store_true", help="Re-ingest Lane 1 even if unchanged.")
    parser.add_argument(
        "--reset-demo", action="store_true", help="Reset Lane 2 demo My History state."
    )
    args = parser.parse_args()

    settings = get_settings()
    conn = connect(settings.db_path)
    try:
        init_schema(conn)
        result = ingest_documents(conn, settings, force=args.force)
        seeded = seed_lane2_demo(conn, settings, force_reset=args.reset_demo)
        conflicts = evaluate_conflicts(conn, settings.reference_date, settings.followup_date)
    finally:
        conn.close()

    status = "skipped (already up to date)" if result.skipped else "ingested"
    print(f"Lane 1 PDF ingestion: {status}")
    print(
        f"  documents={result.documents_count} chunks={result.chunks_count} "
        f"fts={result.fts_count} observations={result.observations_count} "
        f"med_events={result.medication_events_count} allergies={result.allergies_count}"
    )
    print(f"Lane 2 demo seed applied: {seeded}")
    print(
        f"Active rules: urgent={conflicts.urgent_count} amber={conflicts.amber_count} "
        f"info={conflicts.info_count}"
    )


if __name__ == "__main__":
    main()
