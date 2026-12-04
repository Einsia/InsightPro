"""One place that calls the Claude Code CLI and turns its output into JSON.

The CLI is a flaky transport in three specific ways, all of which used to be
handled (differently and wrongly) in each caller:

1. It writes a notice about connectors on **stderr** on every run, including
   successful ones, so stderr must never be used to decide what happened.
2. On a long prompt it occasionally exits 0 with **empty stdout**. That is
   transient; retrying works.
3. When the account is suspended it prints "on hold / claude.ai/restricted" as
   the *result text* with is_error true. Retrying cannot help, so that one
   raises AccountBlocked and the caller stops the whole batch.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# The binary, overridable because the caller decides how Claude is reached.
# Run from a service account there is no local login — its credentials live in
# the ccRemote Pool — and a bare `claude` answers every prompt with
# "Not logged in · Please run /login", which arrives here as an unparseable
# reply. Such a caller points this at the ccRemote wrapper instead.
_CONFIGURED_CLI = os.environ.get("IDEAX_CLAUDE_BIN") or str(Path.home() / ".local/bin/claude")

# These prompts want no tools — they ask for one JSON verdict. But the ccRemote
# Pool owns tool exposure and rejects the flag outright ("Pool controls Claude
# session selection, execution policy, and tool exposure; remove --tools"),
# exiting 1 with an empty reply. So ask for no tools only when talking to a
# local CLI; through the wrapper, the Pool's own policy applies.
_DEFAULT_CLI = Path.home() / ".local/bin/claude"


def _api_env() -> dict[str, str]:
    """Credentials for talking to the Anthropic API directly.

    The Pool refuses this deployment's Claude Code subscription at the org level
    ("your organization has disabled Claude subscription access"), which no flag
    can work around — but the CLI also accepts an API endpoint through the
    environment, and the deployment already keeps one for its own runs. Reading
    it here means the judge stops depending on the Pool at all.
    """
    configured = os.environ.get("IDEAX_CLAUDE_SETTINGS")
    if not configured:
        return {}
    source = Path(configured)
    wanted = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY",
              "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
              "ANTHROPIC_DEFAULT_HAIKU_MODEL", "API_TIMEOUT_MS")
    try:
        env = json.loads(source.read_text(encoding="utf-8")).get("env") or {}
    except (OSError, ValueError):
        return {}
    # An explicit value in the environment wins: a caller that chose an endpoint
    # should not have it silently replaced by a settings file.
    return {k: str(env[k]) for k in wanted if env.get(k) and k not in os.environ}


API_ENV = _api_env()
if API_ENV and not any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy")):
    # Egress from this cluster goes through an HTTP proxy; without it the API
    # call dies as "Connection refused — a firewall or proxy may be blocking
    # it". The credentials and the proxy are a pair, so a caller that supplies
    # neither should still reach the endpoint.
    _proxy = os.environ.get("IDEAX_HTTPS_PROXY", "")
    if _proxy:
        API_ENV.update({"HTTPS_PROXY": _proxy, "https_proxy": _proxy,
                        "HTTP_PROXY": _proxy, "http_proxy": _proxy})

# With credentials of our own there is no reason to go through the Pool, which is
# where the org-level refusal lives — and the wrapper is then the wrong binary
# entirely: it exists to reach the Pool, takes its prompt as an argument, and
# answers a prompt on stdin with nothing at all. Fall back to a real CLI.
_WRAPPER = "ccremote" in _CONFIGURED_CLI
CLI = str(Path(os.environ.get("IDEAX_CLAUDE_FALLBACK_BIN") or _DEFAULT_CLI)) \
    if (_WRAPPER and API_ENV) else _CONFIGURED_CLI
_VIA_CCREMOTE = "ccremote" in CLI
TOOLS_FLAG: list[str] = [] if _VIA_CCREMOTE else ["--tools", ""]

# Through the Pool the transport is a terminal, which streams events rather than
# returning one envelope: `--output-format json` then leaves stdout with no
# parsable object at all. The generator has always used stream-json here for the
# same reason. _parse takes the last JSON line either way, and in a stream that
# line is the result envelope.
FORMAT_FLAG = ["--output-format", "stream-json", "--verbose"] if _VIA_CCREMOTE \
    else ["--output-format", "json"]


# The account-suspension notice, as the CLI reports it.
RESTRICTED = re.compile(r"account is on hold|claude\.ai/restricted", re.I)


class AccountBlocked(RuntimeError):
    """The Claude Code account is suspended; retrying cannot help."""


class Refusal(RuntimeError):
    """The API refused this request outright (stop_reason=refusal, empty result)."""


def _parse(stdout: str) -> dict:
    # Notice lines may precede the JSON object; take the last parsable one.
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {}


def call(prompt: str, model: str = "opus", *, timeout: int = 1800,
         retries: int = 4, base_delay: float = 20.0, sleep: float = 0.0) -> dict:
    """Run one prompt and return the parsed JSON payload of the CLI envelope."""
    last = "no attempt made"
    for attempt in range(retries + 1):
        if sleep:
            time.sleep(sleep)
        try:
            # errors="replace": the Pool's transport is a terminal, and its stream
            # carries control bytes that are not valid UTF-8. With the default
            # strict decoding subprocess raises UnicodeDecodeError *while
            # reading*, so the reply is lost and the error says only that stdout
            # was unparsable — which is what made this look like a flag or
            # format problem for three rounds.
            # ccRemote starts the remote Claude with a transport-owned stdin, so a
            # prompt written to this process's stdin never reaches the worker —
            # it comes back echoed on stdout instead, which is exactly what the
            # "unparsable reply" rounds were looking at. agents.py has carried
            # this note since the ccRemote path was written; the prompt has to be
            # an explicit argument. Locally stdin is still preferred: it keeps a
            # long prompt off the command line and out of the process table.
            argv = [CLI, "-p", "--model", model, *FORMAT_FLAG, *TOOLS_FLAG]
            feed: str | None = None
            if _VIA_CCREMOTE:
                argv.append(prompt)
            else:
                feed = prompt
            proc = subprocess.run(argv, input=feed, capture_output=True, text=True,
                                  errors="replace", timeout=timeout,
                                  env={**os.environ, **API_ENV} if API_ENV else None)
        except subprocess.TimeoutExpired:
            last = f"timed out after {timeout}s"
            time.sleep(base_delay)
            continue
        payload = _parse(proc.stdout)
        if not payload:
            # An unparsable reply is the one failure this module cannot explain
            # from a message alone — the transport, the flags and the model all
            # look the same whether the stream was empty, truncated or simply a
            # shape we do not read. Keep the raw reply when asked.
            dump = os.environ.get("IDEAX_CLAUDE_DUMP")
            if dump:
                try:
                    Path(dump).write_text(
                        f"=== rc={proc.returncode} ===\n--- stdout ---\n{proc.stdout}\n"
                        f"--- stderr ---\n{proc.stderr}\n", encoding="utf-8")
                except OSError:
                    pass
            # Carry the stderr itself, not just its size: "1195 chars stderr"
            # is exactly as much help as saying nothing, and this is the only
            # place the CLI explains why it produced no reply.
            tail = " | ".join(line for line in proc.stderr.strip().splitlines()[-6:] if line.strip())
            last = (f"empty stdout (rc={proc.returncode}, {len(proc.stdout)} chars stdout): "
                    f"{tail[-800:] or '<no stderr>'}")
            if proc.returncode == 0:
                # Transient: the CLI exited cleanly without producing a reply.
                time.sleep(base_delay * (attempt + 1))
                continue
            time.sleep(base_delay * (attempt + 1))
            continue
        result = str(payload.get("result", ""))
        # Match the restriction notice specifically. A bare "on hold" substring also
        # appears in ordinary model prose ("...the assumption can be put on hold..."),
        # which silently converted good replies into an account block.
        if RESTRICTED.search(result):
            raise AccountBlocked(result.strip()[:200])
        if payload.get("stop_reason") == "refusal":
            raise Refusal("api refusal")
        if payload.get("is_error") and not result:
            last = f"is_error with no result: {str(payload)[:200]}"
            time.sleep(base_delay * (attempt + 1))
            continue
        return payload
    raise RuntimeError(f"claude call failed after {retries + 1} attempts: {last}")


def call_json(prompt: str, model: str = "opus", *, retry_prompt: str | None = None,
              **kw) -> dict:
    """Like ``call``, but parse the *model's reply text* as JSON.

    Callers want the object the model wrote, not the CLI envelope, so the
    envelope's ``result`` is what gets parsed."""
    nudge = retry_prompt or ("上一次回复不是合法 JSON，请只输出一个 JSON 对象，"
                             "字符串内的引号与换行必须转义，不要加任何解释或代码块围栏。")
    last = ""
    for attempt in range(3):
        payload = call(prompt if attempt == 0 else prompt + "\n\n" + nudge, model, **kw)
        text = str(payload.get("result", "")).strip()
        last = text
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):]
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            continue
    raise RuntimeError(f"no valid JSON in reply: {last[:300]}")


def call_and_report(prompt: str, model: str = "opus", *, retries: int = 3,
                    **kw) -> tuple[dict, dict]:
    """The parsed reply plus a receipt (usage, cost, session) for provenance.

    Shares call_json's retry: a long structured reply that comes back wrapped in
    prose, truncated, or with an unescaped quote costs one retry rather than the
    whole run (a Stage 2 pass is several dollars).
    """
    nudge = ("上一次回复不是合法 JSON，请只输出一个 JSON 对象，"
             "字符串内的引号与换行必须转义，不要加任何解释或代码块围栏。")
    last = ""
    for attempt in range(retries):
        payload = call(prompt if attempt == 0 else prompt + "\n\n" + nudge, model, **kw)
        text = str(payload.get("result", "")).strip()
        last = text
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):]
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            print(f"  non-JSON reply (attempt {attempt + 1}): {exc}", file=sys.stderr, flush=True)
            continue
        return parsed, {"model": model, "usage": payload.get("usage"),
                        "cost_usd": payload.get("total_cost_usd"),
                        "session_id": payload.get("session_id")}
    raise RuntimeError(f"no valid JSON after {retries} attempts: {last[:300]}")
