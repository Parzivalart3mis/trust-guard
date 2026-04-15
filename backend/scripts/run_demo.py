"""Demo script showing the triage pipeline in action."""

import asyncio
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.enums import ReportSource, ReportStatus
from app.models.report import Report
from app.schemas.report import ReportCreate
from app.services.report_service import ReportService
from app.services.triage_service import TriageService


async def demo():
    """Run demo of the triage pipeline."""
    print("=" * 70)
    print("TRUST & SAFETY TRIAGE AGENT - DEMO")
    print("=" * 70)
    
    engine = create_async_engine(settings.async_database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Create a sample fraud report
        print("\n1. Creating a sample fraud report...")
        print("-" * 40)
        
        report_service = ReportService(session)
        
        report_data = ReportCreate(
            reporter_user_id=f"victim_{uuid4().hex[:8]}",
            reported_user_id=f"scammer_{uuid4().hex[:8]}",
            reported_content_id=f"listing_{uuid4().hex[:8]}",
            reported_content_type="listing",
            report_text=(
                "This seller created a fake listing for a MacBook Pro at 80% off. "
                "I paid $400 via Venmo and they immediately went dark. "
                "Profile is now deleted. This is clearly a scam."
            ),
            reported_content_text=(
                "MacBook Pro 2024 - AMAZING DEAL 80% OFF! Limited time! "
                "Send payment to my Venmo @fakeuser. Trust me bro!"
            ),
            report_source=ReportSource.USER,
        )
        
        report = await report_service.create_report(report_data)
        print(f"Created report ID: {report.id}")
        print(f"Status: {report.status.value}")
        
        # Run triage
        print("\n2. Running triage pipeline...")
        print("-" * 40)
        
        triage_service = TriageService(session)
        
        try:
            result = await triage_service.triage_report(report.id)
            
            print(f"\nTRIAGE RESULT:")
            print(f"  Primary Category: {result.primary_category.value}")
            if result.secondary_category:
                print(f"  Secondary Category: {result.secondary_category.value}")
            print(f"  Category Confidence: {result.category_confidence:.2f}")
            print(f"  Severity: {result.severity.value}")
            print(f"  Priority Score: {result.priority_score}")
            print(f"  Recommended Action: {result.recommended_action.value}")
            print(f"  Action Confidence: {result.action_confidence:.2f}")
            print(f"  Model Used: {result.model_used}")
            print(f"  Total Tokens: {result.total_tokens_used}")
            print(f"  Latency: {result.total_latency_ms}ms")
            print(f"  Requires Human Review: {result.requires_human_review}")
            
            if result.grounding_score:
                print(f"  RAG Grounding Score: {result.grounding_score:.3f}")
            
            if result.policy_citations:
                print(f"\n  Policy Citations: {len(result.policy_citations)}")
                for i, citation in enumerate(result.policy_citations[:2], 1):
                    print(f"    {i}. {citation['policy_name']} (score: {citation['similarity_score']:.3f})")
                    # Truncate long text
                    text = citation['text'][:100] + "..." if len(citation['text']) > 100 else citation['text']
                    print(f"       {text}")
            
            # Check final status
            await session.refresh(report)
            print(f"\nFinal Report Status: {report.status.value}")
            
        except Exception as e:
            print(f"Error during triage: {e}")
            print("(This may require API keys to be configured)")
        
        print("\n" + "=" * 70)
        print("DEMO COMPLETE")
        print("=" * 70)
    
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(demo())
