"""Tests for wrapped clients: what the app sees, and what reaches the backend.

The LLM clients are small fakes shaped like the real ones, so no API keys are
needed. The backend is a real local HTTP server that records what it receives.
"""

import asyncio
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace as NS

import pytest

from llm_cost_optimizer import LLMTracker

SDK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sdk")
HELLO = [{"role": "user", "content": "Hello there"}]
BLOCKS = [{"role": "user", "content": [{"type": "text", "text": "Hello there"}]}]


@pytest.fixture()
def backend():
    logs = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            logs.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(201)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield NS(url=f"http://127.0.0.1:{server.server_port}", logs=logs)
    server.shutdown()
    server.server_close()


@pytest.fixture()
def tracker(backend):
    return LLMTracker(project_name="t", api_url=backend.url)


class FakeStream:
    def __init__(self, events):
        self._events = iter(events)
        self.closed = False

    def __next__(self):
        event = next(self._events)
        if isinstance(event, Exception):
            raise event
        return event

    async def __anext__(self):
        try:
            return self.__next__()
        except StopIteration:
            raise StopAsyncIteration

    def close(self):
        self.closed = True


class AsyncFakeStream(FakeStream):
    async def close(self):
        self.closed = True


def make_client(name, result, is_async=False, base_url="https://api.openai.com/v1/"):
    """A fake OpenAI or Anthropic client whose create() returns or raises ``result``."""
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        if isinstance(result, Exception):
            raise result
        return result

    async def create_async(**kwargs):
        return create(**kwargs)

    endpoint = NS(create=create_async if is_async else create)
    client = type(name, (), {})()
    client.base_url, client.seen = base_url, seen
    client.chat, client.messages = NS(completions=endpoint), endpoint
    return client


def openai_response():
    return NS(usage=NS(prompt_tokens=1000, completion_tokens=500))


def openai_chunks():
    return [
        NS(choices=[NS(delta=NS(content="hi"))], usage=None),
        NS(choices=[], usage=NS(prompt_tokens=1000, completion_tokens=500)),
    ]


def anthropic_events():
    return [
        NS(type="message_start", message=NS(usage=NS(input_tokens=1000, output_tokens=1))),
        NS(type="content_block_delta", delta=NS(text="x" * 400)),
        NS(type="message_delta", usage=NS(output_tokens=500)),
        NS(type="message_stop"),
    ]


def only_log(tracker, backend):
    assert tracker.flush()
    assert len(backend.logs) == 1
    return backend.logs[0]


def assert_exact(log, cost):
    assert (log["input_tokens"], log["output_tokens"], log["status"]) == (1000, 500, "success")
    assert log["cost"] == pytest.approx(cost)
    assert "tokens_estimated" not in log["metadata"]


# --- Background sending -------------------------------------------------------


def test_call_is_logged_when_the_script_ends_right_away(backend):
    script = (
        "from types import SimpleNamespace as NS\n"
        "from llm_cost_optimizer import LLMTracker\n"
        "class OpenAI:\n"
        "    chat = NS(completions=NS(create=lambda **k: NS(usage=NS(prompt_tokens=1, completion_tokens=2))))\n"
        f"client = LLMTracker(api_url={backend.url!r}).wrap(OpenAI())\n"
        "client.chat.completions.create(model='gpt-4o', messages=[])\n"
    )
    subprocess.run(
        [sys.executable, "-c", script], check=True, timeout=30, env={**os.environ, "PYTHONPATH": SDK}
    )
    assert len(backend.logs) == 1


def test_many_calls_are_all_logged_without_errors(tracker, backend, caplog):
    client = tracker.wrap(make_client("OpenAI", openai_response()))
    for _ in range(20):
        client.chat.completions.create(model="gpt-4o", messages=HELLO)
    assert tracker.flush()
    assert len(backend.logs) == 20
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_backend_down_does_not_break_the_app():
    tracker = LLMTracker(api_url="http://127.0.0.1:1")
    response = openai_response()
    client = tracker.wrap(make_client("OpenAI", response))
    assert client.chat.completions.create(model="gpt-4o", messages=HELLO) is response
    assert tracker.flush()


# --- Plain and async calls ----------------------------------------------------


def test_provider_errors_are_logged_and_reach_the_app(tracker, backend):
    client = tracker.wrap(make_client("OpenAI", ValueError("rate limited")))
    with pytest.raises(ValueError, match="rate limited"):
        client.chat.completions.create(model="gpt-4o", messages=HELLO)
    log = only_log(tracker, backend)
    assert (log["status"], log["error_message"]) == ("error", "rate limited")


