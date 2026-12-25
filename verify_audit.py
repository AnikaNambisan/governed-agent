#!/usr/bin/env python3
"""Check that the audit log has not been altered.

    python verify_audit.py
    python verify_audit.py --expect HASH    # the log hash from a run's receipt

The chain alone exposes edited, removed or reordered entries. It cannot expose
entries cut from the end, or a log rewritten from scratch. Comparing against a
hash you saved elsewhere does.
"""

import argparse
import sys

from agent import AUDIT_LOG, AuditError, read_chain


def verify(path, expected=None):
    """Return (ok, message)."""
    try:
        entries = read_chain(path)
    except (AuditError, OSError) as error:
        return False, f"FAILED: {error}"
    if not entries:
        return False, "FAILED: the log is empty"
    runs = len({e["run_id"] for e in entries})
    summary = f"{len(entries)} entries, {runs} run(s), last hash {entries[-1]['hash']}"
    if expected is None:
        return True, f"OK: chain is intact. {summary}\nNo saved hash was given, so a full rewrite would not show."
    for entry in entries:
        if entry["hash"] == expected.strip().lower():
            return True, f"OK: unchanged up to entry {entry['seq']}, which matches your saved hash. {summary}"
    return False, "FAILED: your saved hash is not in this log, so it was cut short or rewritten"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the audit log.")
    parser.add_argument("path", nargs="?", default=AUDIT_LOG)
    parser.add_argument("--expect", metavar="HASH", help="log hash saved from a receipt")
    args = parser.parse_args()
    ok, message = verify(args.path, args.expect)
    print(message)
    sys.exit(0 if ok else 1)
