"""Token counting utilities for different LLM providers."""

from typing import List, Dict, Any, Optional
import tiktoken


def count_tokens(
    text: str,
    model: str = "gpt-4",
) -> int:
    """
    Count tokens in a text string.

    Args:
        text: The text to count tokens for
        model: The model name (for encoding selection)

    Returns:
        Number of tokens
    """
    try:
        # Try to get the encoding for the specific model
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        # Fall back to cl100k_base encoding (used by gpt-4, gpt-3.5-turbo)
        encoding = tiktoken.get_encoding("cl100k_base")

    return len(encoding.encode(text))


def count_message_tokens(
    messages: List[Dict[str, str]],
    model: str = "gpt-4",
) -> int:
    """
    Count tokens in a list of messages (OpenAI format).

    Args:
        messages: List of message dictionaries
        model: The model name

    Returns:
        Number of tokens
    """
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")

    num_tokens = 0

    # Token counting logic based on OpenAI's cookbook
    # https://github.com/openai/openai-cookbook/blob/main/examples/How_to_count_tokens_with_tiktoken.ipynb
    tokens_per_message = 3  # every message follows <|start|>{role/name}\n{content}<|end|>\n
    tokens_per_name = 1  # if there's a name, the role is omitted

    for message in messages:
        num_tokens += tokens_per_message
        for key, value in message.items():
            num_tokens += len(encoding.encode(str(value)))
            if key == "name":
                num_tokens += tokens_per_name

    num_tokens += 3  # every reply is primed with <|start|>assistant<|message|>

    return num_tokens


def estimate_anthropic_tokens(text: str) -> int:
    """
    Estimate tokens for Anthropic models.
    Anthropic uses ~4 chars per token as a rough estimate.

    Args:
        text: The text to estimate tokens for

    Returns:
        Estimated number of tokens
    """
    return len(text) // 4
