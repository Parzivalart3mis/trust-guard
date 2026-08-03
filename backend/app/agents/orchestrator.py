"""Pipeline orchestrator — coordinates the multi-agent triage pipeline.

Flow
----
    input guardrails
        -> classification            (LLM)
        -> severity  ‖  RAG retrieval (LLM ‖ pgvector, run concurrently)
        -> action                    (LLM, grounded in retrieved policy)
        -> output guardrails + calibration
        -> persistence + audit trail

Severity scoring and policy retrieval both depend only on the classification,
and nothing depends on both until the action stage — so they run concurrently.
That removes one full network round trip from every triage.
"""

import asyncio
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.chains import (
    ActionChain,
    ActionOutput,
    ClassificationChain,
    ClassificationOutput,
    SeverityChain,
    SeverityOutput,
)
from app.config import settings
from app.guardrails import GuardrailsPipeline, GuardrailsResult
from app.guardrails.confidence_calibrator import ConfidenceCalibrator
from app.llm import LLMUsage
from app.models.audit_log import AuditLog
from app.models.base import utcnow
from app.models.enums import ReportSource, ReportStatus
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.models.user_report_history import UserReportHistory
from app.rag.retriever import get_retriever
from app.schemas.policy import PolicySearchResult
from app.utils.logging import get_logger
from app.utils.metrics import (
    ESCALATIONS,
    REPORTS_BY_CATEGORY,
    REPORTS_BY_SEVERITY,
    TRIAGE_LATENCY,
    TRIAGE_REQUESTS,
    TRIAGE_TOKENS,
)

logger = get_logger(__name__)

# Reports longer than this are treated as complex and routed to the primary model.
_COMPLEX_REPORT_CHARS = 500


