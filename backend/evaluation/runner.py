"""Evaluation runner for the triage pipeline.

Runs the full pipeline against labeled test cases and computes metrics.
"""

import asyncio
import json
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.enums import AbuseCategory, SeverityLevel, RecommendedAction
from app.schemas.report import ReportCreate
from app.services.report_service import ReportService
from app.services.triage_service import TriageService
from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class EvaluationResult:
    """Result of evaluating a single test case."""
    test_id: str
    expected_category: str
    predicted_category: str
    category_correct: bool
    expected_severity: str
    predicted_severity: str
    severity_correct: bool
    expected_action: str
    predicted_action: str
    action_correct: bool
    confidence: float
    latency_ms: int
    tokens_used: int
    notes: str


class EvaluationRunner:
    """Runner for evaluation against labeled dataset."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.report_service = ReportService(session)
        self.triage_service = TriageService(session)
    
    async def run_evaluation(
        self,
        test_cases: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Run evaluation against test cases.
        
        Args:
            test_cases: List of labeled test cases
            
        Returns:
            Dictionary with metrics and results
        """
        results: List[EvaluationResult] = []
        
        logger.info(f"Starting evaluation on {len(test_cases)} test cases")
        
        for i, test_case in enumerate(test_cases):
            logger.info(f"Evaluating case {i+1}/{len(test_cases)}: {test_case['id']}")
            
            try:
                result = await self._evaluate_single(test_case)
                results.append(result)
            except Exception as e:
                logger.error(f"Failed to evaluate {test_case['id']}: {e}")
                # Add failed result
                results.append(EvaluationResult(
                    test_id=test_case['id'],
                    expected_category=test_case.get('expected_category', ''),
                    predicted_category='ERROR',
                    category_correct=False,
                    expected_severity=test_case.get('expected_severity', ''),
                    predicted_severity='ERROR',
                    severity_correct=False,
                    expected_action=test_case.get('expected_action', ''),
                    predicted_action='ERROR',
                    action_correct=False,
                    confidence=0.0,
                    latency_ms=0,
                    tokens_used=0,
                    notes=f"Error: {e}",
                ))
        
        # Compute metrics
        metrics = self._compute_metrics(results)
        
        return {
            "total_cases": len(results),
            "metrics": metrics,
            "results": [
                {
                    "test_id": r.test_id,
                    "expected_category": r.expected_category,
                    "predicted_category": r.predicted_category,
                    "category_correct": r.category_correct,
                    "expected_severity": r.expected_severity,
                    "predicted_severity": r.predicted_severity,
                    "severity_correct": r.severity_correct,
                    "expected_action": r.expected_action,
                    "predicted_action": r.predicted_action,
                    "action_correct": r.action_correct,
                    "confidence": r.confidence,
                    "latency_ms": r.latency_ms,
                    "tokens_used": r.tokens_used,
                    "notes": r.notes,
                }
                for r in results
            ],
        }
    
    async def _evaluate_single(self, test_case: Dict[str, Any]) -> EvaluationResult:
        """Evaluate a single test case."""
        # Create report
        from app.models.enums import ReportSource
        
        report_data = ReportCreate(
            reporter_user_id=f"eval_reporter_{test_case['id']}",
            reported_user_id=f"eval_target_{test_case['id']}",
            reported_content_id=f"eval_content_{test_case['id']}",
            reported_content_type=test_case.get('content_type', 'post'),
            report_text=test_case['report_text'],
            reported_content_text=test_case.get('content_text'),
            report_source=ReportSource.USER,
        )
        
        report = await self.report_service.create_report(report_data)
        
        # Run triage
        triage_result = await self.triage_service.triage_report(report.id)
        
        # Check correctness
        expected_category = test_case.get('expected_category', '')
        predicted_category = triage_result.primary_category.value
        category_correct = expected_category == predicted_category
        
        expected_severity = test_case.get('expected_severity', '')
        predicted_severity = triage_result.severity.value
        severity_correct = expected_severity == predicted_severity
        
        expected_action = test_case.get('expected_action', '')
        predicted_action = triage_result.recommended_action.value
        action_correct = expected_action == predicted_action
        
        return EvaluationResult(
            test_id=test_case['id'],
            expected_category=expected_category,
            predicted_category=predicted_category,
            category_correct=category_correct,
            expected_severity=expected_severity,
            predicted_severity=predicted_severity,
            severity_correct=severity_correct,
            expected_action=expected_action,
            predicted_action=predicted_action,
            action_correct=action_correct,
            confidence=triage_result.category_confidence,
            latency_ms=triage_result.total_latency_ms,
            tokens_used=triage_result.total_tokens_used,
            notes=test_case.get('notes', ''),
        )
    
    def _compute_metrics(self, results: List[EvaluationResult]) -> Dict[str, Any]:
        """Compute aggregate metrics from results."""
        if not results:
            return {}
        
        total = len(results)
        
        # Category accuracy
        category_correct = sum(1 for r in results if r.category_correct)
        category_accuracy = category_correct / total if total > 0 else 0
        
        # Severity accuracy
        severity_correct = sum(1 for r in results if r.severity_correct)
        severity_accuracy = severity_correct / total if total > 0 else 0
        
        # Action accuracy
        action_correct = sum(1 for r in results if r.action_correct)
        action_accuracy = action_correct / total if total > 0 else 0
        
        # Overall accuracy (all three correct)
        all_correct = sum(1 for r in results if r.category_correct and r.severity_correct and r.action_correct)
        overall_accuracy = all_correct / total if total > 0 else 0
        
        # Latency stats
        latencies = [r.latency_ms for r in results]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        max_latency = max(latencies) if latencies else 0
        min_latency = min(latencies) if latencies else 0
        
        # Token usage
        tokens = [r.tokens_used for r in results]
        avg_tokens = sum(tokens) / len(tokens) if tokens else 0
        total_tokens = sum(tokens)
        
        # Confidence stats
        confidences = [r.confidence for r in results]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        # Per-category metrics
        category_metrics: Dict[str, Dict[str, Any]] = {}
        for r in results:
            cat = r.expected_category
            if cat not in category_metrics:
                category_metrics[cat] = {"total": 0, "correct": 0}
            category_metrics[cat]["total"] += 1
            if r.category_correct:
                category_metrics[cat]["correct"] += 1
        
        for cat in category_metrics:
            cat_total = category_metrics[cat]["total"]
            cat_correct = category_metrics[cat]["correct"]
            category_metrics[cat]["accuracy"] = cat_correct / cat_total if cat_total > 0 else 0
        
        return {
            "overall": {
                "accuracy": round(overall_accuracy, 3),
                "category_accuracy": round(category_accuracy, 3),
                "severity_accuracy": round(severity_accuracy, 3),
                "action_accuracy": round(action_accuracy, 3),
            },
            "latency": {
                "avg_ms": round(avg_latency, 1),
                "min_ms": min_latency,
                "max_ms": max_latency,
            },
            "tokens": {
                "avg_per_report": round(avg_tokens, 1),
                "total": total_tokens,
            },
            "confidence": {
                "avg": round(avg_confidence, 3),
            },
            "per_category": category_metrics,
        }


