"""API routes for statistics and aggregations."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from datetime import datetime, timedelta, timezone

from ..app.database import get_db
from ..models.llm_log import LLMLog

router = APIRouter()


def _utcnow() -> datetime:
    """Naive UTC 'now' to match the naive timestamps stored in the DB."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.get("/stats")
async def get_stats(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Get aggregated statistics for LLM usage.

    Returns:
        - Total cost
        - Total tokens
        - Total calls
        - Average latency
        - Success rate
        - Breakdown by provider and model
    """
    query = db.query(LLMLog)

    # Apply filters
    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Date range filters
    if start_date:
        start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp >= start_dt)
    else:
        # Default to last 30 days
        start_dt = _utcnow() - timedelta(days=30)
        query = query.filter(LLMLog.timestamp >= start_dt)

    if end_date:
        end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp <= end_dt)

    # Get all matching logs
    logs = query.all()

    if not logs:
        return {
            "total_cost": 0.0,
            "total_tokens": 0,
            "total_calls": 0,
            "average_latency_ms": 0.0,
            "success_rate": 0.0,
            "total_errors": 0,
            "by_provider": {},
            "by_model": {},
            "date_range": {
                "start": start_date or start_dt.isoformat(),
                "end": end_date or _utcnow().isoformat(),
            },
        }

    # Calculate aggregated stats
    total_cost = sum(log.cost for log in logs)
    total_tokens = sum(log.total_tokens for log in logs)
    total_calls = len(logs)
    average_latency = sum(log.latency_ms for log in logs) / total_calls
    successful_calls = sum(1 for log in logs if log.status == "success")
    success_rate = (successful_calls / total_calls) * 100 if total_calls > 0 else 0

    # Breakdown by provider
    by_provider = {}
    for log in logs:
        if log.provider not in by_provider:
            by_provider[log.provider] = {
                "calls": 0,
                "cost": 0.0,
                "tokens": 0,
            }
        by_provider[log.provider]["calls"] += 1
        by_provider[log.provider]["cost"] += log.cost
        by_provider[log.provider]["tokens"] += log.total_tokens

    # Breakdown by model
    by_model = {}
    for log in logs:
        if log.model not in by_model:
            by_model[log.model] = {
                "calls": 0,
                "cost": 0.0,
                "tokens": 0,
                "average_latency_ms": 0.0,
            }
        by_model[log.model]["calls"] += 1
        by_model[log.model]["cost"] += log.cost
        by_model[log.model]["tokens"] += log.total_tokens

    # Calculate average latency per model
    for model in by_model:
        model_logs = [log for log in logs if log.model == model]
        by_model[model]["average_latency_ms"] = (
            sum(log.latency_ms for log in model_logs) / len(model_logs)
        )

    return {
        "total_cost": round(total_cost, 4),
        "total_tokens": total_tokens,
        "total_calls": total_calls,
        "average_latency_ms": round(average_latency, 2),
        "success_rate": round(success_rate, 2),
        "total_errors": sum(log.status != "success" for log in logs),
        "by_provider": by_provider,
        "by_model": by_model,
        "date_range": {
            "start": start_date or start_dt.isoformat(),
            "end": end_date or _utcnow().isoformat(),
        },
    }


@router.get("/stats/timeline")
async def get_timeline_stats(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    granularity: str = Query("day", pattern="^(hour|day|week|month)$"),
    db: Session = Depends(get_db),
):
    """
    Get time-series statistics for cost and usage trends.

    Granularity options: hour, day, week, month
    """
    query = db.query(LLMLog)

    # Apply filters
    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Date range
    if start_date:
        start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp >= start_dt)
    else:
        start_dt = _utcnow() - timedelta(days=30)
        query = query.filter(LLMLog.timestamp >= start_dt)

    if end_date:
        end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp <= end_dt)

    # Get logs ordered by timestamp
    logs = query.order_by(LLMLog.timestamp).all()

    # Group by time period
    timeline = {}
    for log in logs:
        # Determine the time bucket based on granularity
        if granularity == "hour":
            bucket = log.timestamp.strftime("%Y-%m-%d %H:00")
        elif granularity == "day":
            bucket = log.timestamp.strftime("%Y-%m-%d")
        elif granularity == "week":
            bucket = log.timestamp.strftime("%Y-W%W")
        else:  # month
            bucket = log.timestamp.strftime("%Y-%m")

        if bucket not in timeline:
            timeline[bucket] = {
                "timestamp": bucket,
                "calls": 0,
                "cost": 0.0,
                "tokens": 0,
                "errors": 0,
            }

        timeline[bucket]["calls"] += 1
        timeline[bucket]["cost"] += log.cost
        timeline[bucket]["tokens"] += log.total_tokens
        if log.status == "error":
            timeline[bucket]["errors"] += 1

    # Convert to list sorted by timestamp
    timeline_list = sorted(timeline.values(), key=lambda x: x["timestamp"])

    return {
        "granularity": granularity,
        "data": timeline_list,
    }


@router.get("/stats/top-expensive")
async def get_top_expensive(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Get the top most expensive LLM calls."""
    query = db.query(LLMLog)

    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)

    # Get most expensive calls
    top_calls = query.order_by(LLMLog.cost.desc()).limit(limit).all()

    return {
        "top_expensive_calls": [
            {
                "call_id": log.call_id,
                "timestamp": log.timestamp.isoformat(),
                "provider": log.provider,
                "model": log.model,
                "cost": log.cost,
                "tokens": log.total_tokens,
                "latency_ms": log.latency_ms,
            }
            for log in top_calls
        ]
    }
