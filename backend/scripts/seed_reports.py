"""Seed sample abuse reports from the test fixtures."""

import argparse
import asyncio
import json
from pathlib import Path

from _bootstrap import session_scope

from app.models.enums import ReportSource
from app.schemas.report import ReportCreate
from app.services.report_service import ReportService
from app.services.triage_service import TriageService


async def seed_reports(triage: bool = False) -> int:
    """Create sample reports, optionally triaging each one."""
    fixtures = (
        Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "sample_reports.json"
    )
    if not fixtures.exists():
        print(f"Sample reports file not found: {fixtures}")
        return 1

    sample_reports = json.loads(fixtures.read_text(encoding="utf-8"))
    failures = 0

    async with session_scope() as session:
        report_service = ReportService(session)
        triage_service = TriageService(session)

        print(f"Seeding {len(sample_reports)} sample reports...")

        for data in sample_reports:
            try:
                report = await report_service.create_report(
                    ReportCreate(
                        reporter_user_id=f"reporter_{data['id']}",
                        reported_user_id=f"target_{data['id']}",
                        reported_content_id=f"content_{data['id']}",
                        reported_content_type=data.get("content_type", "post"),
                        report_text=data["report_text"],
                        reported_content_text=data.get("content_text"),
                        report_source=ReportSource.USER,
                        metadata={"seed_id": data["id"], "notes": data.get("notes", "")},
                    )
                )
                line = f"  CREATED {data['id']}"

                if triage:
                    result = await triage_service.triage_report(report.id)
                    line += (
                        f" -> {result.primary_category.value} / "
                        f"{result.severity.value} / {result.recommended_action.value}"
                    )

                print(line)
            except Exception as exc:  # noqa: BLE001 — report and continue
                failures += 1
                print(f"  FAIL    {data.get('id', '?')}: {exc}")

    print(f"\nReport seeding complete ({failures} failure(s)).")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed sample abuse reports")
    parser.add_argument(
        "--triage",
        action="store_true",
        help="Run the triage pipeline on each seeded report (requires GOOGLE_API_KEY)",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(seed_reports(triage=args.triage)))