def test_async_client_logs_real_usage(tracker, backend):
    response = openai_response()
    client = tracker.wrap(make_client("AsyncOpenAI", response, is_async=True))
    assert asyncio.run(client.chat.completions.create(model="gpt-4o", messages=HELLO)) is response
    assert_exact(only_log(tracker, backend), 0.0075)


# --- Streaming ----------------------------------------------------------------


def test_openai_stream_logs_real_usage_and_hides_the_extra_chunk(tracker, backend):
    fake = make_client("OpenAI", FakeStream(openai_chunks()))
    stream = tracker.wrap(fake).chat.completions.create(model="gpt-4o", messages=HELLO, stream=True)
    assert [chunk.choices[0].delta.content for chunk in stream] == ["hi"]
    assert fake.seen["stream_options"] == {"include_usage": True}
    assert_exact(only_log(tracker, backend), 0.0075)


def test_usage_chunk_is_kept_if_the_app_asked_for_it(tracker):
    client = tracker.wrap(make_client("OpenAI", FakeStream(openai_chunks())))
    stream = client.chat.completions.create(
        model="gpt-4o", messages=HELLO, stream=True, stream_options={"include_usage": True}
    )
    assert len(list(stream)) == 2


def test_other_openai_compatible_servers_get_an_unchanged_request(tracker, backend, monkeypatch):
    def offline(text, model):
        raise OSError("tiktoken could not download its vocabulary")

    monkeypatch.setattr("llm_cost_optimizer.providers.openai_provider.count_tokens", offline)
    fake = make_client("OpenAI", FakeStream(openai_chunks()[:1]), base_url="http://localhost:1/v1")
    list(tracker.wrap(fake).chat.completions.create(model="gpt-4o", messages=HELLO, stream=True))
    assert "stream_options" not in fake.seen
    log = only_log(tracker, backend)
    assert log["input_tokens"] == len("Hello there") // 4
    assert log["metadata"]["tokens_estimated"] is True


@pytest.mark.parametrize("messages", [HELLO, BLOCKS])
def test_anthropic_stream_logs_real_usage(tracker, backend, messages):
    # BLOCKS is a regression test: it used to raise TypeError inside the user's app.
    client = tracker.wrap(make_client("Anthropic", FakeStream(anthropic_events())))
    stream = client.messages.create(model="claude-sonnet-5-6", messages=messages, stream=True)
    assert len(list(stream)) == 4
    assert_exact(only_log(tracker, backend), 0.007)


def test_async_stream_logs_real_usage(tracker, backend):
    fake = make_client("AsyncAnthropic", AsyncFakeStream(anthropic_events()), is_async=True)
    client = tracker.wrap(fake)

    async def run():
        stream = await client.messages.create(model="claude-sonnet-5-6", messages=HELLO, stream=True)
        return [event async for event in stream]

    assert len(asyncio.run(run())) == 4
    assert_exact(only_log(tracker, backend), 0.007)


def test_stream_closed_early_estimates_output(tracker, backend):
    source = FakeStream(anthropic_events())
    client = tracker.wrap(make_client("Anthropic", source))
    with client.messages.create(model="claude-sonnet-5-6", messages=HELLO, stream=True) as stream:
        next(stream)
        next(stream)
    assert source.closed
    log = only_log(tracker, backend)
    assert (log["input_tokens"], log["output_tokens"]) == (1000, 100)  # 400 characters / 4
    assert log["metadata"]["tokens_estimated"] is True


def test_error_in_the_middle_of_a_stream_is_logged_once(tracker, backend):
    events = [anthropic_events()[0], RuntimeError("overloaded")]
    client = tracker.wrap(make_client("Anthropic", FakeStream(events)))
    with pytest.raises(RuntimeError, match="overloaded"):
        list(client.messages.create(model="claude-sonnet-5-6", messages=HELLO, stream=True))
    assert only_log(tracker, backend)["status"] == "error"


def test_anthropic_stream_helper_is_tracked(tracker, backend):
    snapshot = NS(
        usage=NS(input_tokens=1000, output_tokens=500), content=[NS(text="hi")], stop_reason="end_turn"
    )

    class Manager:
        def __enter__(self):
            return NS(current_message_snapshot=snapshot)

        def __exit__(self, *exc_info):
            return None

    fake = make_client("Anthropic", None)
    fake.messages.stream = lambda **kwargs: Manager()
    with tracker.wrap(fake).messages.stream(model="claude-sonnet-5-6", messages=HELLO):
        pass
    assert_exact(only_log(tracker, backend), 0.007)
