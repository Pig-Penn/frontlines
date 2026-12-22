"""A leader on Claude without an API key: the installed Claude Code program, signed
in with its user's own Claude plan (docs/contracts.md section 6.9.3).

Each answer is one run of ``claude -p`` in an empty folder, with no tools, settings,
project files or saved session: only the rules, the situation and the schema go in.

It never bills. Every variable that could point the program at an API key or another
provider is taken out of its environment, the sign-in is checked to be a Claude plan
before a game starts, and once an answer reports a key or paid extra usage nothing
more is asked. ``cost_usd`` is therefore 0; the tokens are reported as usual, and
count against the plan's limits.

A turn is a single answer, so there is no tool loop: the war game needs
``--no-memory`` with this leader.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from ..orders import schema_for
from .base import LeaderResult, _zero_usage

log = logging.getLogger(__name__)

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
SIGN_IN = "run `claude auth login` in a terminal and sign in with your Claude plan"
SCHEMA_ARG_MAX = 20000      # characters; Windows ends a command line at 32,767
STATUS_S = 30.0
LIMIT = "error: Claude plan limit reached"


def find_program() -> str | None:
    """The ``claude`` program: on the path, or where its installer puts it."""
    home = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    return shutil.which("claude") or (str(home) if home.is_file() else None)


def clean_env(env) -> dict[str, str]:
    """The environment without anything that chooses a key, a provider or a model."""
    kept = {name: value for name, value in env.items()
            if not name.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_"))}
    kept.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", CLAUDE_CODE_DISABLE_CLAUDE_MDS="1")
    return kept


def run_program(args: list[str], text: str, timeout: float) -> tuple[int, str, str]:
    """Run to the end: exit code, output and errors. Raises ``TimeoutExpired`` once
    the program and whatever it started are stopped, and ``OSError``."""
    folder = Path(tempfile.gettempdir()) / "frontlines-claude-code"
    folder.mkdir(exist_ok=True)     # outside any project, so no project file is read
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" \
        else {"start_new_session": True}
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", cwd=folder,
                          env=clean_env(os.environ), **options) as process:
        try:
            out, err = process.communicate(text, timeout=timeout)
        except BaseException:
            _stop(process)
            raise
        return process.returncode, out, err


def _stop(process) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                           timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    process.kill()


class ClaudeCodeLeader:
    kind = "claude-code"

    def __init__(self, model: str, nation_id: str, *, effort: str = "medium", program: str | None = None,
                 run=run_program):
        """``run`` stands in for the program in tests. Raises ValueError when the
        program is missing or not signed in with a Claude plan."""
        if not isinstance(model, str) or not model:
            raise ValueError("a claude-code leader needs a model")
        if effort not in EFFORT_LEVELS:
            raise ValueError(f"unknown effort {effort!r}; choose one of {', '.join(EFFORT_LEVELS)}")
        self.model, self.nation_id, self.effort = model, nation_id, effort
        self._run = run
        self._blocked: str | None = None        # why nothing more is asked
        self._program = program or find_program()
        if self._program is None:
            raise ValueError("Claude Code is not installed (no `claude` program found), so a "
                             "claude-code leader cannot play")
        self._check_sign_in()

    def _check_sign_in(self) -> None:
        try:
            _, out, _ = self._run([self._program, "auth", "status"], "", STATUS_S)
            status = json.loads(out)
        except (OSError, subprocess.SubprocessError, ValueError) as err:
            raise ValueError(f"could not ask Claude Code who is signed in ({type(err).__name__})") from None
        if not isinstance(status, dict) or not status.get("loggedIn"):
            raise ValueError(f"Claude Code is not signed in: {SIGN_IN}")
        if status.get("authMethod") != "claude.ai":
            raise ValueError("Claude Code is not signed in with a Claude plan, so playing could be "
                             f"billed: {SIGN_IN}")

    def command(self, rules_file: str, schema_text: str | None) -> list[str]:
        args = [self._program, "-p", "--model", self.model, "--effort", self.effort,
                "--system-prompt-file", rules_file, "--tools", "", "--no-session-persistence",
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                "--output-format", "stream-json", "--verbose"]
        return args + ["--json-schema", schema_text] if schema_text else args

    def take_turn(self, briefing, deadline_s: float) -> LeaderResult:
        started = time.perf_counter()

        def missed(reason: str, usage: dict | None = None) -> LeaderResult:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                                latency_s=time.perf_counter() - started, usage=usage or _zero_usage())

        static = getattr(briefing, "static", None)
        if isinstance(static, dict) and static.get("memory") and static.get("role") not in ("general", "adviser"):
            return missed("error: a claude-code leader cannot play with memory")
        if self._blocked:
            return missed(self._blocked)
        rules = briefing.static_text()
        schema = json.dumps(getattr(briefing, "schema", None) or schema_for(static), ensure_ascii=False,
                            separators=(",", ":"))
        # A .cmd shim would read the quotes in it again
        as_text = len(schema) > SCHEMA_ARG_MAX or self._program.lower().endswith((".cmd", ".bat"))
        if as_text:
            rules += "\n\nReply with one JSON object that fits this JSON Schema, and nothing else:\n" + schema
        path = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", suffix=".md",
                                             prefix="frontlines-rules-", delete=False) as handle:
                path = handle.name
                handle.write(rules)
            _, out, err = self._run(self.command(path, None if as_text else schema),
                                    briefing.situation_text(), deadline_s)
        except subprocess.TimeoutExpired:
            return missed("timeout")
        except (OSError, subprocess.SubprocessError) as problem:
            log.warning("Claude Code could not be run: %s", problem)
            return missed(f"error: Claude Code could not be run ({type(problem).__name__})")
        finally:
            if path is not None:
                try:
                    os.remove(path)
                except OSError:
                    pass
        orders, reason, usage = self._read(out, err)
        if orders is None:
            return missed(reason, usage)
        return LeaderResult(orders=orders, latency_s=time.perf_counter() - started, usage=usage)

    def _read(self, out: str, err: str) -> tuple[dict | None, str | None, dict]:
        """The answer in what the program wrote: orders or None, why none, the tokens."""
        result, limited, usage = {}, False, _zero_usage()
        for line in out.splitlines():
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                if event.get("apiKeySource") not in (None, "none"):
                    self._blocked = "error: Claude Code used an API key, so it is asked no more"
            elif event.get("type") == "rate_limit_event":
                info = event.get("rate_limit_info")
                info = info if isinstance(info, dict) else {}
                limited = info.get("status") == "rejected"
                if info.get("isUsingOverage"):
                    self._blocked = "error: Claude plan is on paid extra usage, so it is asked no more"
            elif event.get("type") == "result":
                result = event
        counts = result.get("usage")
        for name in usage:
            count = counts.get(name) if isinstance(counts, dict) else None
            if isinstance(count, int) and not isinstance(count, bool):
                usage[name] = count
        said = result.get("result")
        if not result or result.get("is_error") or result.get("subtype") != "success":
            words = str(said or err or out[-300:]).strip()
            log.warning("Claude Code gave no answer for %s: %s", self.model, words[:300])
            low = words.lower()
            if limited or "hit your" in low or "usage limit" in low:
                return None, LIMIT, usage
            if "login" in low or "authenticat" in low:
                return None, "error: Claude Code is not signed in", usage
            if result.get("subtype") == "error_max_structured_output_retries":
                return None, "invalid_output", usage
            return None, "error: Claude Code gave no answer", usage
        if result.get("stop_reason") == "refusal":
            return None, "refusal", usage
        if result.get("stop_reason") == "max_tokens":
            return None, "truncated", usage
        orders = result.get("structured_output")
        if orders is None and isinstance(said, str):
            text = said.strip()
            if text.startswith("```"):
                text = text.strip("`").removeprefix("json")
            try:
                orders = json.loads(text)
            except (ValueError, RecursionError):
                pass
        return (orders, None, usage) if isinstance(orders, dict) else (None, "invalid_output", usage)
