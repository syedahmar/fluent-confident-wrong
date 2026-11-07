"""Send a prompt to Claude through Claude Code in headless mode (`claude -p`).

This uses the Claude account that Claude Code is logged into (your
subscription), so no API key is needed. ANTHROPIC_API_KEY must never be set
for this project: if it is, these functions refuse to run.

Two kinds of request:
- ask_text(prompt)                -> the model's reply as plain text
- ask_structured(prompt, schema)  -> a filled-in form (a Python dictionary)
                                     that matches the JSON schema

Each call:
- passes the prompt on standard input (not on the command line);
- runs in a new, empty temporary folder, so Claude Code cannot see this
  project's files or its CLAUDE.md;
- disables all tools (no files, commands or web) and connected services.
"""

import json
import os
import shutil
import subprocess
import tempfile

TIMEOUT_SECONDS = 120

# Words that show up when Claude Code is not logged in.
_LOGIN_HINTS = ("not logged in", "/login", "please log in", "invalid api key",
                "authentication", "oauth", "credentials")


class LLMError(RuntimeError):
    """Claude could not be asked. The message says what to do."""


class ClaudeNotFoundError(LLMError):
    """The `claude` command is not installed or not on the PATH."""


class ClaudeNotLoggedInError(LLMError):
    """Claude Code is installed but not logged in."""


class ClaudeFailedError(LLMError):
    """Claude Code ran but did not return a usable answer."""


def ask_text(prompt, system_prompt=None, timeout=TIMEOUT_SECONDS):
    """Ask a question and return the reply as plain text."""
    reply = _run(prompt, [], system_prompt, timeout)
    result = reply.get("result")
    if not isinstance(result, str):
        raise ClaudeFailedError("Claude Code replied, but the reply contained no text.")
    return result


def ask_structured(prompt, schema, system_prompt=None, timeout=TIMEOUT_SECONDS):
    """Ask a question and return the filled-in form (a dictionary) matching `schema`."""
    reply = _run(prompt, ["--json-schema", json.dumps(schema)], system_prompt, timeout)
    form = reply.get("structured_output")
    if not isinstance(form, dict):
        raise ClaudeFailedError(
            "Claude Code replied, but did not return a filled-in form "
            "(structured_output was missing)."
        )
    return form


# ---------------------------------------------------------------- internals

def _looks_like_login_problem(text):
    text = text.lower()
    return any(hint in text for hint in _LOGIN_HINTS)


def _not_logged_in(detail):
    return ClaudeNotLoggedInError(
        "Claude Code is not logged in. Open a terminal, run `claude`, type "
        f"/login and follow the steps, then try again. (Claude Code said: {detail})"
    )


def _run(prompt, extra_args, system_prompt, timeout):
    """Run `claude -p` once and return its JSON reply as a dictionary."""
    if "ANTHROPIC_API_KEY" in os.environ:
        raise LLMError(
            "ANTHROPIC_API_KEY is set. This project must use your Claude Code "
            "login, not an API key. Remove the ANTHROPIC_API_KEY environment "
            "variable and restart the app."
        )

    exe = shutil.which("claude")
    if exe is None:
        raise ClaudeNotFoundError(
            "Claude Code (the `claude` command) was not found. Install Claude "
            "Code, check that `claude --version` works in a new terminal, and "
            "restart the app."
        )

    args = [exe, "-p", "--output-format", "json", "--tools", "",
            "--no-session-persistence", "--strict-mcp-config"]
    if system_prompt:
        args += ["--system-prompt", system_prompt]
    args += extra_args

    with tempfile.TemporaryDirectory(prefix="copd-llm-") as empty_folder:
        try:
            proc = subprocess.run(
                args, input=prompt, capture_output=True, text=True,
                encoding="utf-8", cwd=empty_folder, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise ClaudeFailedError(
                f"Claude Code did not reply within {timeout} seconds."
            ) from None
        except OSError as e:
            raise ClaudeFailedError(f"Claude Code could not be started: {e}") from e

    stderr = (proc.stderr or "").strip()
    try:
        reply = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        reply = None

    if not isinstance(reply, dict):
        detail = stderr or (proc.stdout or "").strip() or "no output"
        if _looks_like_login_problem(detail):
            raise _not_logged_in(detail[:300])
        raise ClaudeFailedError(
            f"Claude Code did not return a readable reply (exit code "
            f"{proc.returncode}): {detail[:500]}"
        )

    if reply.get("is_error") or proc.returncode != 0:
        detail = " ".join(str(x) for x in [reply.get("result"), stderr] if x) or "no details"
        if reply.get("api_error_status") == 401 or _looks_like_login_problem(detail):
            raise _not_logged_in(detail[:300])
        raise ClaudeFailedError(
            f"Claude Code reported an error (exit code {proc.returncode}): {detail[:500]}"
        )

    return reply
