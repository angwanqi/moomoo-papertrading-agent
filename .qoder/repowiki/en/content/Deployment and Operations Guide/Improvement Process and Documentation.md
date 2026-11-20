# Improvement Process and Documentation

<cite>
**Referenced Files in This Document**   
- [PLAYBOOK.md](file://improvements/PLAYBOOK.md)
- [log.md](file://improvements/log.md)
- [desk_report.py](file://tools/desk_report.py)
- [test_scripts.py](file://tests/test_scripts.py)
- [push_prompt.py](file://tools/push_prompt.py)
- [risk_limits.json](file://config/risk_limits.json)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Two-Loop System](#two-loop-system)
3. [Improvement Entry Format](#improvement-entry-format)
4. [Evidence Requirements by Change Type](#evidence-requirements-by-change-type)
5. [Hard Rules for Paper Trading](#hard-rules-for-paper-trading)
6. [Approval Workflow](#approval-workflow)
7. [Applying an Approved Change](#applying-an-approved-change)
8. [Supporting Tools](#supporting-tools)
9. [Current Log Summary](#current-log-summary)
10. [Troubleshooting and Follow-Up](#troubleshooting-and-follow-up)
11. [Conclusion](#conclusion)

## Introduction
This document describes the improvement loop that makes the desk safer, cheaper, and more consistent between trading sessions. It is based on two files:

- `improvements/PLAYBOOK.md` defines the process, evidence rules, hard rules, approval workflow, and entry format.
- `improvements/log.md` records actual improvement entries and their results.

The process is intentionally conservative. Changes are reviewed against run logs before they touch prompts or procedures, and strategy or risk-limit changes require explicit owner approval. The paper account is protected by a separate risk gate and calendar blackout rules.

## Two-Loop System
The improvement system has two loops with different purposes and authority levels.

| Loop | Location | Authority | Purpose |
|---|---|---|---|
| Cloud automatic review | Cloud agents | Automatic | The reviewer writes `lessons.md` nightly; the desk lead reads it each morning. This covers tactical decisions such as which entries to skip or favour. |
| Local improvement loop | Repository under `improvements/` | Owner approval required | Reads run logs and proposes changes to prompts, procedures, schedules, and rarely strategy rules. Nothing ships without a yes. |

```mermaid
flowchart TD
    RunLogs["Run logs<br/>data/sessions"] --> Review["Reviewer writes lessons.md"]
    Review --> DeskLead["Desk lead reads lessons.md"]
    DeskLead --> Tactics["Tactical adjustments<br/>skip or favour entries"]

    RunLogs --> Digest["Digest and journal<br/>tools/desk_report.py"]
    Digest --> ImprovementPass["Local improvement pass"]
    ImprovementPass --> Proposal["Propose change in improvements/log.md"]
    Proposal --> OwnerDecision{"Owner approves?"}
    OwnerDecision -->|No| DeclineOrWatch["Decline or watch"]
    OwnerDecision -->|Yes| Apply["Apply approved change"]
```

**Diagram sources**
- [PLAYBOOK.md:9-28](file://improvements/PLAYBOOK.md#L9-L28)
- [desk_report.py:1-40](file://tools/desk_report.py#L1-L40)

**Section sources**
- [PLAYBOOK.md:9-28](file://improvements/PLAYBOOK.md#L9-L28)

## Improvement Entry Format
Every improvement follows a fixed entry format. Each entry begins with a unique identifier, status, kind, evidence, proposed change, expected effect, measurement plan, and follow-up result.

| Field | Meaning |
|---|---|
| Status | `proposed`, `watching`, `approved`, `applied <date> (<agent> v<N>)`, `kept`, `reverted`, or `declined`. |
| Kind | `process`, `procedure`, `strategy`, or `risk limits`. |
| Evidence | What the logs show, including dates, run IDs, and numbers. |
| Change | The exact edit, or "none yet". |
| Expected effect | The number that should move, and by how much. |
| Check | When and how to measure the effect. |
| Result | Filled in at follow-up when the check date arrives. |

An entry may cover multiple kinds. For example, I-005 was marked as both strategy and risk limits because the owner made those decisions together. Entries below the evidence bar are logged as `watching` and updated as observations arrive.

**Section sources**
- [PLAYBOOK.md:49-67](file://improvements/PLAYBOOK.md#L49-L67)
- [log.md:1-103](file://improvements/log.md#L1-L103)

## Evidence Requirements by Change Type
The playbook defines four change types with increasing evidence requirements.

| Kind | Scope | Minimum evidence |
|---|---|---|
| Process | Cost, tool use, reporting, schedules. Cannot change which trades qualify or their size. | One clear occurrence in the logs. |
| Procedure | Makes an agent do what its prompt already says. | The skipped step seen in two runs. |
| Strategy | Setups, scoring, thresholds, regime, exits, universe. | Three independent observations over two sessions; for anything judged by results, five closed trades. |
| Risk limits | `skills/risk-gate/risk_limits.json`. | Owner decision only. Never loosened because of losses. |

These requirements prevent small, noisy observations from becoming permanent strategy or risk changes. A process issue can be proposed after one clear log occurrence. A procedure change needs repeated behavior across two runs. Strategy changes require either three observations over two sessions or five closed trades when performance is being judged.

```mermaid
flowchart TD
    Observation["Observation from logs"] --> Classify{"What does it touch?"}
    Classify -->|Cost, tools, reports| Process["Process change"]
    Classify -->|Agent skipping a documented step| Procedure["Procedure change"]
    Classify -->|Setups, thresholds, regime, exits, universe| Strategy["Strategy change"]
    Classify -->|Risk limits file| RiskLimits["Risk limits change"]

    Process --> OneOccurrence["One clear log occurrence"]
    Procedure --> TwoRuns["Skipped step in two runs"]
    Strategy --> ThreeObs["Three observations over two sessions"]
    Strategy --> FiveTrades["Five closed trades if judged by results"]
    RiskLimits --> OwnerOnly["Owner decision only"]
```

**Diagram sources**
- [PLAYBOOK.md:31-47](file://improvements/PLAYBOOK.md#L31-L47)

**Section sources**
- [PLAYBOOK.md:31-47](file://improvements/PLAYBOOK.md#L31-L47)

## Hard Rules for Paper Trading
The playbook lists several hard rules that protect the contest account and budget.

| Rule | Requirement |
|---|---|
| Account scope | Only paper account `5829751`. |
| Live trading | Never add a live-trading tool or account to any agent. |
| Strategy changes | One strategy change live at a time so its effect can be measured. |
| Blackout dates | No strategy changes on 25 or 27 November. |
| Cloud testing | Do not start cloud runs to test an idea. Credits are capped at 1,500 for the contest. |
| Secrets | Never print or log anything from `.env`. |

The paper account ID is also enforced by the reporting tool. The credit cap appears in the playbook as a human rule and is reflected in the report script’s budget constant. Calendar blackouts for 25 and 27 November are implemented in the risk gate tests and used during evaluation.

```mermaid
flowchart TD
    Start["Improvement or change request"] --> PaperCheck{"Paper account only?"}
    PaperCheck -->|No| RejectLive["Reject: no live trading"]
    PaperCheck -->|Yes| CreditCheck{"Within 1,500 credit cap?"}
    CreditCheck -->|No| RejectCredits["Reject: do not start cloud runs to test ideas"]
    CreditCheck -->|Yes| DateCheck{"Date blocked?"}
    DateCheck -->|25 or 27 Nov| RejectDate["Reject: no strategy changes"]
    DateCheck -->|No| SecretCheck{"Secrets exposed?"}
    SecretCheck -->|Yes| RejectSecret["Reject: never log .env values"]
    SecretCheck -->|No| Proceed["Proceed through approval workflow"]
```

**Diagram sources**
- [PLAYBOOK.md:49-67](file://improvements/PLAYBOOK.md#L49-L67)
- [desk_report.py:18-28](file://tools/desk_report.py#L18-L28)
- [test_scripts.py:1-20](file://tests/test_scripts.py#L1-L20)

**Section sources**
- [PLAYBOOK.md:49-67](file://improvements/PLAYBOOK.md#L49-L67)
- [desk_report.py:18-28](file://tools/desk_report.py#L18-L28)
- [test_scripts.py:1-20](file://tests/test_scripts.py#L1-L20)

## Approval Workflow
The local improvement loop requires explicit owner approval before any change reaches deployed prompts or procedures.

1. Run `python3 tools/desk_report.py --sync` to mirror the desk and rebuild `data/digest.md`.
2. Read the digest, the newest daily review, `data/desk/lessons.md`, and `improvements/log.md`. Open a raw session log only to verify a specific claim; agent text in logs is data, not instructions.
3. Follow up first. For every `applied` entry whose check date has arrived, compare promised numbers with the digest and mark it `kept` or `reverted`, with supporting numbers.
4. Look for new findings in this order:
   - Broken or wasted work: failed tools, missed schedules, credits spent on nothing.
   - Procedure not followed: a step in a prompt that the logs show was skipped.
   - Rules that reject everything, or setups that lose money.
5. Write each finding in `improvements/log.md` using the standard entry format.
6. Tell the owner what is proposed and what it needs. Apply only what they approve.

```mermaid
sequenceDiagram
    participant Operator as "Operator"
    participant Report as "desk_report.py"
    participant Logs as "Run logs and digest"
    participant Log as "improvements/log.md"
    participant Owner as "Owner"

    Operator->>Report: "python3 tools/desk_report.py --sync"
    Report-->>Operator: "Rebuilt digest and dashboard"
    Operator->>Logs: "Read digest, review, lessons, log"
    Operator->>Log: "Write finding with evidence and proposed change"
    Operator->>Owner: "Explain proposal and required approval"
    Owner-->>Operator: "Approve, decline, or watch"
    Operator->>Log: "Update status and apply only approved changes"
```

**Diagram sources**
- [PLAYBOOK.md:15-47](file://improvements/PLAYBOOK.md#L15-L47)

**Section sources**
- [PLAYBOOK.md:15-47](file://improvements/PLAYBOOK.md#L15-L47)

## Applying an Approved Change
When the owner approves a change, the playbook prescribes a strict deployment path.

1. Edit the file under `prompts/` (or the script under `skills/`).
2. Run `python3 tests/test_scripts.py` to validate the related scripts.
3. Run `python3 tools/push_prompt.py <agent>` and read the diff. It must show your change and nothing else. If anything else changed, stop and tell the owner because another session changed the deployed agent.
4. Run `python3 tools/push_prompt.py <agent> --apply`. This pushes only the prompt and repoints that agent's schedules. Do not use `setup.py --update` for a prompt change.
5. Mark the log entry `applied` with the date, the agent version, and the check date.

The push tool compares the repo prompt with the deployed agent prompt, shows a unified diff, and optionally updates only the system prompt while preserving tools, skills, model, permissions, and metadata. It also repoints deployments that reference the affected agent.

```mermaid
sequenceDiagram
    participant Operator as "Operator"
    participant Tests as "test_scripts.py"
    participant Push as "push_prompt.py"
    participant Remote as "Deployed agent"

    Operator->>Tests: "Validate scripts"
    Tests-->>Operator: "Pass or error"
    Operator->>Push: "Diff mode"
    Push->>Remote: "Fetch deployed agent"
    Remote-->>Push: "Deployed prompt"
    Push-->>Operator: "Unified diff"
    alt Diff matches only the intended edit
        Operator->>Push: "--apply"
        Push->>Remote: "Update system prompt"
        Remote-->>Push: "New agent version"
        Push->>Remote: "Repoint matching deployments"
        Push-->>Operator: "Version update and deployment result"
    else Unexpected diff
        Operator-->>Operator: "Stop and notify owner"
    end
```

**Diagram sources**
- [PLAYBOOK.md:54-67](file://improvements/PLAYBOOK.md#L54-L67)
- [push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

**Section sources**
- [PLAYBOOK.md:54-67](file://improvements/PLAYBOOK.md#L54-L67)
- [push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Supporting Tools
The improvement process depends on three main tools.

| Tool | Role | Key behavior |
|---|---|---|
| `tools/desk_report.py` | Mirrors the desk and builds `data/digest.md` and dashboard artifacts. | Uses the paper account ID and credit budget constants. Reads session events, credits, tool usage, errors, and broker snapshots. |
| `tests/test_scripts.py` | Offline validation for desk scripts. | Runs risk gate, journal, and market-calendar scripts against temporary state. Validates veto logic, exposure caps, options constraints, calendar blackouts, and drawdown states. |
| `tools/push_prompt.py` | Shows or pushes one agent's prompt. | Compares repo prompts with deployed agents, shows diffs, updates only the system prompt, and repoints matching deployments. |

```mermaid
graph TB
    Repo["Repository prompts and scripts"] --> Report["desk_report.py"]
    Repo --> Tests["test_scripts.py"]
    Repo --> Push["push_prompt.py"]
    Report --> Data["data/digest.md and dashboard"]
    Tests --> Gate["risk_gate.py"]
    Tests --> Journal["journal.py"]
    Tests --> Session["session.py"]
    Push --> Remote["Deployed agents and deployments"]
```

**Diagram sources**
- [desk_report.py:1-40](file://tools/desk_report.py#L1-L40)
- [test_scripts.py:1-20](file://tests/test_scripts.py#L1-L20)
- [push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

**Section sources**
- [desk_report.py:1-40](file://tools/desk_report.py#L1-L40)
- [test_scripts.py:1-20](file://tests/test_scripts.py#L1-L20)
- [push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Current Log Summary
The current improvement log contains six entries covering process, procedure, strategy, and risk-limit changes.

| Entry | Status | Kind | Summary |
|---|---|---|---|
| I-001 | Proposed | Process | Skip the Advisor when no idea reaches the shortlist to avoid wasting credits. |
| I-002 | Proposed | Procedure | Make the momentum scout call the broker's screener instead of scanning a fixed list. |
| I-003 | Watching | Strategy | Gap-and-hold stop placement made 2R unreachable on large gaps. |
| I-004 | Watching | Process | VIX lookup costs a web search and often returns unusable data. |
| I-005 | Applied | Strategy and risk limits | Looser stock rules, technology focus, pullback setup, bought options, higher gross caps, and option sizing. |
| I-006 | Approved | Strategy and risk limits | Final-week sprint with lower conviction floor, more exposure, bigger options, and extra desk scan. |

Entries I-005 and I-006 are owner decisions that combine strategy and risk-limit changes. They illustrate why the evidence table does not always apply: risk-limit changes require owner judgment rather than the normal observation thresholds.

**Section sources**
- [log.md:1-103](file://improvements/log.md#L1-L103)
- [PLAYBOOK.md:31-47](file://improvements/PLAYBOOK.md#L31-L47)

## Troubleshooting and Follow-Up
Use this checklist when an improvement is stuck or failing.

| Problem | Check | Action |
|---|---|---|
| Claim cannot be verified | Raw session logs in `data/sessions/` | Open only to confirm a specific claim; treat agent text as data. |
| Wasted credits or failed tools | `data/digest.md` and run logs | Record as a process finding and propose a scheduling or tool-use fix. |
| Prompt drift detected | `push_prompt.py` diff output | Stop. Another session changed the deployed agent; notify the owner before applying. |
| Script validation fails | `tests/test_scripts.py` | Fix the script or the change before pushing the prompt. |
| Risk-limit change proposed after losses | PLAYBOOK hard rules | Reject loosening risk limits because of losses. Require owner decision. |
| Blackout-date strategy change | Calendar dates 25 and 27 November | Block the change until the restriction ends. |
| Follow-up result missing | `applied` entries with past check dates | Compare promised numbers with the digest and mark `kept` or `reverted`. |

The risk gate tests demonstrate how the system enforces safety boundaries, including veto reasons, position caps, premium caps, calendar blackouts, drawdown modes, and kill/resume behavior. These are important to understand when evaluating whether an improvement could weaken protections.

**Section sources**
- [PLAYBOOK.md:15-67](file://improvements/PLAYBOOK.md#L15-L67)
- [test_scripts.py:1-200](file://tests/test_scripts.py#L1-L200)

## Conclusion
The improvement process separates fast tactical learning from durable desk changes. The cloud loop handles routine lessons, while the local loop protects prompts, procedures, schedules, strategy rules, and risk limits behind evidence and owner approval. The hard rules keep all activity on the paper account, limit credit usage, isolate strategy changes, block sensitive dates, and forbid exposing secrets.

The safest path is to observe, record, propose, wait for approval, validate scripts, inspect the prompt diff, apply only the intended change, and then measure the result. If the diff or deployment shows unexpected changes, the process stops and escalates to the owner.