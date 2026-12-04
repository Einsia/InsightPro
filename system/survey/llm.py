"""Chat client for the batch survey steps (cards, evidence, stance judging).

Everything here runs on the Claude CLI. It used to run on the DeepSeek relay in
~/.autokey (line 1) because these steps are mechanical and the relay was far
cheaper, but the relay's inference backends went away with the cluster node they
ran on: on 2026-09-19 every one of its ten models returned HTTP 500 while
/models still listed them normally. The CLI keeps working, so it is now the
transport.

``relay=True`` still tries the relay first for a caller that wants the cheap path
back; it is off by default and nothing depends on it.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Which Claude model the batch steps use. These steps are extraction and
# classification rather than judgement calls, so the cheap end of the CLI; the
# calls that need judgement (threads, insight induction, aggregation) go through
# claude_cli directly with opus.
DEFAULT_MODEL = "sonnet"
_UA = "Mozilla/5.0 (X11; Linux x86_64) ideax-survey/0.1"


def _relay_credentials() -> tuple[str, str]:
    for line in Path.home().joinpath(".autokey").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] == "deepseek":
            return fields[1].rstrip("/"), fields[2]
    raise RuntimeError("no deepseek line in ~/.autokey")


def _via_claude_cli(messages: list[dict], *, model: str, json_mode: bool,
                    timeout: int = 900) -> tuple[str, dict]:
    """The transport: one Claude CLI call per chat completion."""
    from claude_cli import call  # local import: claude_cli does not import this module
    system = "\n\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")
    user = "\n\n".join(str(m.get("content", "")) for m in messages if m.get("role") != "system")
    prompt = (system + "\n\n" + user) if system else user
    if json_mode:
        prompt += "\n\n只输出一个 JSON 对象，不要任何解释或代码块围栏。"
    payload = call(prompt, model, timeout=timeout)
    return str(payload.get("result", "")), payload.get("usage") or {}


def _via_relay(messages: list[dict], *, model: str, max_tokens: int,
               temperature: float, json_mode: bool, timeout: int) -> tuple[str, dict]:
    """The old cheap path; kept behind ``relay=True`` for when the node comes back."""
    base, key = _relay_credentials()
    body = {"model": model, "messages": messages, "max_tokens": max_tokens,
            "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    request = urllib.request.Request(
        base + "/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": _UA})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        reply = json.load(response)
    return reply["choices"][0]["message"]["content"], reply.get("usage") or {}


def chat(messages: list[dict], *, model: str = DEFAULT_MODEL, max_tokens: int = 4096,
         temperature: float = 0.2, json_mode: bool = False, retries: int = 4,
         timeout: int = 900, relay: bool = False) -> tuple[str, dict]:
    """One chat completion, on the Claude CLI unless ``relay=True``.

    ``max_tokens`` and ``temperature`` are accepted for call-site compatibility;
    the CLI does not take them, and the fallback uses their defaults.
    """
    del max_tokens, temperature
    if relay:
        last: Exception | None = None
        for attempt in range(retries):
            try:
                return _via_relay(messages, model=model, max_tokens=4096, temperature=0.2,
                                  json_mode=json_mode, timeout=timeout)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
                    json.JSONDecodeError, KeyError) as exc:
                last = exc
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 401, 403, 404):
                    raise
        print(f"  relay unavailable ({last}); using the Claude CLI", file=sys.stderr, flush=True)
    return _via_claude_cli(messages, model=model, json_mode=json_mode, timeout=timeout)


def chat_json(messages: list[dict], **kw) -> tuple[dict, dict]:
    text, usage = chat(messages, json_mode=True, **kw)
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        text = text[start:end + 1]
    return json.loads(text), usage


def pmap(fn, items, *, workers: int = 8):
    """Ordered parallel map; exceptions are returned in place of results."""
    def guarded(item):
        try:
            return fn(item)
        except Exception as exc:  # noqa: BLE001 - batch drivers decide what to do
            return exc
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(guarded, items))
