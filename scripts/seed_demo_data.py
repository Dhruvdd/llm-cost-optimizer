"""Seed the database with realistic demo data.

Generates a few weeks of LLM call logs across several projects, providers, and
models so the dashboard and analytics endpoints have something meaningful to
show. Costs are computed with the real pricing tables from the SDK.

Usage:
    python -m scripts.seed_demo_data          # wipe + seed 400 calls
    python -m scripts.seed_demo_data --count 800 --append
    llm-optimizer seed                         # same thing via the CLI
"""

import argparse
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone

# Make the bundled SDK + backend importable when run from the repo root.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sdk"))

from api.app.database import SessionLocal, engine, Base  # noqa: E402
from api.models.llm_log import LLMLog  # noqa: E402
from llm_cost_optimizer.utils.pricing import calculate_cost  # noqa: E402

# (provider, model, weight, avg_input, avg_output, base_latency_ms)
WORKLOADS = [
    ("openai", "gpt-4o-mini", 36, 1800, 800, 600),
    ("openai", "gpt-4o", 18, 4200, 1600, 1100),
    ("openai", "gpt-4", 6, 3500, 1200, 1500),          # pricey legacy model — suggestions will flag it
    ("openai", "gpt-3.5-turbo", 10, 2000, 900, 500),
    ("anthropic", "claude-haiku-4-5", 14, 1900, 850, 550),
    ("anthropic", "claude-sonnet-4-6", 14, 5000, 2000, 1200),
    ("anthropic", "claude-opus-4-6", 2, 2500, 900, 1600),  # most expensive — suggestions will flag it
]

PROJECTS = [
    ("support-agent", "production"),
    ("checkout-assistant", "production"),
    ("internal-tools", "staging"),
    ("playground", "development"),
]


def _weighted_choice(rng: random.Random):
    """Pick a workload weighted by its share, returning (provider, model, in, out, latency)."""
    r = rng.uniform(0, sum(w[2] for w in WORKLOADS))
    upto = 0.0
    for provider, model, weight, avg_in, avg_out, lat in WORKLOADS:
        upto += weight
        if r <= upto:
            return provider, model, avg_in, avg_out, lat
    provider, model, _, avg_in, avg_out, lat = WORKLOADS[0]
    return provider, model, avg_in, avg_out, lat


def seed(count: int = 800, fresh: bool = True, days: int = 14, seed_value: int = 42) -> int:
    """Create ``count`` demo log rows spread over the last ``days`` days."""
    Base.metadata.create_all(bind=engine)
    rng = random.Random(seed_value)
    db = SessionLocal()
    try:
        if fresh:
            deleted = db.query(LLMLog).delete()
            db.commit()
            if deleted:
                print(f"Cleared {deleted} existing rows.")

        now = datetime.now(timezone.utc)
        rows = []
        for _ in range(count):
            provider, model, avg_in, avg_out, base_lat = _weighted_choice(rng)
            project, environment = rng.choice(PROJECTS)

            input_tokens = max(1, int(rng.gauss(avg_in, avg_in * 0.4)))
            output_tokens = max(0, int(rng.gauss(avg_out, avg_out * 0.5)))
            latency_ms = round(max(80, rng.gauss(base_lat, base_lat * 0.35)), 1)

            # Recent days are busier; skew timestamps toward "now".
            age_days = days * (rng.random() ** 1.6)
            ts = now - timedelta(days=age_days, seconds=rng.randint(0, 86400))

            is_error = rng.random() < 0.03
            if is_error:
                status, err = "error", rng.choice([
                    "RateLimitError: 429 Too Many Requests",
                    "APITimeoutError: request timed out",
                    "APIConnectionError: connection reset",
                ])
                cost, in_tok, out_tok = 0.0, 0, 0
            else:
                status, err = "success", None
                in_tok, out_tok = input_tokens, output_tokens
                cost = round(calculate_cost(provider, model, in_tok, out_tok), 6)

            rows.append(LLMLog(
                call_id=str(uuid.uuid4()),
                timestamp=ts,
                project_name=project,
                environment=environment,
                provider=provider,
                model=model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=in_tok + out_tok,
                cost=cost,
                latency_ms=latency_ms,
                status=status,
                error_message=err,
                extra_metadata={"temperature": round(rng.uniform(0, 1), 2)},
            ))

        db.add_all(rows)
        db.commit()
        total_cost = sum(r.cost for r in rows)
        print(f"Seeded {len(rows)} demo calls across {len(PROJECTS)} projects "
              f"(total tracked spend: ${total_cost:,.2f}).")
        print("Start the server and open http://localhost:8000 to view the dashboard.")
        return len(rows)
    finally:
        db.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Seed demo data for LLM Cost Optimizer.")
    parser.add_argument("--count", type=int, default=800)
    parser.add_argument("--append", action="store_true", help="Keep existing rows")
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args(argv)
    seed(count=args.count, fresh=not args.append, days=args.days)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
