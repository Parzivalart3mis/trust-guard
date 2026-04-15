"""Seed script to load policy documents into the database."""

import asyncio
import os
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.base import Base
from app.schemas.policy import PolicyUploadRequest
from app.services.policy_service import PolicyService

# Policy files to load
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


async def seed_policies():
    """Load all policy documents into the database."""
    # Create engine and session
    engine = create_async_engine(settings.async_database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        service = PolicyService(session)
        
        policies_dir = Path(__file__).parent.parent / "data" / "policies"
        
        print("Seeding policy documents...")
        
        for filename, name, category in POLICY_FILES:
            filepath = policies_dir / filename
            
            if not filepath.exists():
                print(f"  Warning: {filename} not found, skipping")
                continue
            
            # Read policy text
            with open(filepath, "r") as f:
                policy_text = f.read()
            
            # Create upload request
            from app.models.enums import AbuseCategory
            
            category_enum = AbuseCategory(category) if category else None
            
            upload_data = PolicyUploadRequest(
                name=name,
                category=category_enum,
                source_text=policy_text,
                version="1.0",
            )
            
            try:
                policy = await service.upload_policy(upload_data)
                print(f"  Loaded: {name} ({len(policy_text)} chars, chunked into policy chunks)")
            except Exception as e:
                print(f"  Error loading {name}: {e}")
        
        await session.commit()
        print("Policy seeding complete!")
    
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_policies())
