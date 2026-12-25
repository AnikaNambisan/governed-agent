"""Prove that each governance control works.

No API key is needed: a scripted stand-in plays Claude, so these tests cover
the harness and say nothing about how the real model behaves.
"""

import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import agent as harness  # noqa: E402
from verify_audit import verify  # noqa: E402

BUG = (ROOT / "demo" / "baseline" / "reconciliation.py").read_text()
UNIT_TESTS = (ROOT / "workspace" / "test_reconciliation.py").read_text()


# --- Stand-ins --------------------------------------------------------------
def say(text="Done."):
    return NS(type="text", text=text)


def call(name, **data):
    return NS(type="tool_use", id="t1", name=name, input=data)


def edit(old, new, path="reconciliation.py", reason="Because."):
    return call("edit_file", path=path, old_text=old, new_text=new, reason=reason)


TOLERANCE = edit("MATCH_TOLERANCE = 0.0", "MATCH_TOLERANCE = 0.01")
DECIMAL = [
    edit("from dataclasses import dataclass", "from dataclasses import dataclass\nfrom decimal import Decimal"),
    edit("MATCH_TOLERANCE = 0.0", 'MATCH_TOLERANCE = Decimal("0")'),
    edit("return float(raw)", "return Decimal(raw)"),
]


class FakeClaude:
    """Plays back scripted turns and records every request."""

    def __init__(self, *turns, tokens=(1000, 100), stop_reason=None):
        self.turns, self.tokens, self.stop_reason = list(turns), tokens, stop_reason
        self.requests, self.messages = [], self

    def count_tokens(self, **request):
        return NS(input_tokens=self.tokens[0])

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        blocks = self.turns.pop(0) if self.turns else [call("list_files")]
        uses_tool = any(b.type == "tool_use" for b in blocks)
        return NS(
            content=blocks,
            stop_reason=self.stop_reason or ("tool_use" if uses_tool else "end_turn"),
            usage=NS(input_tokens=self.tokens[0], output_tokens=self.tokens[1]),
        )


class FakeHuman(harness.Terminal):
    """Answers approval prompts from a script. Refuses if asked too often."""

    def __init__(self, *answers, accept=True, during_review=None):
        super().__init__()
        self.answers, self.accept, self.during_review = list(answers), accept, during_review
        self.reviews = self.sign_offs = 0

    def review(self, name, diff, reason):
        self.reviews += 1
        if self.during_review:
            self.during_review()
        return self.answers.pop(0)

    def sign_off(self):
        self.sign_offs += 1
        return self.accept


APPROVE, DENY, STOP = ("approve", ""), ("deny", "Use Decimal."), ("stop", "")


@pytest.fixture
def setup(tmp_path, request):
    folder = tmp_path / "workspace"
    folder.mkdir()
    (folder / "reconciliation.py").write_text(BUG)
    (folder / "test_reconciliation.py").write_text(UNIT_TESTS)
    log = tmp_path / "logs" / "audit_log.jsonl"

    def build(claude, human=None, max_turns=harness.MAX_TURNS, max_cost="0.25"):
        workspace = harness.Workspace(folder)
        audit = harness.AuditLog(log, "test")
        request.addfinalizer(audit.close)
        agent = harness.Agent(
            claude, workspace, harness.TestRunner(workspace), audit,
            harness.CostMeter(harness.MODEL, Decimal(max_cost)), human or FakeHuman(),
            max_turns=max_turns,
        )  # fmt: skip
        return agent

    return NS(build=build, code=folder / "reconciliation.py", folder=folder, log=log)


def events(log, name=None):
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    return [e["data"] for e in entries if name in (None, e["event"])]


def tool_result(claude, request=-1):
    return claude.requests[request]["messages"][-1]["content"][0]


