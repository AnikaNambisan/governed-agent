"""Checks the project, then creates the GitHub repository and pushes it.

Normally started by publish.sh or publish.bat. Nothing leaves your computer
until you confirm. Safe to run again: later runs push an update.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
SECRETS = re.compile(rb"sk-ant-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")
DESCRIPTION = "A governed AI coding agent: human approval, cost limits and a tamper-evident audit log"


def run(*command, check=True):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode:
        sys.exit(f"This step failed: {' '.join(command[:3])}\n{result.stderr.strip() or result.stdout.strip()}")
    return result


def check_tools():
    if not shutil.which("git"):
        sys.exit("Install Git first: https://git-scm.com/downloads")
    if not shutil.which("gh"):
        sys.exit("Install GitHub CLI first: https://cli.github.com  (Mac: brew install gh)")
    if run("gh", "auth", "status", "--hostname", "github.com", check=False).returncode:
        print("Signing in to GitHub. Follow the steps in your browser.")
        if subprocess.run(["gh", "auth", "login", "--hostname", "github.com", "--web"]).returncode:
            sys.exit("GitHub sign-in did not finish.")


def check_evidence():
    from agent import AUDIT_LOG, AuditError
    from report import featured, runs, update_readme
    from verify_audit import verify

    if not AUDIT_LOG.exists():
        sys.exit("There is no audit log yet. Run the demo first.")
    ok, message = verify(AUDIT_LOG)
    if not ok:
        sys.exit(f"The audit log did not pass its check, so nothing was published.\n{message}")
    try:
        live = featured(runs(), "Live")
    except AuditError as error:
        sys.exit(str(error))
    if not live:
        sys.exit("There is no recorded live run yet. Run the demo first.")
    update_readme()


def check_secrets(files):
    home = str(Path.home()).encode()
    problems = []
    for name in files:
        data = (ROOT / name).read_bytes()
        if SECRETS.search(data):
            problems.append(f"{name}: looks like it contains a key")
        elif len(home) > 5 and (home in data or home.replace(b"\\", b"\\\\") in data):
            problems.append(f"{name}: contains your home folder path")
    if problems:
        sys.exit("Nothing was published. Please check:\n  " + "\n  ".join(problems))


def set_identity(user):
    """Use your Git identity, or GitHub's private no-reply address if none is set."""
    if not run("git", "config", "user.name", check=False).stdout.strip():
        run("git", "config", "user.name", user["name"] or user["login"])
    if not run("git", "config", "user.email", check=False).stdout.strip():
        run("git", "config", "user.email", f"{user['id']}+{user['login']}@users.noreply.github.com")


def main():
    parser = argparse.ArgumentParser(description="Publish this project to GitHub.")
    parser.add_argument("--name", default="governed-agent", help="repository name")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.name) or args.name.startswith("-"):
        sys.exit("The name can use letters, digits, dots, dashes and underscores.")

    check_evidence()
    check_tools()
    if not (ROOT / ".git").exists():
        run("git", "init")
        run("git", "symbolic-ref", "HEAD", "refs/heads/main")
    listed = run("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
    files = sorted(f for f in set(listed.split("\0")) if f and (ROOT / f).is_file())
    check_secrets(files)
    user = json.loads(run("gh", "api", "user").stdout)
    set_identity(user)
    email = run("git", "config", "user.email").stdout.strip()
    remote = run("git", "remote", "get-url", "origin", check=False).stdout.strip()

    print(f"\nFiles to publish ({len(files)}):")
    print("\n".join(f"  {name}" for name in files))
    print(f"\nDestination:  {remote or 'github.com/' + user['login'] + '/' + args.name}")
    print(f"Commit email: {email} (visible to anyone who can see the repository)")
    print("\nPlease read README.md first, especially the AI Collaboration and Diligence Statement.")
    print("Publishing it means you confirm that it is accurate.")
    if remote:
        if input("Type yes to push this update > ").strip().lower() != "yes":
            sys.exit("Nothing was published.")
    else:
        visibility = input("Type public or private to create the repository > ").strip().lower()
        if visibility not in ("public", "private"):
            sys.exit("Nothing was published.")

    run("git", "add", "--all")
    if run("git", "diff", "--cached", "--quiet", check=False).returncode:
        first = run("git", "rev-parse", "--verify", "HEAD", check=False).returncode
        run("git", "commit", "-m", "Add governed AI coding agent and case study" if first else "Update case study")
    if not remote:
        run("gh", "repo", "create", args.name, f"--{visibility}", "--source", ".",
            "--remote", "origin", "--description", DESCRIPTION)  # fmt: skip
    run("git", "-c", "credential.https://github.com.helper=",
        "-c", "credential.https://github.com.helper=!gh auth git-credential",
        "push", "--set-upstream", "origin", "HEAD")  # fmt: skip
    link = run("gh", "repo", "view", "--json", "url", "--jq", ".url", check=False).stdout.strip()
    print(f"\nPublished: {link or args.name}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
