# Email Skill

## Overview
The Email Skill enables the AI Employee to send, read, and manage emails through Gmail integration.

## Capabilities

### Sending Emails
- Send emails via Gmail SMTP
- Support for HTML and plain text
- Attachment handling
- CC/BCC support

### Reading Emails
- Fetch emails via IMAP
- Parse email content (plain text and HTML)
- Extract headers and metadata
- Search and filter emails

### Email Management
- Mark emails as read
- Apply labels/labels
- Archive emails
- Delete emails

## Configuration

Required environment variables:
```
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
```

## Implementation

### Send Email
```python
from skills.email_skill import EmailSkill

skill = EmailSkill()
result = skill.send_email(
    to="recipient@example.com",
    subject="Subject",
    body="Email body",
    html=False,
    cc=["cc@example.com"],
    attachments=["/path/to/file.pdf"]
)
```

### Read Emails
```python
result = skill.read_emails(
    folder="INBOX",
    unread_only=False,
    limit=10,
    since="2024-01-01"
)
```

## Error Handling

- Uses exponential backoff for retry on failure
- Queues failed sends for later retry
- Categorizes failures (API, Auth, Network)
- Logs all operations for audit

## Approval Requirements

| Action | Approval Required |
|--------|------------------|
| Send to internal addresses | No |
| Send to external addresses | No (configurable) |
| Send with attachments | May require |
| Reply to threads | No |
| Delete/Archive | No |

## Logging

All email operations are logged to the audit system with:
- Actor: Email_Agent
- Source: gmail
- Parameters: (sanitized)
- Result: success/failure

## Related Skills
- Human_Approval_Gatekeeper_Skill
- MCP_Executor_Skill