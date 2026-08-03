"""Seed policy documents: chunk, embed and index them for RAG.

Idempotent — re-running replaces the chunks of an existing policy rather than
duplicating them.
"""

import asyncio
from pathlib import Path

from _bootstrap import require_google_key, session_scope
from sqlalchemy import select

from app.models.enums import AbuseCategory
from app.models.policy_document import PolicyDocument
from app.schemas.policy import PolicyUploadRequest
from app.services.policy_service import PolicyService

POLICY_FILES = [
    ("community_guidelines.md", "Community Guidelines", None),
    ("fraud_policy.md", "Fraud & Scam Policy", "fraud_scam"),
    ("harassment_policy.md", "Harassment & Bullying Policy", "harassment_bullying"),
    ("hate_speech_policy.md", "Hate Speech Policy", "hate_speech"),
    ("spam_policy.md", "Spam & Inauthentic Behavior Policy", "spam_inauthentic"),
    ("violence_policy.md", "Violence & Threats Policy", "violence_threats"),
    ("csam_policy.md", "Child Safety & CSAM Policy", "csam_child_safety"),
    ("ip_policy.md", "Intellectual Property Policy", "ip_violation"),
]


async def seed_policies() -> int:
    """Load every policy document into the database. Returns the exit code."""
    require_google_key()

    policies_dir = Path(__file__).resolve().parent.parent / "data" / "policies"
    failures = 0

    async with session_scope() as session:
        service = PolicyService(session)
        print(f"Seeding policy documents from {policies_dir}")

        for filename, name, category in POLICY_FILES:
            filepath = policies_dir / filename
            if not filepath.exists():
                print(f"  SKIP  {name} — {filename} not found")
                failures += 1
                continue

            policy_text = filepath.read_text(encoding="utf-8")
            category_enum = AbuseCategory(category) if category else None

            try:
                existing = (
                    await session.execute(
                        select(PolicyDocument).where(PolicyDocument.name == name)
                    )
                ).scalar_one_or_none()

                if existing:
                    existing.source_text = policy_text
                    existing.category = category_enum
                    existing.is_active = True
                    await service.reindex_policy(existing)
                    policy = existing
                    verb = "REINDEX"
                else:
                    policy = await service.upload_policy(
                        PolicyUploadRequest(
                            name=name,
                            category=category_enum,
                            source_text=policy_text,
                            version="1.0",
                        )
                    )
                    verb = "LOADED"

                counts = await service.chunk_counts([policy.id])
                print(
                    f"  {verb:8} {name} "
                    f"({len(policy_text):,} chars, {counts.get(str(policy.id), 0)} chunks)"
                )
            except Exception as exc:  # noqa: BLE001 — report and continue
                failures += 1
                print(f"  FAIL    {name}: {exc}")

    if failures:
        print(f"\nCompleted with {failures} failure(s).")
        return 1

    print("\nPolicy seeding complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(seed_policies()))
