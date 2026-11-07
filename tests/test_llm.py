"""Tests for briefing/llm.py.

Almost all of these use a fake `claude` command, so they make no real calls,
cost nothing, and give the same result every time. The last tests make real
calls and only run when asked for:  pytest -m live
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from briefing import llm
from briefing.llm import (
    ClaudeFailedError, ClaudeNotFoundError, ClaudeNotLoggedInError, LLMError,
    ask_structured, ask_text,
)

PROJECT = Path(__file__).resolve().parent.parent
FAKE_EXE = r"C:\fake\claude.exe"


class FakeClaude:
    """Stands in for subprocess.run and records how it was called."""

    def __init__(self, stdout="", stderr="", returncode=0, raises=None):
        self.stdout, self.stderr, self.returncode, self.raises = stdout, stderr, returncode, raises
        self.calls = []

    def __call__(self, args, **kwargs):
        cwd = kwargs["cwd"]
        self.calls.append(dict(args=args, folder=cwd, folder_contents=os.listdir(cwd), **kwargs))
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess(args, self.returncode, self.stdout, self.stderr)

    @property
    def last(self):
        return self.calls[-1]


def reply(**fields):
    base = {"type": "result", "subtype": "success", "is_error": False, "result": ""}
    base.update(fields)
    return json.dumps(base)


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def fake(monkeypatch):
    """Install a fake `claude`; set .stdout etc. on it in each test."""
    f = FakeClaude(stdout=reply(result="ready"))
    monkeypatch.setattr(llm.shutil, "which", lambda name: FAKE_EXE if name == "claude" else None)
    monkeypatch.setattr(llm.subprocess, "run", f)
    return f


# ---------------------------------------------------------------- success

def test_text_request_returns_result(fake):
    assert ask_text("Say ready") == "ready"


def test_structured_request_returns_form(fake):
    schema = {"type": "object", "properties": {"colour": {"type": "string"}}}
    fake.stdout = reply(result='{"colour":"blue"}', structured_output={"colour": "blue"})
    assert ask_structured("Sky colour?", schema) == {"colour": "blue"}
    args = fake.last["args"]
    assert json.loads(args[args.index("--json-schema") + 1]) == schema


def test_text_request_sends_no_schema(fake):
    ask_text("Say ready")
    assert "--json-schema" not in fake.last["args"]


# ---------------------------------------------------------------- how it runs

def test_prompt_goes_on_standard_input_not_command_line(fake):
    prompt = "How many COPD deaths in Wales? <tag> \"quotes\" & symbols"
    ask_text(prompt)
    assert fake.last["input"] == prompt
    assert not any(prompt in a for a in fake.last["args"])


def test_uses_headless_json_mode_with_tools_off(fake):
    ask_text("hi")
    args = fake.last["args"]
    assert args[0] == FAKE_EXE
    assert "-p" in args
    assert args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--tools") + 1] == ""
    assert "--no-session-persistence" in args
    assert "--strict-mcp-config" in args
    assert "--bare" not in args  # bare mode would ignore the subscription login


def test_system_prompt_is_passed_when_given(fake):
    ask_text("hi", system_prompt="You are a router.")
    args = fake.last["args"]
    assert args[args.index("--system-prompt") + 1] == "You are a router."
    ask_text("hi")
    assert "--system-prompt" not in fake.last["args"]


def test_runs_in_empty_temporary_folder_outside_project(fake):
    ask_text("hi")
    folder = Path(fake.last["folder"])
    assert fake.last["folder_contents"] == []          # empty while Claude runs
    assert PROJECT not in folder.resolve().parents      # not inside the project
    assert not folder.exists()                          # removed afterwards


def test_has_a_time_limit(fake):
    ask_text("hi")
    assert fake.last["timeout"] == llm.TIMEOUT_SECONDS


# ---------------------------------------------------------------- errors

def test_api_key_set_is_refused_before_running(fake, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY is set"):
        ask_text("hi")
    assert fake.calls == []


def test_claude_missing(monkeypatch):
    monkeypatch.setattr(llm.shutil, "which", lambda name: None)
    with pytest.raises(ClaudeNotFoundError, match="Install Claude Code"):
        ask_text("hi")


@pytest.mark.parametrize("stdout, stderr, code", [
    (reply(is_error=True, result="Invalid API key · Please run /login"), "", 1),
    (reply(is_error=True, result="Request failed", api_error_status=401), "", 1),
    ("", "Error: Not logged in. Please run /login.", 1),
])
def test_not_logged_in(fake, stdout, stderr, code):
    fake.stdout, fake.stderr, fake.returncode = stdout, stderr, code
    with pytest.raises(ClaudeNotLoggedInError, match="type /login"):
        ask_text("hi")


def test_error_reply_is_reported_with_claudes_message(fake):
    fake.stdout = reply(is_error=True, subtype="error_during_execution", result="Overloaded")
    fake.returncode = 1
    with pytest.raises(ClaudeFailedError, match="Overloaded"):
        ask_text("hi")


def test_nonzero_exit_is_an_error_even_if_reply_looks_fine(fake):
    fake.returncode = 2
    with pytest.raises(ClaudeFailedError, match="exit code 2"):
        ask_text("hi")


def test_unreadable_output(fake):
    fake.stdout, fake.stderr, fake.returncode = "this is not json", "something broke", 1
    with pytest.raises(ClaudeFailedError, match="readable reply.*something broke"):
        ask_text("hi")


def test_structured_request_without_form_is_an_error(fake):
    fake.stdout = reply(result="Sorry, I can't fill that in.")
    with pytest.raises(ClaudeFailedError, match="filled-in form"):
        ask_structured("hi", {"type": "object"})


def test_text_request_without_text_is_an_error(fake):
    fake.stdout = json.dumps({"type": "result", "is_error": False})
    with pytest.raises(ClaudeFailedError, match="no text"):
        ask_text("hi")


def test_timeout(fake):
    fake.raises = subprocess.TimeoutExpired(cmd="claude", timeout=120)
    with pytest.raises(ClaudeFailedError, match="within 120 seconds"):
        ask_text("hi")


def test_cannot_start(fake):
    fake.raises = PermissionError("Access is denied")
    with pytest.raises(ClaudeFailedError, match="could not be started.*Access is denied"):
        ask_text("hi")


# ---------------------------------------------------------------- live (opt-in)

@pytest.mark.live
def test_live_text_request():
    assert "ready" in ask_text("Reply with exactly the word: ready").lower()


@pytest.mark.live
def test_live_structured_request():
    schema = {"type": "object",
              "properties": {"colour": {"type": "string", "enum": ["red", "blue"]}},
              "required": ["colour"], "additionalProperties": False}
    assert ask_structured("The sky on a clear day is which colour?", schema) == {"colour": "blue"}
