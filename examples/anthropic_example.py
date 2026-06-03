"""
Anthropic Claude example for LLM Cost Optimizer.
"""

import asyncio
import os
from anthropic import Anthropic
from llm_cost_optimizer import LLMTracker


async def main():
    """Main example function."""

    # Initialize the tracker
    tracker = LLMTracker(
        api_url="http://localhost:8000",
        project_name="my-ai-app",
        environment="development",
    )

    # Initialize Anthropic client
    anthropic_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    # Wrap the client
    tracked_client = tracker.wrap(anthropic_client)

    # Make a tracked call
    print("Making a tracked Claude API call...")

    message = tracked_client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[
            {"role": "user", "content": "What is the capital of France?"}
        ],
    )

    print(f"Response: {message.content[0].text}")

    # Close the tracker
    await tracker.close()


if __name__ == "__main__":
    asyncio.run(main())
