# AI Employee - Silver Tier
# Personal AI Employee Hackathon 2026

## Architecture

```
┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│  Gmail   │ │ WhatsApp │ │ LinkedIn │ │  Files   │
│ Watcher  │ │ Watcher  │ │ Watcher  │ │ Watcher  │
└────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘
     └──────┬─────┴──────┬─────┘             │
            ▼            ▼                   ▼
     ┌────────────────────────────────────────┐
     │         Needs_Action/ (Unified)        │
     └──────────────┬─────────────────────────┘
                    ▼
     ┌──────────────────────────────────────────┐
     │            ORCHESTRATOR                   │
     │  ┌────────────┐  ┌─────────────────────┐ │
     │  │ Skill      │  │ Agent Router        │ │
     │  │ Loader     │──│ Communication_Agent │ │
     │  │ (6 skills) │  │ Analysis_Agent      │ │
     │  │            │  │ Operations_Agent    │ │
     │  └────────────┘  └──────────┬──────────┘ │
     └─────────────────────────────┼─────────────┘
                                   ▼
     ┌──────────────────────────────────────────┐
     │       Claude CLI (retry + timeout)        │
     └─────────────────┬────────────────────────┘
              ┌────────┼────────┐
              ▼        ▼        ▼
          Done/   Pending/   Logs/
```

## Setup

### 1. Prerequisites

- Python 3.9+
- Claude Code CLI (`npm install -g @anthropic-ai/claude-code`)
- Obsidian (optional, for GUI)

### 2. Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Run setup check (auto-fix missing items)
python setup_check.py --fix
```

### 3. Configuration

```bash
cp .env.template .env
# Edit .env with your credentials
```

### 4. Vault Structure

Created automatically on first run:

```
AI_Employee_Vault/
├── Inbox/                # Drop files here
│   ├── whatsapp/         # WhatsApp chat exports
│   └── linkedin/         # LinkedIn message exports
├── Needs_Action/         # Unified task queue
├── In_Progress/          # Claimed by orchestrator
├── Done/                 # Completed tasks
├── Pending_Approval/     # Needs human review
├── Approved/             # Human-approved actions
├── Plans/                # Task breakdowns
├── Logs/                 # Audit trail + metrics
├── Skills/               # Skill definitions (.md)
├── Agents/               # Agent definitions (.md)
├── Dashboard.md          # System status
└── Company_Handbook.md   # Rules & procedures
```

## Usage

### Run the Orchestrator

```bash
# Dry-run mode (default, safe)
python orchestrator.py --vault ./AI_Employee_Vault

# Live mode (executes Claude CLI)
python orchestrator.py --live --vault ./AI_Employee_Vault

# Single cycle (for cron)
python orchestrator.py --once --vault ./AI_Employee_Vault
```

### Run Channel Watchers

Each watcher runs in its own terminal:

```bash
# Gmail (requires GMAIL_ADDRESS + GMAIL_APP_PASSWORD in .env)
python gmail_watcher.py --vault ./AI_Employee_Vault

# WhatsApp (file-drop mode, no credentials needed)
python whatsapp_watcher.py --vault ./AI_Employee_Vault

# WhatsApp (webhook mode)
python whatsapp_watcher.py --vault ./AI_Employee_Vault --webhook --port 5001

# LinkedIn (file-drop mode, no credentials needed)
python linkedin_watcher.py --vault ./AI_Employee_Vault

# File System (from Bronze tier)
python filesystem_watcher.py --vault ./AI_Employee_Vault
```

### Run the Demo

```bash
python demo_silver.py
```

## Unified Task Format

All watchers produce task files with this frontmatter:

```yaml
---
Source: gmail | whatsapp | linkedin | filesystem
From: sender identity
Subject: task summary
Timestamp: ISO-8601
Detected_Skill: skill name for routing
Priority: high | medium | low
---

(task body content)
```

## Silver Tier Components

| Component | File | Purpose |
|-----------|------|---------|
| Gmail Watcher | `gmail_watcher.py` | IMAP polling, email→task |
| WhatsApp Watcher | `whatsapp_watcher.py` | File-drop + webhook |
| LinkedIn Watcher | `linkedin_watcher.py` | File-drop + API |
| FileSystem Watcher | `filesystem_watcher.py` | Inbox file detection |
| Skill Loader | `skill_loader.py` | Dynamic skill management |
| Agent Router | `agent_router.py` | Task→agent routing + Claude CLI |
| Orchestrator | `orchestrator.py` | Central coordination |
| Setup Check | `setup_check.py` | Environment validation |
| Base Watcher | `base_watcher.py` | Abstract parent class |

## Skills (auto-created)

| Skill | Used For |
|-------|----------|
| Email_Reply_Skill | Drafting email responses |
| Client_Communication_Skill | Client-facing comms (all channels) |
| Data_Analysis_Skill | CSV, invoices, data files |
| Task_Prioritization_Skill | Scheduling, deadlines |
| Reporting_Skill | Status reports, summaries |
| Social_Media_Response_Skill | LinkedIn responses |

## Agents (auto-created)

| Agent | Skills | Purpose |
|-------|--------|---------|
| Communication_Agent | Email, Client, Social | All communications |
| Analysis_Agent | Data Analysis, Reporting | Data processing |
| Operations_Agent | Task Prioritization, Reporting | Workflow coordination |

## Routing Logic

1. Task claimed from `Needs_Action/` → moved to `In_Progress/`
2. `Detected_Skill` extracted from frontmatter
3. Matching agent selected (agent whose `Allowed_Skills` includes the skill)
4. Claude CLI prompt built with: task + skill instructions + agent role + handbook
5. Claude CLI executed with 3 retries, 60s timeout
6. Response appended to task file
7. Success → `Done/` | Failure → `Pending_Approval/`

## Dashboard Metrics

The enhanced `Dashboard.md` shows:
- Queue status (inbox, pending, in-progress, done)
- Lifetime totals (processed, completed, failed)
- Channel activity (gmail, whatsapp, linkedin, filesystem)
- Agent usage stats
- Skill usage stats

## Security

- No hardcoded secrets (all via `.env`)
- `.env` excluded from git via `.gitignore`
- No tokens/passwords in log output
- Structured logging to `Logs/`
- API errors handled gracefully
- Dry-run mode is the default

## Testing

```bash
# Validate setup
python setup_check.py

# Run Bronze tier tests
python test_system.py --vault ./AI_Employee_Vault

# Run Silver demo (end-to-end)
python demo_silver.py
```

## Bronze → Silver Upgrade Summary

| Feature | Bronze | Silver |
|---------|--------|--------|
| Channels | FileSystem only | Gmail + WhatsApp + LinkedIn + Files |
| Skills | 1 hardcoded | 6 dynamic (.md files) |
| Agents | None | 3 autonomous agents |
| Claude Execution | Manual prompts | Auto CLI with retry |
| Dashboard | Basic counts | Channel/agent/skill metrics |
| Config | Hardcoded | .env + setup_check |
| Routing | None | Skill→Agent→Claude pipeline |

## License

MIT - Hackathon Project 2026
