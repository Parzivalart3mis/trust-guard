"""Pipeline orchestrator - coordinates the multi-agent triage pipeline.

This is the core component that:
1. Runs input guardrails
2. Routes to appropriate model
3. Executes classification → severity → action chains
4. Retrieves relevant policy chunks via RAG
5. Runs output guardrails and calibration
6. Persists results and audit logs
"""

import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.chains import ActionChain, ClassificationChain, SeverityChain
from app.config import settings
from app.guardrails import GuardrailsPipeline, GuardrailsResult
from app.guardrails.confidence_calibrator import ConfidenceCalibrator
from app.models.audit_log import AuditLog
from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    ReportStatus,
    SeverityLevel,
)
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.rag.retriever import PolicyRetriever, get_retriever
from app.schemas.policy import PolicySearchResult
from app.utils.logging import get_logger
from app.utils.metrics import (
    TRIAGE_LATENCY,
    TRIAGE_REQUESTS,
    TRIAGE_TOKENS,
)

logger = get_logger(__name__)


class TriageOrchestrator:
    """Orchestrates the full triage pipeline."""
    
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        """
        Initialize the orchestrator.
        
        Args:
            session: Database session for persistence
        """
        self.session = session
        
        # Initialize components
        self.guardrails = GuardrailsPipeline()
        self.calibrator = ConfidenceCalibrator()
        self.retriever = get_retriever()
        
        # Initialize chains
        self.classifier = ClassificationChain()
        self.severity_scorer = SeverityChain()
        self.action_recommender = ActionChain()
        
        logger.info("Triage orchestrator initialized")
    
    def _select_model(self, report: Report) -> str:
        """
        Select the appropriate model based on report characteristics.
        
        Rules:
        - Long reports (>500 chars) → Sonnet (complex)
        - Multiple users/incidents → Sonnet (complex)
        - Serial reporter (>5 prior reports) → Sonnet (scrutiny)
        - Automod source → Haiku (already pre-filtered)
        - Default → Sonnet
        """
        from app.models.enums import ReportSource
        
        # Use fallback for pre-filtered content
        if report.report_source == ReportSource.AUTOMOD and settings.USE_FALLBACK_MODEL:
            return settings.FALLBACK_MODEL
        
        # Complex reports need more reasoning
        if len(report.report_text) > 500:
            return settings.PRIMARY_MODEL
        
        # Default to primary model for safety
        return settings.PRIMARY_MODEL
    
    async def _log_audit_event(
        self,
        report_id: str,
        event_type: str,
        actor: str,
        details: Dict,
    ) -> None:
        """Log an audit event."""
        audit_entry = AuditLog(
            report_id=report_id,
            event_type=event_type,
            actor=actor,
            details=details,
        )
        self.session.add(audit_entry)
        await self.session.flush()
    
    async def _get_user_history(
        self,
        user_id: str,
        role: str,
    ) -> Optional[Dict]:
        """Get user report history from database."""
        from app.models.user_report_history import UserReportHistory
        
        result = await self.session.execute(
            select(UserReportHistory).where(
                UserReportHistory.user_id == user_id,
                UserReportHistory.role == role,
            )
        )
        history = result.scalar_one_or_none()
        
        if history:
            return {
                "total_reports": history.total_reports,
                "upheld_reports": history.upheld_reports,
                "categories": [c.value for c in history.categories_seen],
                "risk_score": float(history.risk_score),
            }
        return None
    
    async def _update_report_status(
        self,
        report: Report,
        status: ReportStatus,
    ) -> None:
        """Update report status."""
        report.status = status
        report.updated_at = datetime.utcnow()
        await self.session.flush()
    
    async def triage(
        self,
        report: Report,
        force_reprocess: bool = False,
    ) -> Tuple[TriageResult, GuardrailsResult]:
        """
        Execute the full triage pipeline on a report.
        
        Pipeline flow:
        1. Pre-processing: Run input guardrails
        2. Classification: Classify abuse category
        3. Severity: Score severity and priority
        4. RAG: Retrieve relevant policy chunks
        5. Action: Recommend enforcement action
        6. Post-processing: Calibrate confidence, apply rules
        7. Persistence: Save triage result and audit logs
        
        Args:
            report: The report to triage
            force_reprocess: Whether to re-triage an already triaged report
            
        Returns:
            Tuple of (TriageResult, GuardrailsResult)
        """
        start_time = time.time()
        total_tokens = 0
        
        try:
            # Check if already triaged
            if report.triage_result and not force_reprocess:
                logger.info("Report already triaged, skipping", report_id=report.id)
                return report.triage_result, GuardrailsResult(
                    injection_detected=False,
                    injection_result=None,
                    redaction_result=None,
                    validation_errors=[],
                    calibration_notes=[],
                    requires_human_review=False,
                    human_review_reason=None,
                    is_auto_actionable=False,
                    guardrails_triggered=[],
                )
            
            # Update status to triaging
            await self._update_report_status(report, ReportStatus.TRIAGING)
            await self._log_audit_event(
                report_id=report.id,
                event_type="triage.started",
                actor="system",
                details={
                    "pipeline_version": settings.PIPELINE_VERSION,
                    "force_reprocess": force_reprocess,
                },
            )
            
            # === INPUT GUARDRAILS ===
            logger.info("Running input guardrails", report_id=report.id)
            
            redacted_report, redacted_content, guardrails_result = self.guardrails.run_input_guardrails(
                report_text=report.report_text,
                content_text=report.reported_content_text,
            )
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="guardrails.input.completed",
                actor="system",
                details=guardrails_result.to_dict(),
            )
            
            # === CLASSIFICATION ===
            logger.info("Running classification", report_id=report.id)
            
            model_used = self._select_model(report)
            
            classification_output, tokens = await self.classifier.classify(
                report_text=redacted_report,
                content_text=redacted_content,
                content_type=report.reported_content_type.value if report.reported_content_type else None,
                reporter_id=report.reporter_user_id,
                reported_user_id=report.reported_user_id,
            )
            total_tokens += tokens
            
            # Calibrate classification confidence
            calibrated_category_confidence, cal_notes = self.calibrator.calibrate_classification(
                raw_confidence=classification_output.confidence,
                report_text=redacted_report,
                has_secondary_category=classification_output.secondary_category is not None,
                primary_category=classification_output.primary_category,
            )
            guardrails_result.calibration_notes.extend(cal_notes)
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.classifier.completed",
                actor=f"agent:classifier:{model_used}",
                details={
                    "primary_category": classification_output.primary_category.value,
                    "confidence": calibrated_category_confidence,
                    "raw_confidence": classification_output.confidence,
                },
            )
            
            # === SEVERITY SCORING ===
            logger.info("Running severity scoring", report_id=report.id)
            
            reporter_history = await self._get_user_history(report.reporter_user_id, "reporter")
            reported_history = await self._get_user_history(report.reported_user_id, "reported")
            
            severity_output, tokens = await self.severity_scorer.score_severity(
                report_text=redacted_report,
                content_text=redacted_content,
                content_type=report.reported_content_type.value if report.reported_content_type else None,
                primary_category=classification_output.primary_category,
                category_confidence=calibrated_category_confidence,
                classification_reasoning=classification_output.reasoning,
                reporter_history=reporter_history,
                reported_history=reported_history,
            )
            total_tokens += tokens
            
            # Calibrate severity confidence
            calibrated_severity_confidence, sev_notes = self.calibrator.calibrate_severity(
                raw_confidence=severity_output.confidence,
                category_confidence=calibrated_category_confidence,
                report_text=redacted_report,
            )
            guardrails_result.calibration_notes.extend(sev_notes)
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.severity.completed",
                actor=f"agent:severity:{model_used}",
                details={
                    "severity": severity_output.severity.value,
                    "priority_score": severity_output.priority_score,
                    "confidence": calibrated_severity_confidence,
                },
            )
            
            # === RAG RETRIEVAL ===
            logger.info("Running RAG retrieval", report_id=report.id)
            
            policy_citations = await self.retriever.retrieve_for_classification(
                session=self.session,
                classification_reasoning=classification_output.reasoning,
                category=classification_output.primary_category,
            )
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="rag.retrieval.completed",
                actor="system",
                details={
                    "chunks_retrieved": len(policy_citations),
                    "chunk_ids": [str(c.chunk_id) for c in policy_citations],
                },
            )
            
            # === ACTION RECOMMENDATION ===
            logger.info("Running action recommendation", report_id=report.id)
            
            is_repeat_offender = reported_history.get("upheld_reports", 0) > 0 if reported_history else False
            prior_enforcements = reported_history.get("upheld_reports", 0) if reported_history else 0
            
            action_output, tokens = await self.action_recommender.recommend_action(
                report_text=redacted_report,
                content_type=report.reported_content_type.value if report.reported_content_type else None,
                primary_category=classification_output.primary_category,
                category_confidence=calibrated_category_confidence,
                classification_reasoning=classification_output.reasoning,
                severity=severity_output.severity,
                severity_confidence=calibrated_severity_confidence,
                priority_score=severity_output.priority_score,
                severity_reasoning=severity_output.reasoning,
                policy_citations=policy_citations,
                is_repeat_offender=is_repeat_offender,
                prior_enforcements=prior_enforcements,
            )
            total_tokens += tokens
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.action.completed",
                actor=f"agent:action:{model_used}",
                details={
                    "recommended_action": action_output.recommended_action.value,
                    "confidence": action_output.confidence,
                },
            )
            
            # === OUTPUT GUARDRAILS ===
            logger.info("Running output guardrails", report_id=report.id)
            
            guardrails_result = self.guardrails.apply_output_guardrails(
                result=guardrails_result,
                category=classification_output.primary_category,
                severity=severity_output.severity,
                category_confidence=calibrated_category_confidence,
                action_confidence=action_output.confidence,
                recommended_action=action_output.recommended_action,
                report_text=redacted_report,
            )
            
            # === CREATE TRIAGE RESULT ===
            latency_ms = int((time.time() - start_time) * 1000)
            
            triage_result = TriageResult(
                report_id=report.id,
                primary_category=classification_output.primary_category,
                secondary_category=classification_output.secondary_category,
                category_confidence=calibrated_category_confidence,
                category_reasoning=classification_output.reasoning,
                severity=severity_output.severity,
                severity_confidence=calibrated_severity_confidence,
                severity_reasoning=severity_output.reasoning,
                priority_score=severity_output.priority_score,
                recommended_action=action_output.recommended_action,
                action_confidence=action_output.confidence,
                action_justification=action_output.justification,
                policy_citations=[
                    {
                        "chunk_id": str(c.chunk_id),
                        "text": c.text,
                        "similarity_score": c.similarity_score,
                        "policy_name": c.policy_name,
                    }
                    for c in policy_citations
                ],
                grounding_score=sum(c.similarity_score for c in policy_citations) / len(policy_citations) if policy_citations else None,
                model_used=model_used,
                total_tokens_used=total_tokens,
                total_latency_ms=latency_ms,
                pipeline_version=settings.PIPELINE_VERSION,
                guardrails_triggered=guardrails_result.guardrails_triggered,
                requires_human_review=guardrails_result.requires_human_review,
                human_review_reason=guardrails_result.human_review_reason,
                is_auto_actionable=guardrails_result.is_auto_actionable,
            )
            
            self.session.add(triage_result)
            
            # Update report status
            if guardrails_result.requires_human_review:
                await self._update_report_status(report, ReportStatus.HUMAN_REVIEW)
            else:
                await self._update_report_status(report, ReportStatus.TRIAGED)
            
            await self.session.flush()
            
            # Log completion
            await self._log_audit_event(
                report_id=report.id,
                event_type="triage.completed",
                actor="system",
                details={
                    "triage_result_id": str(triage_result.id),
                    "latency_ms": latency_ms,
                    "total_tokens": total_tokens,
                    "requires_human_review": guardrails_result.requires_human_review,
                },
            )
            
            # Record metrics
            TRIAGE_LATENCY.observe(latency_ms / 1000)
            TRIAGE_TOKENS.labels(model=model_used).inc(total_tokens)
            TRIAGE_REQUESTS.labels(
                status="success",
                category=classification_output.primary_category.value,
            ).inc()
            
            logger.info(
                "Triage completed successfully",
                report_id=report.id,
                category=classification_output.primary_category.value,
                severity=severity_output.severity.value,
                latency_ms=latency_ms,
                tokens=total_tokens,
            )
            
            return triage_result, guardrails_result
            
        except Exception as e:
            logger.error(f"Triage failed: {e}", report_id=report.id)
            
            # Update status to error state
            await self._update_report_status(report, ReportStatus.HUMAN_REVIEW)
            
            await self._log_audit_event(
                report_id=report.id,
                event_type="triage.failed",
                actor="system",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                },
            )
            
            TRIAGE_REQUESTS.labels(
                status="error",
                category="unknown",
            ).inc()
            
            raise
