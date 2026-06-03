"""
Basic usage example for LLM Cost Optimizer.

This example shows how to wrap an OpenAI client and track usage.
"""

import asyncio
import os
from openai import OpenAI
from llm_cost_optimizer import LLMTracker


async def main():
    """Main example function."""

    # Initialize the tracker
    tracker = LLMTracker(
        api_url="http://localhost:8000",  # Your tracking backend URL
        project_name="my-ai-app",
        environment="development",
    )

    # Initialize OpenAI client
    openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    # Wrap the client to enable tracking
    tracked_client = tracker.wrap(openai_client)

    # Use it just like you normally would!
    print("Making a tracked LLM call...")

    response = tracked_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "What is the capital of France?"},
        ],
        temperature=0.7,
        max_tokens=100,
    )

    print(f"Response: {response.choices[0].message.content}")

    # Get usage statistics
    print("\nFetching usage statistics...")
    stats = await tracker.get_stats()
    print(f"Stats: {stats}")

    # Close the tracker
    await tracker.close()


if __name__ == "__main__":
    asyncio.run(main())
