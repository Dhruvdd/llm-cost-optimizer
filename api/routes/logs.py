"""API routes for logging LLM calls."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

from ..app.database import get_db
from ..models.llm_log import LLMLog

router = APIRouter()


# Pydantic models for request/response
class LLMLogCreate(BaseModel):
    """Schema for creating an LLM log entry."""

    call_id: str = Field(..., description="Unique call identifier")
    timestamp: str = Field(..., description="ISO format timestamp")
    project_name: str = Field(..., description="Project name")
    environment: str = Field(..., description="Environment (dev, staging, prod)")
    provider: str = Field(..., description="LLM provider (openai, anthropic, etc.)")
    model: str = Field(..., description="Model name")
    input_tokens: int = Field(..., ge=0, description="Number of input tokens")
    output_tokens: int = Field(..., ge=0, description="Number of output tokens")
    total_tokens: int = Field(..., ge=0, description="Total tokens")
    cost: float = Field(..., ge=0, description="Cost in USD")
    latency_ms: float = Field(..., ge=0, description="Latency in milliseconds")
    status: str = Field(..., description="Call status (success, error)")
    error_message: Optional[str] = Field(None, description="Error message if failed")
    metadata: Optional[dict] = Field(None, description="Additional metadata")


class LLMLogResponse(BaseModel):
    """Schema for LLM log response."""

    id: int
    call_id: str
    timestamp: str
    project_name: str
    environment: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost: float
    latency_ms: float
    status: str
    error_message: Optional[str]
    metadata: Optional[dict]
    created_at: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/logs", status_code=201, response_model=dict)
async def create_log(log: LLMLogCreate, db: Session = Depends(get_db)):
    """
    Create a new LLM log entry.

    This endpoint receives tracking data from the SDK.
    """
    try:
        # Parse timestamp
        timestamp = datetime.fromisoformat(log.timestamp.replace("Z", "+00:00"))

        # Create log entry
        db_log = LLMLog(
            call_id=log.call_id,
            timestamp=timestamp,
            project_name=log.project_name,
            environment=log.environment,
            provider=log.provider,
            model=log.model,
            input_tokens=log.input_tokens,
            output_tokens=log.output_tokens,
            total_tokens=log.total_tokens,
            cost=log.cost,
            latency_ms=log.latency_ms,
            status=log.status,
            error_message=log.error_message,
            extra_metadata=log.metadata,
        )

        db.add(db_log)
        db.commit()
        db.refresh(db_log)

        return {
            "status": "success",
            "message": "Log entry created",
            "log_id": db_log.id,
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create log: {str(e)}")


@router.get("/logs", response_model=List[LLMLogResponse])
async def get_logs(
    project_name: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    provider: Optional[str] = Query(None),
    model: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Get LLM logs with optional filtering.

    Supports filtering by project, environment, provider, model, status, and date range.
    """
    query = db.query(LLMLog)

    # Apply filters
    if project_name:
        query = query.filter(LLMLog.project_name == project_name)
    if environment:
        query = query.filter(LLMLog.environment == environment)
    if provider:
        query = query.filter(LLMLog.provider == provider)
    if model:
        query = query.filter(LLMLog.model == model)
    if status:
        query = query.filter(LLMLog.status == status)

    # Date range filters
    if start_date:
        start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp >= start_dt)
    if end_date:
        end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        query = query.filter(LLMLog.timestamp <= end_dt)

    # Order by timestamp (most recent first)
    query = query.order_by(LLMLog.timestamp.desc())

    # Pagination
    logs = query.offset(offset).limit(limit).all()

    # Convert to response format
    return [
        LLMLogResponse(
            id=log.id,
            call_id=log.call_id,
            timestamp=log.timestamp.isoformat(),
            project_name=log.project_name,
            environment=log.environment,
            provider=log.provider,
            model=log.model,
            input_tokens=log.input_tokens,
            output_tokens=log.output_tokens,
            total_tokens=log.total_tokens,
            cost=log.cost,
            latency_ms=log.latency_ms,
            status=log.status,
            error_message=log.error_message,
            metadata=log.extra_metadata,
            created_at=log.created_at.isoformat(),
        )
        for log in logs
    ]


@router.get("/logs/{call_id}", response_model=LLMLogResponse)
async def get_log_by_id(call_id: str, db: Session = Depends(get_db)):
    """Get a specific log by call ID."""
    log = db.query(LLMLog).filter(LLMLog.call_id == call_id).first()

    if not log:
        raise HTTPException(status_code=404, detail="Log not found")

    return LLMLogResponse(
        id=log.id,
        call_id=log.call_id,
        timestamp=log.timestamp.isoformat(),
        project_name=log.project_name,
        environment=log.environment,
        provider=log.provider,
        model=log.model,
        input_tokens=log.input_tokens,
        output_tokens=log.output_tokens,
        total_tokens=log.total_tokens,
        cost=log.cost,
        latency_ms=log.latency_ms,
        status=log.status,
        error_message=log.error_message,
        metadata=log.extra_metadata,
        created_at=log.created_at.isoformat(),
    )
