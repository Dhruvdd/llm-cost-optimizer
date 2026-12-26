"""End-to-end tests for the FastAPI backend using an isolated SQLite DB."""

import uuid
from datetime import datetime, timezone


def _sample_log(**overrides):
    log = {
        "call_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "project_name": "test-project",
        "environment": "test",
        "provider": "openai",
        "model": "gpt-4o",
        "input_tokens": 1000,
        "output_tokens": 500,
        "total_tokens": 1500,
        "cost": 0.0125,
        "latency_ms": 850.0,
        "status": "success",
        "error_message": None,
        "metadata": {"endpoint": "/chat"},
    }
    log.update(overrides)
    return log


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_dashboard_served_at_root(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "LLM Cost Optimizer" in r.text


def test_create_and_fetch_log(client):
    log = _sample_log()
    r = client.post("/api/v1/logs", json=log)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "success"

    r = client.get(f"/api/v1/logs/{log['call_id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "gpt-4o"
    assert body["total_tokens"] == 1500


def test_stats_aggregate(client):
    # Two more calls so aggregation has something to add up.
    client.post("/api/v1/logs", json=_sample_log(cost=0.02, model="gpt-4o-mini"))
    client.post("/api/v1/logs", json=_sample_log(cost=0.03, provider="anthropic",
                                                  model="claude-sonnet-4-6"))
    r = client.get("/api/v1/stats", params={"project_name": "test-project"})
    assert r.status_code == 200
    stats = r.json()
    assert stats["total_calls"] >= 3
    assert stats["total_cost"] > 0
    assert "openai" in stats["by_provider"]


def test_optimization_suggestions(client):
    # An expensive gpt-4 call on short prompts should yield a suggestion.
    client.post("/api/v1/logs", json=_sample_log(
        model="gpt-4", input_tokens=200, output_tokens=100, total_tokens=300, cost=0.012))
    r = client.get("/api/v1/analytics/optimization-suggestions",
                   params={"project_name": "test-project"})
    assert r.status_code == 200
    assert "suggestions" in r.json()


def test_log_validation_rejects_negative_tokens(client):
    r = client.post("/api/v1/logs", json=_sample_log(input_tokens=-5))
    assert r.status_code == 422


def test_stats_counts_errors(client):
    for status in ("success", "error", "error"):
        client.post("/api/v1/logs", json=_sample_log(project_name="errors", status=status))
    stats = client.get("/api/v1/stats", params={"project_name": "errors"}).json()
    assert stats["total_errors"] == 2
    assert stats["success_rate"] == 33.33


def test_savings_use_real_tokens_and_match_the_projection_window(client):
    # Input-heavy call: 10,000 in / 100 out on gpt-4 costs $0.306 and would cost
    # $0.021 on gpt-6.2-sol. The old code split tokens 50/50 and overstated this.
    client.post("/api/v1/logs", json=_sample_log(
        project_name="savings", model="gpt-4", input_tokens=10_000,
        output_tokens=100, total_tokens=10_100, cost=0.306))
    params = {"project_name": "savings"}
    data = client.get("/api/v1/analytics/optimization-suggestions", params=params).json()
    projection = client.get("/api/v1/analytics/cost-projection", params=params).json()
    assert data["suggestions"][0]["suggested_model"] == "gpt-6.2-sol"
    assert data["potential_monthly_savings"] == round((0.306 - 0.021) * 30 / 7, 2)
    assert data["potential_monthly_savings"] < projection["projected_cost"]
