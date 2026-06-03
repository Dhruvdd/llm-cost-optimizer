# Quick Start Guide

Get LLM Cost Optimizer running in 5 minutes!

## Prerequisites

- Python 3.9+
- Poetry (or pip)
- Docker & Docker Compose (optional, for production)

## Option 1: Local Development (Fastest)

### 1. Install Dependencies

```bash
cd llm-cost-optimizer

# Using Poetry (recommended)
poetry install

# Or using pip
pip install -e sdk/
pip install -r api/requirements.txt  # We'll generate this
```

### 2. Start the Backend API

```bash
# Activate virtual environment
poetry shell

# Run the API
cd api
uvicorn app.main:app --reload
```

The API will start at `http://localhost:8000`

Visit `http://localhost:8000/docs` to see the interactive API documentation.

### 3. Test the SDK

Create a test file `test_tracker.py`:

```python
import asyncio
import os
from openai import OpenAI
from llm_cost_optimizer import LLMTracker

async def main():
    # Initialize tracker
    tracker = LLMTracker(
        api_url="http://localhost:8000",
        project_name="test-project",
        environment="development",
    )

    # Wrap OpenAI client
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    tracked_client = tracker.wrap(client)

    # Make a call (it will be tracked automatically!)
    response = tracked_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "Say hello!"}],
    )

    print(f"Response: {response.choices[0].message.content}")

    # Get stats
    stats = await tracker.get_stats()
    print(f"\nStats: {stats}")

    await tracker.close()

if __name__ == "__main__":
    asyncio.run(main())
```

Run it:

```bash
export OPENAI_API_KEY=your-key-here
python test_tracker.py
```

### 4. Check the Dashboard

Visit these endpoints:
- Stats: `http://localhost:8000/api/v1/stats`
- Logs: `http://localhost:8000/api/v1/logs`
- Optimization suggestions: `http://localhost:8000/api/v1/analytics/optimization-suggestions`

## Option 2: Docker (Production-Ready)

### 1. Start Everything with Docker

```bash
cd llm-cost-optimizer

# Start PostgreSQL + API
docker-compose up -d

# Check logs
docker-compose logs -f api
```

### 2. The API is now running at `http://localhost:8000`

### 3. Test with the SDK

Install just the SDK:

```bash
pip install -e sdk/
```

Use the same test script from Option 1!

## What's Next?

### Integrate into Your App

```python
from llm_cost_optimizer import LLMTracker

# At app startup
tracker = LLMTracker(
    api_url="http://localhost:8000",  # Or your deployed URL
    project_name="my-app",
    environment="production",
)

# Wrap your LLM clients
openai_client = tracker.wrap(OpenAI())
anthropic_client = tracker.wrap(Anthropic())

# Use them normally - tracking happens automatically!
```

### Explore the API

Visit `http://localhost:8000/docs` for:
- Interactive API documentation
- Try out all endpoints
- See request/response schemas

### Key Endpoints

**Logs:**
- `POST /api/v1/logs` - Create log entry (used by SDK)
- `GET /api/v1/logs` - Get logs with filters
- `GET /api/v1/logs/{call_id}` - Get specific log

**Stats:**
- `GET /api/v1/stats` - Get aggregated statistics
- `GET /api/v1/stats/timeline` - Get time-series data
- `GET /api/v1/stats/top-expensive` - Get most expensive calls

**Analytics:**
- `GET /api/v1/analytics/optimization-suggestions` - Get cost-saving suggestions
- `GET /api/v1/analytics/cost-projection` - Project future costs
- `GET /api/v1/analytics/inefficient-calls` - Find inefficient calls

## Common Issues

### Port 8000 already in use
```bash
# Change the port
uvicorn app.main:app --port 8001
```

### Database errors
```bash
# Delete the SQLite database and restart
rm llm_cost_optimizer.db
```

### SDK not found
```bash
# Make sure you're in the right directory
pip install -e sdk/
```

## Next Steps

1. Build the React dashboard (coming soon)
2. Deploy to cloud (AWS, GCP, Heroku)
3. Add authentication
4. Set up alerts for cost thresholds
5. Integrate with your CI/CD pipeline

---

**Need help?** Open an issue on GitHub!
