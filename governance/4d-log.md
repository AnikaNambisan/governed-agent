# 4D AI Fluency governance log

Decisions are recorded as they are made, using the four Ds: Delegation,
Description, Discernment and Diligence.

**Roles:** Anika is architect and auditor. Claude is engineer.
**Written by:** Claude, from Anika's instructions in the working session. Anika reviews it.

## Decisions

| ID | Date | 4D | Decision | Proposed by | Decided by | Reason |
|---|---|---|---|---|---|---|
| D-01 | 2026-12-24 | Delegation | Human owns requirements, thresholds, UX, edge-case testing and sign-off. Claude owns implementation, test scenario, README and deployment automation. | Anika | Anika | Keeps accountability with a person |
| D-02 | 2026-12-24 | Description | Build in four loops, with human review between them | Anika | Anika | Avoids generating everything at once |
| D-03 | 2026-12-24 | Diligence | Agent can edit `reconciliation.py` only; test files are read-only | Claude | Anika | Segregation of duties: the agent cannot weaken its own tests |
| D-04 | 2026-12-24 | Diligence | Audit log is hash-chained and called "tamper-evident", not "immutable" | Claude | Anika | A local file cannot be made immutable |
| D-05 | 2026-12-24 | Description | Default limits are **10 turns and $0.25** per run | Claude proposed 15 and $0.50 | **Anika overrode** | Demonstrates stricter cost governance |
| D-06 | 2026-12-24 | Delegation | Tests run automatically, but only on baseline or human-approved code | Claude | Anika | Avoids alert fatigue |
| D-07 | 2026-12-24 | Diligence | Docker mode is optional; README must document what each mode contains | Claude | Anika, who made the README section a requirement | Makes the boundaries of each mode explicit |
| D-08 | 2026-12-24 | Discernment | Demo centres on a human denying a tolerance-based fix in favour of `Decimal` | Claude | Anika | Shows human judgement steering the result |
| D-09 | 2026-12-24 | Diligence | README states that the gap in the workspace tests is deliberate (was P-01) | Claude | Anika | Reviewers see the exact audit blind spot |
| D-10 | 2026-12-24 | Diligence | Publish the real run as it happens. If Claude chooses `Decimal` immediately, add a second, clearly labelled demonstration of a human denial (was P-02) | Claude | Anika | Authenticity over staging |
| D-11 | 2026-12-24 | Diligence | Keep the 10-turn and $0.25 limits after Claude warned that 10 turns is tight | Anika | Anika | Confirms D-05 |
| D-12 | 2026-12-24 | Diligence | The harness runs an independent control check after Claude finishes, and only offers sign-off if it passes (was P-03) | Claude | Anika | Passing unit tests does not prove financial accuracy |
| D-13 | 2026-12-24 | Description | Present the project as an independent reference implementation and designika.org case study | Anika | Anika | Clear, accurate framing |
| D-14 | 2026-12-24 | Delegation | Automate setup, recording, verification and publishing. Anika runs the live session on her own computer. | Anika | Anika | Keeps the API key and the approvals with a person |
| D-15 | 2026-12-24 | Delegation | Use one built-in recorder on every system, saving `.svg`, `.cast` and `.txt` files, instead of `asciinema` with a fallback (was P-04) | Claude | Anika | One tested path instead of two |
| D-16 | 2026-12-24 | Diligence | In the staged demonstration, the task itself tells Claude to use the one-cent tolerance. The README and the recording both label it as staged. (was P-05) | Claude | Anika | Carries out D-10 openly |

## Evidence

| Claim | How to check it |
|---|---|
| Tolerance and rounding fixes pass the workspace tests but fail the control check; `Decimal` passes both | `python -m pytest tests/test_scenario.py` |
| Each governance control works, using a scripted stand-in for Claude | `python -m pytest tests/test_governance.py` |
