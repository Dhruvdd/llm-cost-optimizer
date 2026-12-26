"""API routes for cost optimization analytics."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta, timezone

from ..app.database import get_db
from ..models.llm_log import LLMLog

# Single source of truth for pricing — reuse the SDK's tables (see api/__init__.py
# which puts the bundled SDK on the path) so the backend and SDK never drift.
from llm_cost_optimizer.utils.pricing import suggest_cheaper_model

router = APIRouter()

# Every figure below is measured over one window, then scaled to 30 days, so
# savings can be compared directly with projected spend.
ANALYSIS_DAYS = 7
MONTH_DAYS = 30


def _utcnow() -> datetime:
    """Naive UTC 'now' to match the naive timestamps stored in the DB."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.get("/analytics/optimization-suggestions")
async def get_optimization_suggestions(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Get cost optimization suggestions based on usage patterns.

    Analyzes the data and suggests:
    - Cheaper model alternatives
    - Inefficient endpoints
    - Cost reduction opportunities
    """
    query = db.query(LLMLog)

    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Look at the recent window
    start_date = _utcnow() - timedelta(days=ANALYSIS_DAYS)
    query = query.filter(LLMLog.timestamp >= start_date)

    logs = query.all()

    if not logs:
        return {
            "suggestions": [],
            "potential_monthly_savings": 0.0,
            "analysis_period_days": ANALYSIS_DAYS,
        }

    # Group by model
    model_usage = {}
    for log in logs:
        key = (log.provider, log.model)
        if key not in model_usage:
            model_usage[key] = {
                "calls": 0,
                "total_cost": 0.0,
                "input_tokens": 0,
                "output_tokens": 0,
            }

        model_usage[key]["calls"] += 1
        model_usage[key]["total_cost"] += log.cost
        model_usage[key]["input_tokens"] += log.input_tokens
        model_usage[key]["output_tokens"] += log.output_tokens

    # Generate suggestions
    suggestions = []
    total_potential_savings = 0.0

    for (provider, model), usage in model_usage.items():
        # Suggest cheaper alternatives
        alternative = suggest_cheaper_model(
            provider, model, usage["input_tokens"], usage["output_tokens"]
        )

        # Compare with what was actually paid, using the real input/output split.
        potential_savings = (
            usage["total_cost"] - alternative["suggested_cost"] if alternative else 0.0
        )
        if potential_savings > 0:
            total_potential_savings += potential_savings

            suggestions.append({
                "type": "model_alternative",
                "current_provider": provider,
                "current_model": model,
                "suggested_model": alternative["suggested_model"],
                "reason": f"Up to {potential_savings / usage['total_cost'] * 100:.0f}% cheaper",
                "current_cost_per_call": round(
                    usage["total_cost"] / usage["calls"], 6
                ),
                "suggested_cost_per_call": round(
                    alternative["suggested_cost"] / usage["calls"], 6
                ),
                "total_calls": usage["calls"],
                "potential_monthly_savings": round(potential_savings * MONTH_DAYS / ANALYSIS_DAYS, 2),
            })

    # Sort by potential savings
    suggestions.sort(key=lambda x: x.get("potential_monthly_savings", 0), reverse=True)

    return {
        "suggestions": suggestions,
        "potential_monthly_savings": round(total_potential_savings * MONTH_DAYS / ANALYSIS_DAYS, 2),
        "analysis_period_days": ANALYSIS_DAYS,
    }


@router.get("/analytics/cost-projection")
async def get_cost_projection(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    """
    Project future costs based on recent usage trends.

    Args:
        days: Number of days to project into the future
    """
    query = db.query(LLMLog)

    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Analyze the recent window
    start_date = _utcnow() - timedelta(days=ANALYSIS_DAYS)
    query = query.filter(LLMLog.timestamp >= start_date)

    logs = query.all()

    if not logs:
        return {
            "daily_average": 0.0,
            "projected_cost": 0.0,
            "projection_days": days,
        }

    # Calculate daily average
    total_cost = sum(log.cost for log in logs)
    daily_average = total_cost / ANALYSIS_DAYS

    # Project future cost
    projected_cost = daily_average * days

    return {
        "daily_average": round(daily_average, 2),
        "projected_cost": round(projected_cost, 2),
        "projection_days": days,
        "based_on_last_days": ANALYSIS_DAYS,
        "warning": "Projection assumes current usage patterns remain constant.",
    }


@router.get("/analytics/inefficient-calls")
async def get_inefficient_calls(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    min_cost: float = Query(0.01),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Identify potentially inefficient LLM calls.

    Flags calls that:
    - Use expensive models for simple tasks
    - Have unusually high token counts
    - Take a long time to complete
    """
    query = db.query(LLMLog)

    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Get recent expensive calls
    start_date = _utcnow() - timedelta(days=ANALYSIS_DAYS)
    query = query.filter(LLMLog.timestamp >= start_date)
    query = query.filter(LLMLog.cost >= min_cost)
    query = query.order_by(LLMLog.cost.desc()).limit(limit)

    logs = query.all()

    inefficient_calls = []
    for log in logs:
        issues = []

        # Check if using expensive model
        if log.provider == "openai" and "gpt-4" in log.model and log.total_tokens < 500:
            issues.append("Using GPT-4 for short prompt - consider gpt-4o-mini")

        if log.provider == "anthropic" and "opus" in log.model and log.total_tokens < 500:
            issues.append("Using Opus for short prompt - consider Haiku")

        # Check for high token usage
        if log.total_tokens > 50000:
            issues.append(f"Very high token usage: {log.total_tokens:,} tokens")

        # Check for slow response
        if log.latency_ms > 30000:  # > 30 seconds
            issues.append(f"Slow response time: {log.latency_ms / 1000:.1f}s")

        if issues:
            inefficient_calls.append({
                "call_id": log.call_id,
                "timestamp": log.timestamp.isoformat(),
                "provider": log.provider,
                "model": log.model,
                "cost": log.cost,
                "tokens": log.total_tokens,
                "latency_ms": log.latency_ms,
                "issues": issues,
            })

    return {
        "inefficient_calls": inefficient_calls,
        "total_found": len(inefficient_calls),
        "analysis_period_days": ANALYSIS_DAYS,
    }
