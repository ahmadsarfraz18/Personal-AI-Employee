---
skill_name: MCP_Executor_Skill
version: "1.0.0"
tier: silver
---

# MCP Executor Skill

## Description
Executes external actions via MCP (Model Context Protocol) server. Handles outbound actions like sending emails, posting to LinkedIn, sending WhatsApp messages, and file uploads.

## When_To_Use
- When a task requires external action execution (gmail_send, linkedin_post, whatsapp_send, file_upload)
- When the task has been approved by a human and needs to be executed
- When MCP server integration is configured and enabled

## Input_Format
```json
{
  "action": "gmail_send|linkedin_post|whatsapp_send|file_upload",
  "payload": {
    // Action-specific payload
  },
  "requires_approval": true|false,
  "task_id": "unique_task_identifier"
}
```

## Output_Format
```json
{
  "status": "success|failed|pending_approval",
  "action": "action_type",
  "retries": 0-3,
  "message": "Human-readable result message",
  "details": {
    // Additional response details
  }
}
```

## Constraints
- Always check for approval first (check Approved/ folder)
- Never execute without approval if requires_approval=true
- Maximum 3 retries per action
- 10 second timeout per MCP call
- Log all actions to Logs/actions.log
- If MCP is disabled, return failed status with appropriate message

## Error Handling
| Error | Action |
|-------|--------|
| MCP not enabled | Return failed status |
| No approval found | Move to Pending_Approval, return pending_approval |
| MCP connection failed | Retry up to 3 times, then return failed |
| Action timeout | Retry up to 3 times, then return failed |
| Invalid action type | Return failed with invalid action message |
| Success | Log success, return success status |
