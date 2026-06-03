"""LLM Log database model."""

from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, JSON
from ..app.database import Base


def _utcnow() -> datetime:
    """Naive UTC timestamp (DB columns are timezone-naive)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class LLMLog(Base):
    """Model for storing LLM API call logs."""

    __tablename__ = "llm_logs"

    # Primary key
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # Call identification
    call_id = Column(String(36), unique=True, index=True, nullable=False)
    timestamp = Column(DateTime, default=_utcnow, index=True, nullable=False)

    # Project information
    project_name = Column(String(100), index=True, nullable=False)
    environment = Column(String(50), index=True, nullable=False)

    # LLM details
    provider = Column(String(50), index=True, nullable=False)  # openai, anthropic, etc.
    model = Column(String(100), index=True, nullable=False)

    # Token usage
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)

    # Cost and performance
    cost = Column(Float, nullable=False, default=0.0)
    latency_ms = Column(Float, nullable=False)

    # Status
    status = Column(String(20), index=True, nullable=False)  # success, error
    error_message = Column(Text, nullable=True)

    # Additional metadata (stored as JSON)
    extra_metadata = Column("metadata", JSON, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    def __repr__(self):
        return (
            f"<LLMLog(id={self.id}, provider={self.provider}, model={self.model}, "
            f"cost={self.cost}, status={self.status})>"
        )

    def to_dict(self):
        """Convert model to dictionary."""
        return {
            "id": self.id,
            "call_id": self.call_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "project_name": self.project_name,
            "environment": self.environment,
            "provider": self.provider,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cost": self.cost,
            "latency_ms": self.latency_ms,
            "status": self.status,
            "error_message": self.error_message,
            "metadata": self.extra_metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
