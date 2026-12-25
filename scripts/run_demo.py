"""Sets up, checks, runs, records and verifies the demo.

Normally started by run_demo.sh or run_demo.bat.
"""

import argparse
import getpass
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def step(text):
    print(f"\n== {text}", flush=True)


def bootstrap():
    """Install the dependencies in a private environment, then continue there."""
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/")
    step("Installing dependencies")
    if not VENV_PYTHON.exists():
        venv.create(VENV, with_pip=True, clear=True)
    pip = [str(VENV_PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    if subprocess.run([*pip, "-r", str(ROOT / "requirements.txt")]).returncode:
        sys.exit("Installing dependencies failed. Check your internet connection and run this again.")
    command = [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]]
    sys.exit(subprocess.run(command, env={**os.environ, "GOVERNED_AGENT_READY": "1"}).returncode)


def check_controls():
    step("Testing the governance controls (about a minute)")
    tests = [str(ROOT / "tests" / name) for name in ("test_governance.py", "test_scenario.py")]
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    if subprocess.run(command, cwd=ROOT, env={**env, "PYTHONDONTWRITEBYTECODE": "1"}).returncode:
        sys.exit("A control failed its test, so the demo will not run. Send Claude the output above.")


def check_api(model):
    """Make one tiny real call, so a bad key or empty balance shows up before recording."""
    import anthropic

    step(f"Checking your API key and {model} with one tiny call (well under $0.01)")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Get a key at https://platform.claude.com. It is used for this session and never saved.")
        os.environ["ANTHROPIC_API_KEY"] = getpass.getpass("Paste your Anthropic API key (hidden), then Enter: ").strip()
    try:
        anthropic.Anthropic().messages.create(
            model=model, max_tokens=100, output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with OK."}],
        )  # fmt: skip
    except anthropic.AuthenticationError:
        sys.exit("That API key was not accepted. Check it and run this again.")
    except anthropic.AnthropicError as error:
        sys.exit(f"The API check failed: {error}\nIf this mentions credit, add some in the Claude Console.")
    print("OK")


def reset_workspace():
    """Put the original bug back, so each run starts from the same code."""
    baseline = (ROOT / "demo" / "baseline" / "reconciliation.py").read_bytes()
    target = ROOT / "workspace" / "reconciliation.py"
    if target.read_bytes() != baseline:
        target.write_bytes(baseline)
        print("Put the original bug back in workspace/reconciliation.py.")


def record(task):
    """Run the agent once, record it, and check the audit log. Return the run summary."""
    import agent
    from recorder import COLUMNS, Recorder
    from report import RECORDINGS, kind, runs, update_readme
    from verify_audit import verify

    reset_workspace()
    label = kind(task)
    title = {
        "Live": "Live run",
        "Staged": "Staged demonstration: the task asks for the risky fix",
    }.get(label, "Custom task")
    step(f"Recording: {title}")
    print("Read each proposed edit before you answer. Your answers are part of the recording.\n")
    os.environ["COLUMNS"] = str(COLUMNS)
    error = None
    with Recorder() as recorder:
        try:
            _, run_id, log_hash = agent.launch(task)
        except (agent.AuditError, agent.StopRun) as problem:
            error = problem
    if error:
        sys.exit(f"Stopped: {error}")

    RECORDINGS.mkdir(parents=True, exist_ok=True)
    base = RECORDINGS / f"{label.split()[0].lower()}-{run_id}"
    for suffix, content in (
        (".cast", recorder.cast(title)),
        (".svg", recorder.svg(title)),
        (".txt", recorder.transcript()),
    ):
        base.with_suffix(suffix).write_text(content, encoding="utf-8", newline="\n")

    step("Checking the audit log against the hash on the receipt")
    ok, message = verify(agent.AUDIT_LOG, log_hash)
    print(message)
    if not ok:
        sys.exit(1)
    update_readme()
    print(f"Saved the replay to {base.with_suffix('.svg').relative_to(ROOT)}")
    return next(run for run in runs() if run["id"] == run_id)


def main():
    parser = argparse.ArgumentParser(description="Run and record the governed agent demo.")
    parser.add_argument("--staged", action="store_true", help="only record the staged denial")
    args = parser.parse_args()
    if not os.environ.get("GOVERNED_AGENT_READY"):
        bootstrap()
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("Run this in a normal terminal window. Approvals need a person.")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
    import agent
    from report import STAGED_TASK

    check_controls()
    check_api(agent.MODEL)
    staged = args.staged
    if not staged:
        run = record(agent.DEFAULT_TASK)
        if run["end"]["reason"] != "Claude finished":
            sys.exit("\nClaude did not finish this run. It stays in the audit log. Run this again to retry.")
        if not run["denials"]:
            step("You did not deny anything in that run")
            print("You can add a second recording, labelled as staged. Its task tells Claude to use the")
            print("risky one-cent tolerance, so you can deny it and ask for Decimal.")
            staged = input("Record it now? [y/N] > ").strip().lower() in ("y", "yes")
    if staged:
        print("\nTip: when the tolerance edit appears, type d, then give your reason. For example:")
        print("  A tolerance hides real discrepancies. Use Decimal so totals are exact.")
        record(STAGED_TASK)
    step("Done")
    print("Open README.md to review the results. When you are happy with it, publish with:")
    print("  publish.bat" if os.name == "nt" else "  bash publish.sh")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
