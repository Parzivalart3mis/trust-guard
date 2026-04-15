"""Seed script to load sample reports for testing."""

import asyncio
import json
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.enums import ReportSource
from app.schemas.report import ReportCreate
from app.services.report_service import ReportService


async def seed_reports():
    """Load sample reports from fixtures."""
    engine = create_async_engine(settings.async_database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        service = ReportService(session)
        
        # Load sample reports
        fixtures_dir = Path(__file__).parent.parent / "tests" / "fixtures"
        sample_file = fixtures_dir / "sample_reports.json"
        
        if not sample_file.exists():
            print(f"Sample reports file not found: {sample_file}")
            return
        
        with open(sample_file, "r") as f:
            sample_reports = json.load(f)
        
        print(f"Seeding {len(sample_reports)} sample reports...")
        
        for report_data in sample_reports:
            try:
                create_data = ReportCreate(
                    reporter_user_id=f"reporter_{report_data['id']}",
                    reported_user_id=f"target_{report_data['id']}",
                    reported_content_id=f"content_{report_data['id']}",
                    reported_content_type=report_data.get("content_type", "post"),
                    report_text=report_data["report_text"],
                    reported_content_text=report_data.get("content_text"),
                    report_source=ReportSource.USER,
                )
                
                report = await service.create_report(create_data)
                print(f"  Created: {report_data['id']} - {report_data.get('notes', 'No notes')}")
            except Exception as e:
                print(f"  Error creating {report_data['id']}: {e}")
        
        await session.commit()
        print("Report seeding complete!")
    
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_reports())
