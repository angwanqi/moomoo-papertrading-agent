# Deployment and Operations Guide

<cite>
**Referenced Files in This Document**
- [setup.py](file://setup.py)
- [README.md](file://README.md)
- [relay/main.py](file://relay/main.py)
- [relay/README.md](file://relay/README.md)
- [relay/Dockerfile](file://relay/Dockerfile)
- [config/risk_limits.json](file://config/risk_limits.json)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Environment Provisioning with setup.py](#environment-provisioning-with-setuppy)
4. [Agent Deployment Workflow](#agent-deployment-workflow)
5. [Skill Packaging and Upload](#skill-packaging-and-upload)
6. [Credential Management and Vault](#credential-management-and-vault)
7. [Tool Permission Lockdown](#tool-permission-lockdown)
8. [Preflight Testing](#preflight-testing)
9. [Scheduled Deployments](#scheduled-deployments)
10. [Google Cloud Run Telegram Relay Deployment](#google-cloud-run-telegram-relay-deployment)
11. [Operational Maintenance Procedures](#operational-maintenance-procedures)
12. [Performance and Cost Monitoring](#performance-and-cost-monitoring)
13. [Troubleshooting Guide](#troubleshooting-guide)
14. [Rollback Procedures](#rollback-procedures)
15. [Conclusion](#conclusion)

## Introduction
This guide covers the operational deployment of a multi-agent paper-trading desk built on Qoder Cloud Agents, Moomoo MCP tools, and a Google Cloud Run Telegram relay. It explains how `setup.py` provisions environments, memory stores, skills, agents, vaults, scheduled deployments, and the concierge session, and how the Telegram relay connects a live chat to a long-lived Qoder session.

The intended audience includes operators who will run provisioning scripts, deploy the relay, monitor scheduled runs, manage credentials, and perform maintenance without exposing secrets or trading logic in logs.

## Project Structure
At a high level, the repository contains:
- `setup.py`: Orchestrates resource creation through the Qoder public API.
- `prompts/`: Agent system prompts, including shared prompt text.
- `skills/`: Reusable skill packages for risk gating, trade journaling, market calendar awareness, and Telegram notifications.
- `config/risk_limits.json`: Centralized risk limits used by the risk-gate skill.
- `relay/`: Flask-based Telegram relay running on Google Cloud Run.
- `tests/test_scripts.py`: Offline tests for Python scripts.

```mermaid
graph TB
    Operator["Operator"]
    Setup["setup.py"]
    QoderAPI["Qoder Cloud API"]
    Environment["Environment"]
    MemoryStore["Memory Store"]
    Skills["Skills"]
    Agents["Agents"]
    Deployments["Scheduled Deployments"]
    ConciergeSession["Concierge Session"]
    TelegramRelay["Telegram Relay (Cloud Run)"]
    Telegram["Telegram Bot"]
    Firestore["Firestore State"]

    Operator --> Setup
    Setup --> QoderAPI
    QoderAPI --> Environment
    QoderAPI --> MemoryStore
    QoderAPI --> Skills
    QoderAPI --> Agents
    QoderAPI --> Deployments
    QoderAPI --> ConciergeSession
    TelegramRelay --> Telegram
    TelegramRelay --> QoderAPI
    TelegramRelay --> Firestore
```

**Diagram sources**
- [setup.py:1-237](file://setup.py#L1-L237)
- [relay/main.py:1-244](file://relay/main.py#L1-L244)
- [relay/README.md:1-116](file://relay/README.md#L1-L116)

**Section sources**
- [README.md:1-163](file://README.md#L1-L163)

## Environment Provisioning with setup.py
`setup.py` is the primary operations script. It reads environment variables, calls the Qoder public API, records created resource identifiers in `ids.json`, and supports idempotent runs through existing identifier checks.

Key responsibilities:
- Validate required configuration such as the Qoder personal access token.
- Create a cloud environment with required Python packages.
- Create a memory store for persistent desk state.
- Package and upload each skill.
- Optionally create a vault for MCP bearer tokens.
- Build agent payloads with toolsets, skills, MCP server attachments, and coordinator relationships.
- Register cron-based deployments for morning, midday, pre-close, end-of-day, and special half-day sessions.
- Create the long-lived concierge session for Telegram operations.

Important environment variables:
| Variable | Purpose | Required |
|---|---|---|
| `QODER_PAT` | Personal access token for the Qoder public API | Yes, unless using dry-run |
| `MOOMOO_MCP_URL` | URL of the Moomoo MCP server | Optional; creates agents without broker access if unset |
| `MOOMOO_MCP_TOKEN` | Bearer token stored in a Qoder vault | Optional |
| `MOOMOO_TOOLS` | Comma-separated list of all Moomoo MCP tool names | Optional |
| `MOOMOO_ORDER_TOOLS` | Comma-separated list of order-changing tools | Optional |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token attached to agents and sessions | Optional |
| `TELEGRAM_CHAT_ID` | Allowed chat ID for Telegram notifications and relay | Optional |
| `MODEL_LEAD` | Default model name for lead-style agents | Optional; defaults to `ultimate` |
| `MODEL_WORKER` | Default model name for worker-style agents | Optional; defaults to `auto` |

Provisioning sequence:
1. Load or initialize `ids.json`.
2. Check that `QODER_PAT` is present when not running dry-run.
3. Warn if `MOOMOO_MCP_URL` is missing.
4. Create an environment named `trading-desk`.
5. Create a memory store named `trading-desk-state`.
6. Iterate through the four skills and upload only those not already recorded.
7. Create a vault and attach MCP credentials when both the MCP URL and token are provided.
8. Construct and create agents with appropriate tool permissions and skills.
9. Register scheduled deployments with New York time zone cron expressions.
10. Create the concierge session with the same environment, memory store, vault, and environment variables.

```mermaid
flowchart TD
    Start(["setup.py start"]) --> CheckPAT["Check QODER_PAT unless dry-run"]
    CheckPAT --> CheckMCP["Warn if MOOMOO_MCP_URL is missing"]
    CheckMCP --> EnsureEnv["Create environment if absent"]
    EnsureEnv --> EnsureMemory["Create memory store if absent"]
    EnsureMemory --> UploadSkills["Upload missing skills"]
    UploadSkills --> MaybeVault["Create vault and MCP credential if configured"]
    MaybeVault --> BuildAgents["Build agent payloads"]
    BuildAgents --> CreateAgents["Create or update agents"]
    CreateAgents --> CreateDeployments["Create scheduled deployments"]
    CreateDeployments --> CreateConcierge["Create concierge session"]
    CreateConcierge --> End(["Done"])
```

**Diagram sources**
- [setup.py:31-120](file://setup.py#L31-L120)
- [setup.py:121-237](file://setup.py#L121-L237)

**Section sources**
- [setup.py:1-237](file://setup.py#L1-L237)

## Agent Deployment Workflow
The script defines six agents with different roles:
- `catalyst-scout`: Gap-and-hold research with read-only broker exposure.
- `momentum-scout`: Trend breakout research with read-only broker exposure.
- `trader`: Risk-gated execution, position management, and limited trade capability.
- `desk-lead`: Coordinator agent that delegates to scouts and may include an advisor.
- `reviewer`: End-of-day reconciliation and reporting with read-only broker exposure.
- `concierge`: Long-lived operator-facing agent behind the Telegram relay.

Each agent payload includes:
- A display name and description.
- A model selection based on role.
- Built-in tools such as Bash, Read, Write, WebSearch, WebFetch, and DeliverArtifacts.
- Custom skills loaded from uploaded skill identifiers.
- Optional MCP server attachment when `MOOMOO_MCP_URL` is set.
- Tool permission policies derived from whether the agent may place orders.

The `desk-lead` agent is constructed as a coordinator with child agents and an advisor reference. The child agents use their recorded IDs and version references so the coordinator can invoke them.

```mermaid
classDiagram
    class DeskLead {
        +coordinator
        +children
        +advisor
    }
    class CatalystScout {
        +research
        +read_only_broker
    }
    class MomentumScout {
        +research
        +read_only_broker
    }
    class Trader {
        +risk_gate
        +execution
        +position_management
    }
    class Reviewer {
        +reconciliation
        +reporting
        +read_only_broker
    }
    class Concierge {
        +operator_commands
        +long_lived_session
    }

    DeskLead --> CatalystScout : "delegates"
    DeskLead --> MomentumScout : "delegates"
    DeskLead --> Trader : "coordinates"
    DeskLead --> Reviewer : "invokes"
    Concierge --> DeskLead : "operator channel"
```

**Diagram sources**
- [setup.py:78-115](file://setup.py#L78-L115)
- [setup.py:116-156](file://setup.py#L116-L156)

**Section sources**
- [setup.py:78-156](file://setup.py#L78-L156)

## Skill Packaging and Upload
Four skills are packaged as ZIP archives and uploaded to Qoder:
- `risk-gate`: Enforces sizing, daily loss halt, drawdown response, kill switch, and fill audit.
- `trade-journal`: Maintains decision logs, fill logs, equity snapshots, metrics, and dashboard artifacts.
- `market-calendar`: Provides session timing, holiday awareness, half-day handling, and minutes-to-close data.
- `telegram-notify`: Sends one-line Telegram notifications.

The packaging process walks each skill directory, skips compiled files, and writes the package under a folder matching the skill name. The resulting file is uploaded with MIME type `application/zip`. After a successful upload, the returned skill ID is remembered in `ids.json` and later referenced when building agent payloads.

```mermaid
flowchart TD
    Start(["For each skill"]) --> WalkDir["Walk skill directory"]
    WalkDir --> FilterFiles["Skip .pyc and non-code artifacts"]
    FilterFiles --> ZipPackage["Write ZIP under skill folder path"]
    ZipPackage --> Upload["POST /skills with multipart ZIP"]
    Upload --> RecordID{"Upload success?"}
    RecordID -->|Yes| Save["Save skill ID in ids.json"]
    RecordID -->|No| Fail["Stop with HTTP error"]
```

**Diagram sources**
- [setup.py:157-200](file://setup.py#L157-L200)

**Section sources**
- [setup.py:157-200](file://setup.py#L157-L200)

## Credential Management and Vault
When `MOOMOO_MCP_URL` and `MOOMOO_MCP_TOKEN` are both present, `setup.py` creates a vault named for the Moomoo paper trading MCP. It then posts a static bearer credential containing the MCP URL and token. In dry-run mode, the token value is redacted to avoid leaking secrets into printed output.

The vault ID is stored alongside other resource IDs. Scheduled deployments and the concierge session receive the vault through `vault_ids`, allowing agents to resolve MCP authentication at runtime without embedding tokens in environment variables.

Operational notes:
- Rotate `MOOMOO_MCP_TOKEN` by updating the vault credential rather than editing deployed environment variables.
- Keep the vault separate from general environment variables because it is designed for sensitive server-side credentials.
- If the MCP server requires no bearer token, omit `MOOMOO_MCP_TOKEN`; agents will still attach the MCP server but without a stored secret.

**Section sources**
- [setup.py:121-156](file://setup.py#L121-L156)
- [setup.py:201-237](file://setup.py#L201-L237)

## Tool Permission Lockdown
Tool permission lockdown is central to safe deployment. The script builds two kinds of toolsets:
1. Built-in agent tools with an `always_allow` policy.
2. An optional MCP toolset referencing the `moomoo` MCP server.

If `MOOMOO_TOOLS` is provided, every listed MCP tool receives an explicit permission policy. Tools listed in `MOOMOO_ORDER_TOOLS` are denied for agents that do not have trade capability. The trader and concierge agents are allowed to trade, while desk-lead, scouts, and reviewer are restricted to read-only behavior.

Recommended steps:
1. Run the preflight session and capture the full list of MCP tool names.
2. Export `MOOMOO_TOOLS` with the complete comma-separated list.
3. Export `MOOMOO_ORDER_TOOLS` with only the place, modify, cancel, and similar order-changing tools.
4. Run `python3 setup.py --update` to push updated toolsets to existing agents.

This step prevents agents from waiting for interactive tool approval and reduces accidental order placement by non-trading agents.

**Section sources**
- [setup.py:64-77](file://setup.py#L64-L77)
- [README.md:48-75](file://README.md#L48-L75)

## Preflight Testing
Before enabling automated scheduling, the operator should run a preflight against the `trader` agent. The README provides a concrete example that:
- Loads the concierge session identifier and environment variables.
- Creates a temporary session attached to the correct environment, memory store, and vault.
- Posts a `PREFLIGHT` event to verify MCP connectivity, account balance, state persistence, and Telegram notification delivery.

Expected outcomes:
- The agent lists available Moomoo tools.
- The paper account shows approximately US$100,000 starting equity.
- A second preflight run detects state written by the first run.
- A Telegram message reports successful completion.
- No interactive tool approval prompts appear.

After validation, proceed to lock down tool permissions and schedule production runs.

```mermaid
sequenceDiagram
    participant Operator as "Operator"
    participant Setup as "setup.py"
    participant Qoder as "Qoder API"
    participant Trader as "Trader Agent"
    participant MCP as "Moomoo MCP"
    participant Telegram as "Telegram"

    Operator->>Setup: Run preflight session
    Setup->>Qoder: Create session with environment, memory store, vault
    Operator->>Qoder: Post PREFLIGHT event
    Qoder->>Trader: Execute preflight task
    Trader->>MCP: List tools and read paper account
    MCP-->>Trader: Tools and account data
    Trader->>Telegram: Send completion notification
    Trader-->>Operator: Preflight result
```

**Diagram sources**
- [README.md:38-75](file://README.md#L38-L75)
- [setup.py:121-156](file://setup.py#L121-L156)

**Section sources**
- [README.md:38-75](file://README.md#L38-L75)

## Scheduled Deployments
The script registers six scheduled deployments using cron expressions in the `America/New_York` timezone. These ensure the desk operates consistently regardless of the operator’s local clock.

| Deployment Key | Agent | New York Schedule | Purpose |
|---|---|---|---|
| `desk-morning` | `desk-lead` | 09:50 Monday through Friday | Morning desk coordination |
| `desk-midday` | `trader` | 13:00 Monday through Friday | Midday check and position review |
| `desk-preclose` | `trader` | 15:40 Monday through Friday | Pre-close processing |
| `desk-review` | `reviewer` | 16:10 Monday through Friday | End-of-day review |
| `desk-halfday-preclose` | `trader` | 12:40 on 27 November | Half-day pre-close |
| `desk-halfday-review` | `reviewer` | 13:10 on 27 November | Half-day end-of-day review |

Each deployment attaches:
- The target agent.
- The shared environment.
- The memory store with read-write access.
- The vault when configured.
- Initial events carrying a short instruction such as the morning desk command or a keyword like PRECLOSE.
- Environment variables, with tokens redacted in dry-run output.

The scheduler uses a cron object with the expression and timezone. Operators should not change the timezone field; it is intentionally fixed to New York time.

```mermaid
flowchart TD
    Cron["New York cron scheduler"] --> Morning["desk-morning<br/>desk-lead"]
    Cron --> Midday["desk-midday<br/>trader"]
    Cron --> PreClose["desk-preclose<br/>trader"]
    Cron --> Review["desk-review<br/>reviewer"]
    Cron --> HalfDayPreClose["desk-halfday-preclose<br/>trader"]
    Cron --> HalfDayReview["desk-halfday-review<br/>reviewer"]
    Morning --> Env["Shared environment"]
    Midday --> Env
    PreClose --> Env
    Review --> Env
    HalfDayPreClose --> Env
    HalfDayReview --> Env
    Env --> Memory["Memory store"]
    Env --> Vault["Vault"]
```

**Diagram sources**
- [setup.py:116-120](file://setup.py#L116-L120)
- [setup.py:201-237](file://setup.py#L201-L237)

**Section sources**
- [setup.py:116-120](file://setup.py#L116-L120)
- [setup.py:201-237](file://setup.py#L201-L237)
- [README.md:24-47](file://README.md#L24-L47)

## Google Cloud Run Telegram Relay Deployment
The Telegram relay is a thin pipeline between a Telegram bot and one Qoder session. It does not make trading decisions. Its inbound path sends user messages to the concierge session, and its outbound path fetches agent responses after the session becomes idle.

### Required Secrets and Variables
| Secret or Variable | Source | Purpose |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Telegram BotFather | Authenticates Telegram requests |
| `TELEGRAM_WEBHOOK_SECRET` | Operator-generated string | Validates Telegram webhook signature |
| `TELEGRAM_CHAT_ID` | Telegram bot updates endpoint | Restricts relay to owner chat |
| `QODER_ACCESS_TOKEN` | Qoder console personal access tokens | Authenticates Qoder API calls |
| `QODER_SESSION_ID` | Concierge session identifier | Targets the long-lived concierge session |
| `QODER_WEBHOOK_SECRET` | Qoder webhook registration response | Verifies Qoder webhook signatures |
| `QODER_BASE_URL` | Optional override | Defaults to Qoder public API base URL |

### Service Account Permissions
The Cloud Run runtime service account must be able to:
- Access secrets through `roles/secretmanager.secretAccessor`.
- Read and write Firestore through `roles/datastore.user`.

These permissions allow the relay to store state, queue pending messages, and track processed webhook IDs.

### Deployment Steps
1. Enable Cloud Run, Cloud Build, Artifact Registry, Firestore, and Secret Manager.
2. Create a Firestore database in the chosen region.
3. Create secrets for Telegram bot token, webhook secret, Qoder access token, and Qoder webhook secret.
4. Bind IAM roles for the default compute service account.
5. Deploy the Docker image with unauthenticated GET access for webhooks and the required environment variables and secrets.
6. Register the Qoder webhook endpoint with the `/qoder` route and subscribe to `session.status_idled`.
7. Store the returned signing secret in the `qoder-webhook-secret` secret and roll out the updated service.
8. Register the Telegram webhook pointing at `/telegram` with the selected secret token.
9. Test by sending a message to the bot and confirming the concierge reply arrives when the session goes idle.

```mermaid
sequenceDiagram
    participant User as "User"
    participant Telegram as "Telegram API"
    participant Relay as "Cloud Run Relay"
    participant Qoder as "Qoder API"
    participant Firestore as "Firestore"

    User->>Telegram: Message
    Telegram->>Relay: POST /telegram
    Relay->>Qoder: POST session events
    Qoder-->>Relay: Event accepted or busy
    Relay->>Firestore: Update cursor or queue pending
    Qoder->>Relay: Webhook session.status_idled
    Relay->>Firestore: Deduplicate webhook ID
    Relay->>Qoder: Fetch agent messages after cursor
    Qoder-->>Relay: Agent message texts
    Relay->>Telegram: Send reply
    Relay->>Firestore: Update cursor and clear pending
```

**Diagram sources**
- [relay/main.py:1-244](file://relay/main.py#L1-L244)
- [relay/README.md:1-116](file://relay/README.md#L1-L116)

**Section sources**
- [relay/README.md:1-116](file://relay/README.md#L1-L116)
- [relay/main.py:1-244](file://relay/main.py#L1-L244)
- [relay/Dockerfile:1-11](file://relay/Dockerfile#L1-L11)

## Operational Maintenance Procedures

### Updating Risk Limits
Risk limits are centralized in `config/risk_limits.json` and mirrored inside the `risk-gate` skill. To update limits:
1. Edit `config/risk_limits.json`.
2. Verify the new values against the strategy document and compliance requirements.
3. Upload a new version of the `risk-gate` skill through `setup.py`.
4. Record the change and reason in your project documentation or deck.
5. Restart affected sessions or wait for the next scheduled run if the skill is mounted at runtime.

The agents themselves do not modify risk limits autonomously.

**Section sources**
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [README.md:155-163](file://README.md#L155-L163)

### Refreshing Skills
Use `setup.py` to refresh skills when prompts, scripts, or configuration files change. The script skips skills whose IDs already exist in `ids.json`, so partial re-runs are safe. When updating existing agents, use `--update` so the current version fields are preserved.

### Managing Agent Versions
Agents are identified by stable IDs recorded in `ids.json`. The coordinator references child agents by ID and version. When rebuilding:
- Preserve existing IDs where possible.
- Use `--update` for incremental changes.
- Avoid deleting and recreating agents unless you also update coordinator references and any external integrations relying on the old IDs.

### Updating Models
If model availability differs from defaults, export `MODEL_LEAD` and `MODEL_WORKER` before running `setup.py --update`. This allows lead-style agents and worker-style agents to use available models without changing agent definitions manually.

**Section sources**
- [setup.py:1-30](file://setup.py#L1-L30)
- [setup.py:78-115](file://setup.py#L78-L115)
- [setup.py:201-237](file://setup.py#L201-L237)

## Performance and Cost Monitoring
The project targets a credit budget of 1,500 credits. Rough estimates describe expected costs per run and per day, with the morning desk being the most expensive due to multiple coordinated threads. Operators should:
- Monitor actual credit consumption after the first night.
- Pause less critical scheduled runs such as `desk-midday` if costs exceed expectations.
- Switch to cheaper models by overriding `MODEL_LEAD` and rerunning with `--update`.
- Watch for unusually long agent turns, repeated retries, or excessive tool calls.

Credit monitoring should focus on real usage rather than estimates, especially during the first week of operation.

**Section sources**
- [README.md:76-112](file://README.md#L76-L112)

## Troubleshooting Guide

### Common Deployment Failures
| Symptom | Likely Cause | Resolution |
|---|---|---|
| Session waits with `requires_action` | MCP tools lack explicit permission policy | Set `MOOMOO_TOOLS` and `MOOMOO_ORDER_TOOLS`, then run `setup.py --update` |
| Agent creation fails on `mcp_toolset` | API schema differs from documented policy format | Remove the MCP toolset entry temporarily and rerun |
| Second preflight does not see marker file | Memory store location is not writable as expected | Investigate storage mapping or migrate durable state to supported APIs |
| Scripts not found | Skill mount path differs from prompt assumptions | Inspect the path reported by the agent and adjust prompts or skill layout |
| Moomoo MCP is not a remote URL | Local OpenD cannot be attached as a remote MCP server | Confirm the competition workshop connection method |
| No stop orders on paper account | Broker limitation | Add additional scheduled runs to enforce stops between main sessions |

**Section sources**
- [README.md:113-154](file://README.md#L113-L154)

### Credential Issues
- Missing `QODER_PAT`: The script exits unless `--dry-run` is used.
- Missing `MOOMOO_MCP_URL`: Agents are created without broker access; the script prints a warning.
- Missing Telegram variables: Notifications are disabled for agents and sessions that expect them.
- Invalid Telegram webhook secret: The relay rejects incoming webhooks with a 403.
- Invalid Qoder webhook signature: The relay aborts if the signing secret prefix or timestamp tolerance is incorrect.

**Section sources**
- [setup.py:31-63](file://setup.py#L31-L63)
- [relay/main.py:19-45](file://relay/main.py#L19-L45)
- [relay/main.py:120-199](file://relay/main.py#L120-L199)

### MCP Connectivity Problems
- Verify that `MOOMOO_MCP_URL` points to a reachable MCP server.
- If a bearer token is required, confirm the vault credential exists and the service account has access.
- Confirm the agent’s toolset includes the expected MCP tools.
- Run the preflight session and inspect tool listing and account queries.

**Section sources**
- [setup.py:121-156](file://setup.py#L121-L156)
- [README.md:38-75](file://README.md#L38-L75)

### Telegram Webhook Registration Failures
- Ensure the service URL ends with `/telegram`.
- Include the same `secret_token` used when creating the webhook secret.
- Confirm the bot token is valid and matches the chat ID.
- Check Cloud Run logs for failed webhook deliveries or rejected signatures.
- If the relay returns success but no message arrives, verify that the Qoder webhook forwards `session.status_idled` and that the relay processes it.

**Section sources**
- [relay/README.md:64-116](file://relay/README.md#L64-L116)
- [relay/main.py:120-244](file://relay/main.py#L120-L244)

## Rollback Procedures

### Rolling Back Agent Changes
1. Stop or disable the affected scheduled deployment if it is causing issues.
2. Restore previous agent definitions by adjusting `setup.py` and running `python3 setup.py --update`.
3. If the schema mismatch occurs, temporarily remove the problematic MCP toolset entry, apply the update, and investigate the API contract separately.
4. Verify the agent passes preflight again before resuming automation.

### Rolling Back Risk Limits
1. Revert `config/risk_limits.json` to the approved version.
2. Upload the restored `risk-gate` skill.
3. Restart or wait for the next scheduled run depending on how the skill is mounted.
4. Review recent fills and alerts to confirm behavior matches the restored limits.

### Rolling Back the Telegram Relay
1. Roll back the Cloud Run service to the previous revision.
2. Restore the previous `QODER_WEBHOOK_SECRET` if the signing secret changed.
3. Re-register the Qoder webhook if the endpoint URL changed.
4. Re-register the Telegram webhook if the service URL changed.
5. Clear stale Firestore state only after confirming the new session or service revision is healthy.

**Section sources**
- [setup.py:201-237](file://setup.py#L201-L237)
- [relay/README.md:64-116](file://relay/README.md#L64-L116)

## Conclusion
The deployment and operations model separates concerns clearly:
- `setup.py` provisions infrastructure and agents through the Qoder public API.
- Skills encapsulate reusable trading and operational capabilities.
- Vaults isolate sensitive MCP credentials.
- Tool permission lockdown enforces least privilege across agents.
- Scheduled deployments automate desk coordination in New York time.
- The Telegram relay provides a secure, authenticated bridge between the operator and the concierge session.

Operators should always begin with dry-run output, validate MCP connectivity through preflight, lock down tool permissions, and monitor credits and logs closely during the initial operating period. Maintenance should follow controlled procedures for risk limits, skill refreshes, model updates, and credential rotation.