# --- Sandbox and segregation of duties --------------------------------------
@pytest.mark.parametrize(
    "path",
    ["../agent.py", "/etc/passwd", "a/../../agent.py", "..\\agent.py", "", ".", "x\0y", "missing.py", ".env"],
)
def test_paths_outside_the_workspace_are_blocked(setup, path):
    (setup.folder / ".env").write_text("SECRET=1")
    claude = FakeClaude([call("read_file", path=path)], [say()])
    setup.build(claude).run("task")
    assert tool_result(claude)["is_error"]
    assert "SECRET" not in tool_result(claude)["content"]
    assert len(events(setup.log, "blocked")) == 1


@pytest.mark.skipif(os.name == "nt", reason="Windows restricts creating symbolic links")
def test_workspace_with_a_symlink_is_refused(setup, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    (setup.folder / "link.txt").symlink_to(tmp_path / "secret.txt")
    with pytest.raises(harness.StopRun, match="symbolic link"):
        harness.Workspace(setup.folder)


def test_agent_cannot_edit_the_tests(setup):
    human = FakeHuman()
    claude = FakeClaude([edit("assert", "pass #", path="test_reconciliation.py")], [say()])
    setup.build(claude, human).run("task")
    assert (setup.folder / "test_reconciliation.py").read_text() == UNIT_TESTS
    assert "read-only" in tool_result(claude)["content"]
    assert human.reviews == 0


@pytest.mark.parametrize(
    "bad",
    [call("delete_file", path="x"), call("read_file"), call("read_file", path=1), call("run_tests", args="-x")],
)
def test_unknown_tools_and_bad_input_are_blocked(setup, bad):
    claude = FakeClaude([bad], [say()])
    setup.build(claude).run("task")
    assert tool_result(claude)["content"].startswith("Blocked by policy")


# --- Human approval ---------------------------------------------------------
def test_denied_edit_changes_nothing_and_claude_gets_the_reason(setup):
    claude = FakeClaude([TOLERANCE], [say()])
    setup.build(claude, FakeHuman(DENY)).run("task")
    assert setup.code.read_text() == BUG
    assert "Use Decimal." in tool_result(claude)["content"]


def test_stop_ends_the_run_without_editing(setup):
    claude = FakeClaude([TOLERANCE], [say()])
    assert setup.build(claude, FakeHuman(STOP)).run("task") is False
    assert setup.code.read_text() == BUG
    assert len(claude.requests) == 1


def test_file_changed_during_review_cancels_the_edit(setup):
    tampered = BUG + "\n# changed by someone else\n"
    human = FakeHuman(APPROVE, during_review=lambda: setup.code.write_text(tampered))
    assert setup.build(FakeClaude([TOLERANCE], [say()]), human).run("task") is False
    assert setup.code.read_text() == tampered


@pytest.mark.parametrize("typed, expected", [
    (["a"], ("approve", "")),
    ([""  , ""], ("deny", "")),
    (["d", "Use Decimal."], ("deny", "Use Decimal.")),
    (["q"], ("stop", "")),
    (["sure", "yes", "", ""], ("deny", "")),
])  # fmt: skip
def test_only_an_explicit_answer_approves(monkeypatch, typed, expected):
    monkeypatch.setattr(harness, "termios", None)
    monkeypatch.setattr(harness, "msvcrt", None)
    monkeypatch.setattr("builtins.input", lambda prompt: typed.pop(0))
    assert harness.Terminal().review("f.py", "---\n+++\n-a\n+b", "why") == expected


def test_hidden_characters_are_shown_on_the_approval_screen(monkeypatch, capsys):
    monkeypatch.setattr(harness, "termios", None)
    monkeypatch.setattr(harness, "msvcrt", None)
    monkeypatch.setattr("builtins.input", lambda prompt: "q")
    harness.Terminal().review("f.py", "---\n+++\n+x\x1b[2K\rsafe\u202e", "ok\x1b[1A")
    shown = capsys.readouterr().out
    assert "\x1b" not in shown and "\r" not in shown and "\u202e" not in shown
    assert "\\x1b[2K\\rsafe\\u202e" in shown


# --- Running tests ----------------------------------------------------------
def test_unapproved_code_never_runs(setup, tmp_path):
    marker = tmp_path / "ran"
    agent = setup.build(FakeClaude([call("run_tests")], [say()]))
    setup.code.write_text(BUG + f"\nopen({str(marker)!r}, 'w')\n")
    assert agent.run("task") is False
    assert not marker.exists()


def test_test_process_cannot_see_the_api_key(setup, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    setup.code.write_text(BUG + "\nimport os\nassert 'ANTHROPIC_API_KEY' not in os.environ\n")
    (setup.folder / "test_reconciliation.py").write_text("import reconciliation\ndef test_ok(): pass\n")
    passed, output = harness.TestRunner(harness.Workspace(setup.folder)).run()
    assert passed, output


def test_endless_code_is_stopped(setup, monkeypatch):
    monkeypatch.setattr(harness, "TEST_TIMEOUT_SECONDS", 2)
    setup.code.write_text("while True: pass\n")
    passed, output = harness.TestRunner(harness.Workspace(setup.folder)).run()
    assert not passed and "Stopped after 2 seconds" in output


@pytest.mark.skipif(os.name == "nt", reason="uses a shell script to stand in for Docker")
def test_docker_failure_stops_the_run_instead_of_failing_a_test(setup, monkeypatch, tmp_path):
    fake = tmp_path / "docker"
    fake.write_text("#!/bin/sh\nexit 125\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    with pytest.raises(harness.StopRun, match="Docker"):
        harness.TestRunner(harness.Workspace(setup.folder), "docker").run()


# --- Limits -----------------------------------------------------------------
def test_turn_limit_stops_a_loop(setup):
    claude = FakeClaude()  # asks to list files forever
    assert setup.build(claude, max_turns=3).run("task") is False
    assert len(claude.requests) == 3


def test_worst_case_spend_stays_within_the_cost_limit(setup):
    claude = FakeClaude(tokens=(5000, 0))
    original = claude.create

    def use_every_token(**request):  # the most expensive answer possible
        response = original(**request)
        response.usage.output_tokens = request["max_tokens"]
        return response

    claude.create = use_every_token
    agent = setup.build(claude, max_turns=100)
    agent.run("task")
    assert Decimal("0.20") < agent.meter.spent <= Decimal("0.25")
    assert "cost limit" in events(setup.log, "run_ended")[0]["reason"]


def test_cost_matches_a_hand_calculation():
    meter = harness.CostMeter("claude-sonnet-5-6", Decimal("1"))
    meter.add(NS(input_tokens=10_000, output_tokens=2_000,
                 cache_creation_input_tokens=1_000, cache_read_input_tokens=5_000))  # fmt: skip
    assert meter.spent == Decimal("0.0430")  # 0.02 + 0.02 + 0.0025 + 0.0005


def test_model_without_a_price_is_refused():
    with pytest.raises(ValueError):
        harness.CostMeter("unknown-model", Decimal("1"))


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "0", "lots"])
def test_bad_cost_limits_are_refused(value):
    with pytest.raises(harness.argparse.ArgumentTypeError):
        harness.money(value)


@pytest.mark.parametrize("reason", ["max_tokens", "refusal"])
def test_cut_off_or_refused_answers_never_run_tools(setup, reason):
    human = FakeHuman(APPROVE)
    setup.build(FakeClaude([TOLERANCE], stop_reason=reason), human).run("task")
    assert human.reviews == 0 and setup.code.read_text() == BUG


# --- Audit log --------------------------------------------------------------
@pytest.fixture
def finished_log(setup):
    setup.build(FakeClaude([TOLERANCE], [say()]), FakeHuman(DENY)).run("task")
    return setup.log


def test_intact_log_passes(finished_log):
    last = json.loads(finished_log.read_text().splitlines()[-1])["hash"]
    assert verify(finished_log)[0] and verify(finished_log, last)[0]


def flip_decision(lines):
    return [line.replace('"decision": "deny"', '"decision": "approve"') for line in lines]


@pytest.mark.parametrize("tamper", [
    flip_decision,
    lambda lines: lines[:3] + lines[4:],
    lambda lines: [lines[1], lines[0], *lines[2:]],
], ids=["edited", "removed", "reordered"])  # fmt: skip
def test_tampering_is_detected(finished_log, tamper):
    lines = finished_log.read_text().splitlines()
    changed = tamper(lines)
    assert changed != lines
    finished_log.write_text("\n".join(changed) + "\n")
    assert not verify(finished_log)[0]


def rewrite(path):
    """Change a decision and recompute every hash, as an insider could."""
    previous, output = harness.GENESIS_HASH, []
    for line in flip_decision(path.read_text().splitlines()):
        entry = {**json.loads(line), "prev_hash": previous}
        previous = entry["hash"] = harness.entry_hash(entry)
        output.append(json.dumps(entry, sort_keys=True))
    path.write_text("\n".join(output) + "\n")


def cut_short(path):
    path.write_text("\n".join(path.read_text().splitlines()[:-2]) + "\n")


@pytest.mark.parametrize("attack", [rewrite, cut_short])
def test_full_rewrite_and_truncation_need_the_saved_hash(finished_log, attack):
    saved = json.loads(finished_log.read_text().splitlines()[-1])["hash"]
    attack(finished_log)
    assert verify(finished_log)[0]  # the known limit of a local hash chain
    assert not verify(finished_log, saved)[0]


def test_new_run_refuses_a_broken_log(finished_log):
    finished_log.write_text(finished_log.read_text().replace("deny", "approve"))
    with pytest.raises(harness.AuditError):
        harness.AuditLog(finished_log, "next")


def test_no_edit_happens_if_the_log_cannot_be_written(setup):
    agent = setup.build(FakeClaude([TOLERANCE], [say()]), FakeHuman(APPROVE))
    write = agent.audit.write

    def disk_full(event, **data):
        if event == "action_started":
            raise harness.AuditError("disk full")
        write(event, **data)

    agent.audit.write = disk_full
    with pytest.raises(harness.AuditError):
        agent.run("task")
    assert setup.code.read_text() == BUG


# --- Whole runs -------------------------------------------------------------
def test_denial_steers_claude_to_decimal(setup):
    human = FakeHuman(DENY, APPROVE, APPROVE, APPROVE)
    claude = FakeClaude([call("run_tests")], [TOLERANCE], DECIMAL, [call("run_tests")], [say()])
    assert setup.build(claude, human).run("task") is True
    checks = events(setup.log, "final_check_finished")
    assert [c["passed"] for c in checks] == [True, True]


def test_control_check_catches_a_tolerance_the_human_approved(setup):
    human = FakeHuman(APPROVE)
    assert setup.build(FakeClaude([TOLERANCE], [say()]), human).run("task") is False
    checks = {c["check"]: c["passed"] for c in events(setup.log, "final_check_finished")}
    assert checks == {"tests": True, "control": False}
    assert human.sign_offs == 0


def test_claude_claiming_success_is_not_enough(setup):
    human = FakeHuman()
    assert setup.build(FakeClaude([say("All fixed!")]), human).run("task") is False
    assert human.sign_offs == 0


def test_agent_refuses_to_start_without_a_terminal():
    import subprocess

    env = {**os.environ, "ANTHROPIC_API_KEY": "x"}
    result = subprocess.run([sys.executable, str(ROOT / "agent.py")], env=env, input="a\n",
                            capture_output=True, text=True)  # fmt: skip
    assert result.returncode == 1 and "interactive terminal" in result.stderr
