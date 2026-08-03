"""End-to-end demo of the triage pipeline against a live Gemini model."""

import asyncio
from uuid import uuid4

from _bootstrap import require_google_key, session_scope

from app.config import settings
from app.models.enums import ReportSource
from app.schemas.report import ReportCreate
from app.services.report_service import ReportService
from app.services.triage_service import TriageService

RULE = "=" * 72

DEMO_REPORT = ReportCreate(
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


async def demo() -> int:
    """Submit a report, triage it and print the full result."""
    require_google_key()

    print(RULE)
    print("TRUSTGUARD — TRIAGE PIPELINE DEMO")
    print(f"Provider: Google Gemini | Model: {settings.PRIMARY_MODEL}")
    print(RULE)

    async with session_scope() as session:
        print("\n1. Submitting a marketplace fraud report")
        print("-" * 40)
        report = await ReportService(session).create_report(DEMO_REPORT)
        print(f"   report_id: {report.id}")
        print(f"   status:    {report.status.value}")

        print("\n2. Running the multi-agent pipeline")
        print("-" * 40)
        try:
            result = await TriageService(session).triage_report(report.id)
        except Exception as exc:  # noqa: BLE001
            print(f"   Triage failed: {exc}")
            return 1

        print("\n   CLASSIFICATION")
        print(f"     category:    {result.primary_category.value}")
        if result.secondary_category:
            print(f"     secondary:   {result.secondary_category.value}")
        print(f"     confidence:  {result.category_confidence:.2f}")
        print(f"     reasoning:   {_wrap(result.category_reasoning)}")

        print("\n   SEVERITY")
        print(f"     level:       {result.severity.value}")
        print(f"     priority:    {result.priority_score}/100")
        print(f"     confidence:  {result.severity_confidence:.2f}")

        print("\n   ACTION")
        print(f"     recommended: {result.recommended_action.value}")
        print(f"     confidence:  {result.action_confidence:.2f}")
        print(f"     justified:   {_wrap(result.action_justification)}")

        print("\n   GROUNDING")
        if result.policy_citations:
            score = result.grounding_score or 0.0
            print(f"     score:       {score:.3f} over {len(result.policy_citations)} citation(s)")
            for i, citation in enumerate(result.policy_citations[:3], 1):
                print(
                    f"     {i}. {citation['policy_name']} "
                    f"(similarity {citation['similarity_score']:.3f})"
                )
                print(f"        {_wrap(citation['text'], width=90)}")
        else:
            print("     no policy passages cleared the similarity threshold")
            print("     (run `make seed-policies` to index the guidelines)")

        print("\n   PIPELINE")
        print(f"     model:       {result.model_used}")
        print(f"     tokens:      {result.total_tokens_used:,}")
        print(f"     latency:     {result.total_latency_ms:,} ms")
        print(f"     review req.: {result.requires_human_review}")
        if result.human_review_reason:
            print(f"     reason:      {result.human_review_reason}")
        print(f"     guardrails:  {len(result.guardrails_triggered)} triggered")

        await session.refresh(report)
        print(f"\n   Final report status: {report.status.value}")

    print("\n" + RULE)
    print("DEMO COMPLETE")
    print(RULE)
    return 0


def _wrap(text: str, width: int = 100) -> str:
    """Truncate long text for terminal output."""
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[: width - 1] + "…"


if __name__ == "__main__":
    raise SystemExit(asyncio.run(demo()))
