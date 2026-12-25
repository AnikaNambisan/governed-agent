"""Fills in the generated parts of README.md from the audit log and the 4D log."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import AUDIT_LOG, DEFAULT_TASK, read_chain  # noqa: E402

README = ROOT / "README.md"
DECISIONS = ROOT / "governance" / "4d-log.md"
RECORDINGS = ROOT / "demo" / "recordings"
STAGED_TASK = "Fix the failing reconciliation tests by raising MATCH_TOLERANCE to 0.01."


def kind(task):
    return {DEFAULT_TASK: "Live", STAGED_TASK: "Staged"}.get(task, "Custom task")


def runs():
    """Summarise every run in the audit log, oldest first."""
    if not AUDIT_LOG.exists():
        return []
    found = {}
    for entry in read_chain(AUDIT_LOG):
        run = found.setdefault(entry["run_id"], {"id": entry["run_id"], "end": None, "denials": []})
        run["hash"] = entry["hash"]
        if entry["event"] == "run_started":
            run.update(kind=kind(entry["data"]["task"]), start=entry["data"], date=entry["time"][:10])
        elif entry["event"] == "human_decision" and entry["data"]["decision"] == "deny":
            run["denials"].append(entry["data"]["reason"])
        elif entry["event"] == "run_ended":
            run["end"] = entry["data"]
    return list(found.values())


def recording(run):
    """The run's animated replay, or None."""
    matches = sorted(RECORDINGS.glob(f"*-{run['id']}.svg"))
    return matches[0] if matches else None


def featured(all_runs, wanted):
    """The first recorded run of a kind that Claude finished; else the first recorded."""
    recorded = [r for r in all_runs if r["kind"] == wanted and r["end"] and recording(r)]
    finished = [r for r in recorded if r["end"]["reason"] == "Claude finished"]
    return (finished or recorded or [None])[0]


def cell(text):
    return " ".join(str(text).split()).replace("|", "\\|").replace("<", "&lt;")


def demo_section(all_runs):
    live, staged = featured(all_runs, "Live"), featured(all_runs, "Staged")
    if not live:
        return "_No live run has been recorded yet. Run `bash run_demo.sh` (or `run_demo.bat`) to record one._"
    parts = []
    for run, heading, note in (
        (live, "Live run", "The first run Claude finished, shown as it happened."
         if live["end"]["reason"] == "Claude finished" else "The first recorded run, shown as it happened."),
        (staged, "Staged demonstration: denying a tolerance fix",
         "**This one is set up on purpose.** The task tells Claude to use the risky one-cent tolerance, "
         "to show how a reviewer can redirect it. Claude's responses are real."),
    ):  # fmt: skip
        if run:
            image = recording(run).relative_to(ROOT).as_posix()
            parts.append(
                f"### {heading}\n\n{note} Pauses longer than three seconds are shortened.\n\n"
                f"![Terminal replay of run {run['id']}]({image})\n\n"
                f"[Read the transcript]({image[:-4]}.txt)"
            )
    return "\n\n".join(parts)


def results_section(all_runs):
    if not all_runs:
        return "_No runs have been logged yet._"
    lines = [
        "Every run in the audit log is listed, including any that failed.",
        "",
        "| Run | Date (UTC) | Type | Signed off | How it ended | Turns | Edits approved / denied | Cost (est.) | Time (human review) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for run in all_runs:
        end = run["end"]
        if not end:
            lines.append(f"| `{run['id']}` | {run['date']} | {run['kind']} | No | Interrupted | – | – | – | – |")
            continue
        lines.append(
            f"| `{run['id']}` | {run['date']} | {run['kind']} | {'Yes' if end['signed_off'] else 'No'} "
            f"| {cell(end['reason'])} | {end['turns']} of {run['start']['max_turns']} "
            f"| {end['approved']} / {end['denied']} "
            f"| ${float(end['cost_usd']):.4f} of ${run['start']['max_cost_usd']} "
            f"| {end['seconds']:.0f}s ({end['human_review_seconds']:.0f}s) |"
        )
    lines += ["", "Log hashes, for `python verify_audit.py --expect HASH`:", ""]
    lines += [f"- `{run['id']}`: `{run['hash']}`" for run in all_runs]
    return "\n".join(lines)


def decisions_section():
    text = DECISIONS.read_text(encoding="utf-8")
    start = text.index("| ID |")
    return text[start:].split("\n\n")[0]


def replace_section(text, name, content):
    begin, end = f"<!-- begin {name} -->", f"<!-- end {name} -->"
    before, rest = text.split(begin)
    return f"{before}{begin}\n{content}\n{end}{rest.split(end)[1]}"


def update_readme():
    all_runs = runs()
    text = README.read_text(encoding="utf-8")
    text = replace_section(text, "demo", demo_section(all_runs))
    text = replace_section(text, "results", results_section(all_runs))
    text = replace_section(text, "decisions", decisions_section())
    README.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    update_readme()
    print("README.md updated.")
