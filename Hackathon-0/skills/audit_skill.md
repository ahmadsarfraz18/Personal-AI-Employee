# Audit Skill

## Overview
The Audit Skill provides centralized logging and audit capabilities across all AI Employee operations.

## Capabilities

### Action Logging
- Log every action performed
- Track actor and timestamp
- Record parameters and results
- Track approval status

### Query & Report
- Query logs by date range
- Query by actor
- Query by action type
- Query by result
- Generate audit reports

### Compliance
- Track all data access
- Track all modifications
- Maintain immutable audit trail
- Export for compliance

## Implementation

### Log Action
```python
from skills.audit_skill import AuditSkill

skill = AuditSkill()

# Log an action
skill.log_action(
    action="send_email",
    actor="Email_Agent",
    parameters={"to": "user@example.com"},
    result="success",
    approval_status="auto_approved"
)
```

### Query Logs
```python
# Get today's logs
logs = skill.get_logs(date="2024-03-27")

# Get logs by actor
logs = skill.get_logs_by_actor("Email_Agent")

# Get failed actions
failed = skill.get_failed_actions(since="2024-03-27")
```

### Generate Report
```python
report = skill.generate_report(
    start_date="2024-03-01",
    end_date="2024-03-31",
    actor="all",
    include_details=True
)
```

## Log Format

Each entry contains:
```json
{
  "timestamp": "2024-03-27T10:30:00",
  "action": "send_email",
  "actor": "Email_Agent",
  "actor_type": "ai_agent",
  "parameters": {"to": "user@example.com"},
  "result": "success",
  "result_details": null,
  "approval_status": "auto_approved",
  "duration_ms": 150,
  "source": "gmail",
  "task_id": "TASK_001",
  "error_type": null,
  "metadata": {}
}
```

## Log File Location

Logs are stored in:
```
/AI_Employee_Vault/Logs/YYYY-MM-DD.json
```

One file per day, automatically rotated.

## Error Handling

- Writes are synchronous (not queued)
- Uses file locking for thread safety
- Falls back to plain text on JSON failure
- Logs errors to system log

## Security

- Sensitive parameters are automatically redacted
- API keys, passwords, tokens hidden
- Long values truncated
- Audit trail is append-only

## Related Components

### Error Handler
- Integrates with error_handler.py
- Logs all failures automatically

### Approval Gatekeeper
- Logs approval requests
- Logs approval decisions

### Watchers
- Each watcher logs events via this skill

## Queries Available

| Query | Description |
|-------|-------------|
| get_logs(date) | All logs for a date |
| get_logs_by_actor(actor) | Logs by specific actor |
| get_logs_by_action(action) | Logs by action type |
| get_logs_by_source(source) | Logs by source |
| get_failed_actions(since) | Failed actions since time |
| get_pending_approvals() | Actions pending approval |
| get_summary(date) | Summary statistics |

## Reporting

Generate compliance reports:
```python
report = skill.generate_report(
    start_date="2024-01-01",
    end_date="2024-03-31",
    format="json"  # or "csv"
)
```

## Integration

All other skills should use this skill for logging:
```python
from audit_logger import AuditLogger
logger = AuditLogger()

# At start of operation
logger.log_action_start(...)

# At end of operation
logger.log_action(...)
```