def _empty_guardrails_result() -> GuardrailsResult:
    """A neutral guardrails result (used when triage is skipped)."""
    return GuardrailsResult(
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


class TriageOrchestrator:
    """Orchestrates the full triage pipeline for a single report."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

        self.guardrails = GuardrailsPipeline(
            enable_injection_detection=settings.ENABLE_PROMPT_INJECTION_DETECTION,
            enable_pii_redaction=settings.ENABLE_PII_REDACTION,
        )
        self.calibrator = ConfidenceCalibrator()
        self.retriever = get_retriever()

        self.classifier = ClassificationChain()
        self.severity_scorer = SeverityChain()
        self.action_recommender = ActionChain()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _select_model(self, report: Report) -> str:
        """Pick a model for this report.

        Automod-sourced content has already been machine-filtered, so it gets
        the cheaper model. Everything else — and anything long enough to need
        real reasoning — goes to the primary model.
        """
        if report.report_source is ReportSource.AUTOMOD and settings.USE_FALLBACK_MODEL:
            return settings.FALLBACK_MODEL
        if len(report.report_text) > _COMPLEX_REPORT_CHARS:
            return settings.PRIMARY_MODEL
        return settings.PRIMARY_MODEL

    async def _log_audit_event(
        self,
        report_id: str,
        event_type: str,
        actor: str,
        details: dict,
    ) -> None:
        """Append an audit entry."""
        self.session.add(
            AuditLog(
                report_id=report_id,
                event_type=event_type,
                actor=actor,
                details=details,
            )
        )
        await self.session.flush()

    async def _get_user_history(self, user_id: str, role: str) -> dict | None:
        """Fetch a user's report history for recidivism signals."""
        result = await self.session.execute(
            select(UserReportHistory).where(
                UserReportHistory.user_id == user_id,
                UserReportHistory.role == role,
            )
        )
        history = result.scalar_one_or_none()
        if not history:
            return None

        return {
            "total_reports": history.total_reports,
            "upheld_reports": history.upheld_reports,
            "categories": [
                c.value if hasattr(c, "value") else str(c) for c in (history.categories_seen or [])
            ],
            "risk_score": float(history.risk_score or 0.0),
        }

    async def _update_report_status(self, report: Report, status: ReportStatus) -> None:
        """Move a report to a new workflow status."""
        report.status = status
        report.updated_at = utcnow()
        await self.session.flush()

    async def _existing_result(self, report: Report) -> TriageResult | None:
        """Look up any stored triage result for this report.

        Queried rather than read off ``report.triage_result`` so the
        orchestrator works with a freshly constructed Report too — touching an
        unloaded relationship from async code raises MissingGreenlet.
        """
        result = await self.session.execute(
            select(TriageResult).where(TriageResult.report_id == report.id)
        )
        return result.scalar_one_or_none()

    async def _retrieve_policies(
        self,
        classification: ClassificationOutput,
    ) -> list[PolicySearchResult]:
        """Retrieve grounding policy chunks, degrading to none on failure.

        A RAG outage must not take down triage: the action agent is told when
        no passages were retrieved and the grounding score reflects it.
        """
        try:
            return await self.retriever.retrieve_for_classification(
                session=self.session,
                classification_reasoning=classification.reasoning,
                category=classification.primary_category,
            )
        except Exception as exc:
            # RAGError already carries a truncated message; anything else gets
            # trimmed here so a driver error cannot flood the logs.
            logger.error(
                "Policy retrieval failed, continuing ungrounded",
                error=str(exc)[:300],
            )
            return []

    # ------------------------------------------------------------------
    # Pipeline
    # ------------------------------------------------------------------
    async def triage(
        self,
        report: Report,
        force_reprocess: bool = False,
    ) -> tuple[TriageResult, GuardrailsResult]:
        """Execute the full triage pipeline on a report.

        Returns:
            (TriageResult, GuardrailsResult)

        Raises:
            Exception: re-raised after the report is parked in HUMAN_REVIEW and
            the failure is written to the audit trail.
        """
        start_time = time.monotonic()
        usage = LLMUsage()

        existing = await self._existing_result(report)
        if existing is not None and not force_reprocess:
            logger.info("Report already triaged, skipping", report_id=report.id)
            return existing, _empty_guardrails_result()

        model_used = self._select_model(report)

        try:
            await self._update_report_status(report, ReportStatus.TRIAGING)
            await self._log_audit_event(
                report_id=report.id,
                event_type="triage.started",
                actor="system",
                details={
                    "pipeline_version": settings.PIPELINE_VERSION,
                    "force_reprocess": force_reprocess,
                    "model": model_used,
                },
            )

            # === INPUT GUARDRAILS ===
            (
                redacted_report,
                redacted_content,
                guardrails_result,
            ) = self.guardrails.run_input_guardrails(
                report_text=report.report_text,
                content_text=report.reported_content_text,
            )
            await self._log_audit_event(
                report_id=report.id,
                event_type="guardrails.input.completed",
                actor="system",
                details=guardrails_result.to_dict(),
            )

            content_type = (
                report.reported_content_type.value if report.reported_content_type else None
            )

            # === CLASSIFICATION ===
            classification, cls_usage = await self.classifier.classify(
                report_text=redacted_report,
                content_text=redacted_content,
                content_type=content_type,
                reporter_id=report.reporter_user_id,
                reported_user_id=report.reported_user_id,
                model_name=model_used,
            )
            usage = usage.merge(cls_usage)

            category_confidence, cal_notes = self.calibrator.calibrate_classification(
                raw_confidence=classification.confidence,
                report_text=redacted_report,
                has_secondary_category=classification.secondary_category is not None,
                primary_category=classification.primary_category,
            )
            guardrails_result.calibration_notes.extend(cal_notes)

            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.classifier.completed",
                actor=f"agent:classifier:{model_used}",
                details={
                    "primary_category": classification.primary_category.value,
                    "secondary_category": (
                        classification.secondary_category.value
                        if classification.secondary_category
                        else None
                    ),
                    "confidence": category_confidence,
                    "raw_confidence": classification.confidence,
                    "tokens": cls_usage.total_tokens,
                },
            )

            # === SEVERITY ‖ RAG RETRIEVAL ===
            reporter_history = await self._get_user_history(report.reporter_user_id, "reporter")
            reported_history = await self._get_user_history(report.reported_user_id, "reported")

            severity_task = self.severity_scorer.score_severity(
                report_text=redacted_report,
                content_text=redacted_content,
                content_type=content_type,
                primary_category=classification.primary_category,
                category_confidence=category_confidence,
                classification_reasoning=classification.reasoning,
                reporter_history=reporter_history,
                reported_history=reported_history,
                model_name=model_used,
            )
            # Safe to gather: AsyncSession is not concurrency-safe, but only
            # _retrieve_policies touches it — the severity call is pure network
            # I/O against Gemini.
            (severity, sev_usage), policy_citations = await asyncio.gather(
                severity_task,
                self._retrieve_policies(classification),
            )
            usage = usage.merge(sev_usage)

            severity_confidence, sev_notes = self.calibrator.calibrate_severity(
                raw_confidence=severity.confidence,
                category_confidence=category_confidence,
                report_text=redacted_report,
            )
            guardrails_result.calibration_notes.extend(sev_notes)

            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.severity.completed",
                actor=f"agent:severity:{model_used}",
                details={
                    "severity": severity.severity.value,
                    "priority_score": severity.priority_score,
                    "confidence": severity_confidence,
                    "tokens": sev_usage.total_tokens,
                },
            )
            await self._log_audit_event(
                report_id=report.id,
                event_type="rag.retrieval.completed",
                actor="system",
                details={
                    "chunks_retrieved": len(policy_citations),
                    "chunk_ids": [str(c.chunk_id) for c in policy_citations],
                    "avg_similarity": _avg_similarity(policy_citations),
                },
            )

            # === ACTION ===
            prior_enforcements = (
                reported_history.get("upheld_reports", 0) if reported_history else 0
            )
            action, act_usage = await self.action_recommender.recommend_action(
                report_text=redacted_report,
                content_type=content_type,
                primary_category=classification.primary_category,
                category_confidence=category_confidence,
                classification_reasoning=classification.reasoning,
                severity=severity.severity,
                severity_confidence=severity_confidence,
                priority_score=severity.priority_score,
                severity_reasoning=severity.reasoning,
                policy_citations=policy_citations,
                is_repeat_offender=prior_enforcements > 0,
                prior_enforcements=prior_enforcements,
                model_name=model_used,
            )
            usage = usage.merge(act_usage)

            await self._log_audit_event(
                report_id=report.id,
                event_type="agent.action.completed",
                actor=f"agent:action:{model_used}",
                details={
                    "recommended_action": action.recommended_action.value,
                    "confidence": action.confidence,
                    "tokens": act_usage.total_tokens,
                },
            )

            # === OUTPUT GUARDRAILS ===
            guardrails_result = self.guardrails.apply_output_guardrails(
                result=guardrails_result,
                category=classification.primary_category,
                severity=severity.severity,
                category_confidence=category_confidence,
                action_confidence=action.confidence,
                recommended_action=action.recommended_action,
                report_text=redacted_report,
            )

            # === PERSIST ===
            latency_ms = int((time.monotonic() - start_time) * 1000)
            triage_result = self._build_result(
                report=report,
                classification=classification,
                category_confidence=category_confidence,
                severity=severity,
                severity_confidence=severity_confidence,
                action=action,
                policy_citations=policy_citations,
                guardrails_result=guardrails_result,
                model_used=model_used,
                usage=usage,
                latency_ms=latency_ms,
            )

            if existing is not None:
                # report_id is unique: replace the old row rather than insert.
                await self.session.delete(existing)
                await self.session.flush()

            self.session.add(triage_result)

            await self._update_report_status(
                report,
                ReportStatus.HUMAN_REVIEW
                if guardrails_result.requires_human_review
                else ReportStatus.TRIAGED,
            )
            await self.session.flush()

            await self._log_audit_event(
                report_id=report.id,
                event_type="triage.completed",
                actor="system",
                details={
                    "triage_result_id": str(triage_result.id),
                    "latency_ms": latency_ms,
                    "total_tokens": usage.total_tokens,
                    "requires_human_review": guardrails_result.requires_human_review,
                    "is_auto_actionable": guardrails_result.is_auto_actionable,
                },
            )

            self._record_metrics(
                latency_ms=latency_ms,
                usage=usage,
                model_used=model_used,
                classification=classification,
                severity=severity,
                guardrails_result=guardrails_result,
            )

            logger.info(
                "Triage completed",
                report_id=report.id,
                category=classification.primary_category.value,
                severity=severity.severity.value,
                action=action.recommended_action.value,
                latency_ms=latency_ms,
                tokens=usage.total_tokens,
            )
            return triage_result, guardrails_result

        except Exception as exc:
            logger.error("Triage failed", report_id=report.id, error=str(exc))

            # Park the report where a human will see it, then record why.
            try:
                await self._update_report_status(report, ReportStatus.HUMAN_REVIEW)
                await self._log_audit_event(
                    report_id=report.id,
                    event_type="triage.failed",
                    actor="system",
                    details={"error": str(exc), "error_type": type(exc).__name__},
                )
            except Exception:
                logger.error("Could not record the triage failure", report_id=report.id)

            TRIAGE_REQUESTS.labels(status="error", category="unknown").inc()
            raise

    # ------------------------------------------------------------------
    def _build_result(
        self,
        *,
        report: Report,
        classification: ClassificationOutput,
        category_confidence: float,
        severity: SeverityOutput,
        severity_confidence: float,
        action: ActionOutput,
        policy_citations: list[PolicySearchResult],
        guardrails_result: GuardrailsResult,
        model_used: str,
        usage: LLMUsage,
        latency_ms: int,
    ) -> TriageResult:
        """Assemble the persisted triage result."""
        return TriageResult(
            report_id=report.id,
            primary_category=classification.primary_category,
            secondary_category=classification.secondary_category,
            category_confidence=category_confidence,
            category_reasoning=classification.reasoning,
            severity=severity.severity,
            severity_confidence=severity_confidence,
            severity_reasoning=severity.reasoning,
            priority_score=severity.priority_score,
            recommended_action=action.recommended_action,
            action_confidence=action.confidence,
            action_justification=action.justification,
            policy_citations=[
                {
                    "chunk_id": str(c.chunk_id),
                    "text": c.text,
                    "similarity_score": c.similarity_score,
                    "policy_name": c.policy_name,
                }
                for c in policy_citations
            ],
            grounding_score=_avg_similarity(policy_citations),
            model_used=model_used,
            total_tokens_used=usage.total_tokens,
            total_latency_ms=latency_ms,
            pipeline_version=settings.PIPELINE_VERSION,
            guardrails_triggered=guardrails_result.guardrails_triggered,
            requires_human_review=guardrails_result.requires_human_review,
            human_review_reason=guardrails_result.human_review_reason,
            is_auto_actionable=guardrails_result.is_auto_actionable,
        )

    @staticmethod
    def _record_metrics(
        *,
        latency_ms: int,
        usage: LLMUsage,
        model_used: str,
        classification: ClassificationOutput,
        severity: SeverityOutput,
        guardrails_result: GuardrailsResult,
    ) -> None:
        """Emit Prometheus metrics for one completed triage."""
        TRIAGE_LATENCY.observe(latency_ms / 1000)
        TRIAGE_TOKENS.labels(model=model_used).inc(usage.total_tokens)
        TRIAGE_REQUESTS.labels(
            status="success", category=classification.primary_category.value
        ).inc()
        REPORTS_BY_CATEGORY.labels(category=classification.primary_category.value).inc()
        REPORTS_BY_SEVERITY.labels(severity=severity.severity.value).inc()
        if guardrails_result.requires_human_review:
            ESCALATIONS.labels(reason=guardrails_result.human_review_reason or "unspecified").inc()


def _avg_similarity(citations: list[PolicySearchResult]) -> float | None:
    """Mean similarity of the retrieved citations, or None when ungrounded."""
    if not citations:
        return None
    return round(sum(c.similarity_score for c in citations) / len(citations), 4)


__all__ = ["TriageOrchestrator"]
