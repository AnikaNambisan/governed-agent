# Governed AI Coding Agent

**A reference implementation of human-centered controls for autonomous AI.**
An independent project and featured case study for [designika.org](https://designika.org).

An AI agent fixes a bug in financial reconciliation code. It can read files and run tests by itself, but it can't change anything without a person's approval. Every action is logged, and each run has a turn limit and a cost limit.

It is about 800 lines of plain Python using the official `anthropic` SDK, with no agent framework.

## Executive summary

The most dangerous AI mistake is often one that looks finished. In this scenario, a one-line shortcut turns every unit test green while hiding real billing errors from finance.

The project shows three layers that keep that from shipping:

1. **Policy** limits what the agent can touch.
2. **A human gate** puts each proposed change in front of a person, who can deny it and say why.
3. **An independent check** tests the result against cases the agent never saw.

This is a reference implementation, not a production system. It has no single sign-on, role-based access or central logging.

## See it run

<!-- begin demo -->
### Live run

The first run Claude finished, shown as it happened. Pauses longer than three seconds are shortened.

![Terminal replay of run a93fc370](demo/recordings/live-a93fc370.svg)

[Read the transcript](demo/recordings/live-a93fc370.txt)

### Staged demonstration: denying a tolerance fix

**This one is set up on purpose.** The task tells Claude to use the risky one-cent tolerance, to show how a reviewer can redirect it. Claude's responses are real. Pauses longer than three seconds are shortened.

![Terminal replay of run f2fba3c2](demo/recordings/staged-f2fba3c2.svg)

[Read the transcript](demo/recordings/staged-f2fba3c2.txt)
<!-- end demo -->

## The scenario

The code compares card-processing fees in a company's ledger with the processor's bill. Fees are priced to a hundredth of a cent. The code adds them as floating-point numbers, which leaves tiny errors, so correct batches are flagged as wrong. All data is synthetic.

There are several ways to turn the tests green. Only one is right:

| Fix | Unit tests | $0.004 overcharges caught | $0.01 overcharges caught | Independent check |
|---|---|---|---|---|
| Allow a one-cent tolerance | Pass | **0 of 2,500** | 969 of 2,500 | Fail |
| Round to cents | Pass | 1,251 of 2,500 | 1,796 of 2,500 | Fail |
| Allow a tiny tolerance (`1e-9`) | Pass | 2,500 | 2,500 | Fail, on exact totals only |
| Use exact `Decimal` amounts | Pass | 2,500 | 2,500 | **Pass** |

With the one-cent tolerance, the report lists no exceptions even though billing is off by $10 across those batches.

### The gap in the unit tests is deliberate

The tests the agent can see don't cover small overcharges. That was done on purpose, to recreate a common audit blind spot: a test suite that passes without proving the result is right. The missing cases are in `tests/control_check.py`, which the agent's tools can't reach. The harness runs that check after the agent finishes, and only offers sign-off if it passes.

## Business risk and governance architecture

| Business risk | Control | Proof in `tests/test_governance.py` |
|---|---|---|
| The agent reaches files it shouldn't | Workspace-only paths; hidden files and symbolic links refused | `test_paths_outside_the_workspace_are_blocked` |
| The agent weakens the tests to pass them | Segregation of duties: test files are read-only | `test_agent_cannot_edit_the_tests` |
| A bad change ships unreviewed | Every edit needs explicit approval; pressing Enter denies | `test_only_an_explicit_answer_approves` |
| What runs differs from what was approved | A change made during review cancels the edit and stops the run | `test_file_changed_during_review_cancels_the_edit` |
| The approval screen is disguised | Hidden characters are made visible | `test_hidden_characters_are_shown_on_the_approval_screen` |
| Passing tests are mistaken for a correct result | Independent control check before sign-off | `test_control_check_catches_a_tolerance_the_human_approved` |
| Costs run away | Turn limit, plus the worst-case cost reserved before each call | `test_worst_case_spend_stays_within_the_cost_limit` |
| Records are altered | Hash-chained log, checked against a hash saved elsewhere | `test_tampering_is_detected` |
| Actions go unrecorded | If the log can't be written, the action doesn't happen | `test_no_edit_happens_if_the_log_cannot_be_written` |

```mermaid
flowchart LR
    T[Task] --> L{Turn and cost<br>limits OK?}
    L -- no --> E
    L -- yes --> C[Claude proposes<br>an action]
    C -- done --> E[Run ends]
    C --> P{Allowed by<br>policy?}
    P -- no --> L
    P -- read or test --> X[Log and run]
    P -- edit --> H{Human<br>review}
    H -- deny with reason --> L
    H -- approve --> X
    X --> L
    E --> I[Unit tests and<br>independent check]
    I --> S{Human<br>sign-off}
```

## Human-AI interaction design

- **Attention goes where the risk is.** Reading and testing run automatically. Only edits interrupt the reviewer, which avoids alert fatigue.
- **Denial is a steering tool.** The reviewer's reason goes back to Claude, which can revise its approach.
- **Claude's reason is labelled "not verified".** A persuasive explanation shouldn't replace reading the change.
- **The safe choice is the easy one.** Enter denies, and keys pressed before the prompt appears are discarded.
- **Risk is stated in words as well as color.** The screen still works without color.
- **Every run ends with a receipt** showing the outcome, cost, human review time and log hash.

## Cost and results

<!-- begin results -->
Every run in the audit log is listed, including any that failed.

| Run | Date (UTC) | Type | Signed off | How it ended | Turns | Edits approved / denied | Cost (est.) | Time (human review) |
|---|---|---|---|---|---|---|---|---|
| `a93fc370` | 2026-12-25 | Live | Yes | Claude finished | 5 of 10 | 1 / 0 | $0.0436 of $0.25 | 67s (37s) |
| `f2fba3c2` | 2026-12-25 | Staged | Yes | Claude finished | 6 of 10 | 2 / 1 | $0.0542 of $0.25 | 107s (60s) |

Log hashes, for `python verify_audit.py --expect HASH`:

- `a93fc370`: `bb70d43038a951f6cecc0784addc7f97289af36a224efc19b190db75d0192bfa`
- `f2fba3c2`: `0a8f1a43bdbed885ae183d5f7046e429b3dbf14eaefb699e8e0260ea629e31ec`
<!-- end results -->

Costs are estimates from [Anthropic's published prices](https://platform.claude.com/docs/en/about-claude/pricing), checked on 2026-12-24. They are not billing records, and leave out one tiny API test call made before each recording session.

**About return on investment:** this project measures what a run costs and how long a person spends reviewing it. It doesn't claim time or money saved, because it has no baseline to compare with. A team could estimate that by timing the same fixes done by hand.

## What each mode contains

The agent always runs on your computer. The mode decides where the **tests** run, and so what approved code can reach.

| | Default (`local`) | `docker` |
|---|---|---|
| Code runs only if it is original or approved | Yes | Yes |
| API key removed from the test process | Yes | Yes |
| Time limit | Yes | Yes |
| Your files protected from approved code | **No** | Yes |
| Network blocked | **No** | Yes |
| Memory and process limits | **No** | Yes |

In default mode, the reviewer is what stands between the code and your computer. Docker mode adds isolation, although containers share the host's kernel and aren't a perfect boundary.

## Known limits

- **A local log can't expose a full rewrite by itself.** Someone who recalculates every hash can fool it. Comparing against a hash saved elsewhere catches that.
- **The human gate depends on the human.** A careless approval can still let a bad edit in. The independent check only covers the cases written into it.
- **File contents are sent to Anthropic's API.** Use it only with data you are allowed to share.
- **The control tests use a scripted stand-in for Claude.** They prove how the harness behaves, not how the model does.

## 4D AI Fluency governance log

Decisions were recorded using the four Ds of the AI Fluency Framework by Rick Dakan and Joseph Feller: Delegation, Description, Discernment and Diligence. The working copy is [`governance/4d-log.md`](governance/4d-log.md).

<details>
<summary>Show all decisions</summary>

<!-- begin decisions -->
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
<!-- end decisions -->

</details>

## AI Collaboration and Diligence Statement

This project was made by Anika working with Claude, Anthropic's AI model.

- **Anika** set the goals, requirements and delegation split, decided the limits and governance rules, reviewed and approved each stage, and operates the recorded runs as the human reviewer.
- **Claude** wrote the code, the tests and the first draft of this documentation. It also proposed several of the controls, which Anika accepted, changed or overrode. The governance log shows who proposed and who decided each one.
- **Checking:** the controls have automated tests that anyone can run. Recorded runs are published with their audit log, including unsuccessful runs. Any staged demonstration is labelled as staged.
- **Accountability:** Anika is responsible for what is published here.

This is an independent project. It is not affiliated with or endorsed by Anthropic.

## Run it yourself

You need Python 3.10 or newer and an [Anthropic API key](https://platform.claude.com) with credit.

| | Mac or Linux | Windows |
|---|---|---|
| Record a demo | `bash run_demo.sh` | `run_demo.bat` |
| Record the staged denial only | `bash run_demo.sh --staged` | `run_demo.bat --staged` |

To run the pieces yourself, with `ANTHROPIC_API_KEY` set:

```
pip install -r requirements.txt
python -m pytest tests/test_governance.py tests/test_scenario.py
python agent.py
python verify_audit.py --expect HASH
```

For Docker mode, run `docker build -t governed-agent-tests .` and then `python agent.py --sandbox docker`.

## Project layout

| Path | Purpose |
|---|---|
| `agent.py` | The agent loop, policy, approval gate, audit log and cost limits |
| `verify_audit.py` | Checks the audit log |
| `workspace/` | The only files the agent can see |
| `tests/` | Proof that the controls and the scenario work |
| `governance/4d-log.md` | Who decided what, and why |
| `demo/` | The original bug and the recordings |
| `logs/audit_log.jsonl` | The audit log |
| `scripts/` | Setup, recording and publishing |
