---
skill_name: Human_Approval_Gatekeeper_Skill
version: "1.0.0"
tier: silver
---

# Human Approval Gatekeeper Skill

## Description
Ensures that any sensitive or high-risk action requires explicit human approval before execution. Acts as a governance layer that intercepts tasks and validates approval status.

## When_To_Use
- Before any MCP_Executor_Skill execution
- When task contains sensitive action types
- When task priority is "high"
- When task contains sensitive keywords
- Always in production mode (non-mock)

## Input_Format
```json
{
  "task_id": "unique_task_identifier",
  "action": "action_type",
  "payload": { ... },
  "priority": "high|medium|low",
  "source_content": "original message text for keyword detection",
  "skip_approval": false
}
```

## Output_Format
```json
{
  "status": "approved|rejected|pending",
  "task_id": "...",
  "requires_execution": true|false,
  "reason": "Human-readable reason for decision",
  "approval_metadata": {
    "requested_at": "ISO timestamp",
    "decided_at": "ISO timestamp or null",
    "decided_by": "username or null"
  }
}
```

## Sensitive Action Criteria

### Action Types Requiring Approval
- gmail_send
- linkedin_post
- whatsapp_send
- file_upload
- delete_operation
- financial_transaction

### Priority-Based
- priority == "high" always requires approval

### Keyword-Based (case-insensitive)
Sensitive keywords in source content:
- payment
- contract
- legal
- terminate
- confidential
- invoice
- salary
- budget
- hire
- fire

## Approval Workflow

### 1. Detection
- Analyze task for sensitive criteria
- If sensitive → route to Pending_Approval

### 2. Request
- Move task to Pending_Approval/
- Create approval metadata block in task file
- Log approval request to Logs/approvals.log

### 3. Decision
- Monitor Approved/ and Rejected/ folders
- If moved to Approved/ → return approved status
- If moved to Rejected/ → return rejected status
- If timeout (24h) → return timeout status

### 4. Execution Gate
- If approved → proceed to next skill (e.g., MCP_Executor_Skill)
- If rejected → stop workflow, log rejection

## Constraints
- NEVER skip approval in production
- MUST be called before MCP_Executor_Skill in skill chain
- Must fail safely (default to requiring approval)
- Timeout after 24 hours of no decision
- Log all approval requests and decisions

## Safety Rules
- Default-deny: require approval unless explicitly skipped
- Must integrate in orchestrator before MCP executor
- If approval system errors → require approval (fail-safe)
- Never execute sensitive actions without confirmed approval