async def main():
    """Main entry point for evaluation."""
    # Load test cases
    fixtures_dir = Path(__file__).parent.parent / "tests" / "fixtures"
    sample_reports = fixtures_dir / "sample_reports.json"
    
    with open(sample_reports, "r") as f:
        test_cases = json.load(f)
    
    # Create database session
    engine = create_async_engine(settings.async_database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        runner = EvaluationRunner(session)
        results = await runner.run_evaluation(test_cases)
        
        # Print results
        print("\n" + "=" * 70)
        print("EVALUATION RESULTS")
        print("=" * 70)
        
        print(f"\nTotal cases: {results['total_cases']}")
        
        print("\n--- Overall Metrics ---")
        for metric, value in results['metrics']['overall'].items():
            print(f"  {metric}: {value:.1%}")
        
        print("\n--- Latency ---")
        for metric, value in results['metrics']['latency'].items():
            print(f"  {metric}: {value}")
        
        print("\n--- Token Usage ---")
        for metric, value in results['metrics']['tokens'].items():
            print(f"  {metric}: {value}")
        
        print("\n--- Per-Category Accuracy ---")
        for cat, metrics in results['metrics']['per_category'].items():
            acc = metrics['accuracy']
            print(f"  {cat}: {acc:.1%} ({metrics['correct']}/{metrics['total']})")
        
        # Save results
        output_path = Path(__file__).parent / "results.json"
        with open(output_path, "w") as f:
            json.dump(results, f, indent=2)
        
        print(f"\nResults saved to: {output_path}")
    
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
