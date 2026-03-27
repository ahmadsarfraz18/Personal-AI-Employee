# WhatsApp Skill

## Overview
The WhatsApp Skill enables the AI Employee to send and receive WhatsApp messages.

## Capabilities

### Sending Messages
- Send text messages
- Send media (images, documents, audio)
- Send location pins
- Support for groups and individuals

### Receiving Messages
- Listen for incoming messages
- Parse message content
- Extract sender and timestamp
- Handle media downloads

### Message Management
- Mark messages as read
- List conversations
- Search message history

## Configuration

Required environment variables:
```
WHATSAPP_SESSION_PATH=/path/to/session
WHATSAPP_API_URL=http://localhost:8080
WHATSAPP_ENABLED=true
```

## Implementation

### Send Message
```python
from skills.whatsapp_skill import WhatsAppSkill

skill = WhatsAppSkill()
result = skill.send_message(
    to="+1234567890",
    message="Hello!"
)
```

### Send Media
```python
result = skill.send_media(
    to="+1234567890",
    media_path="/path/to/image.jpg",
    caption="Check this out"
)
```

## Error Handling

- Uses exponential backoff for retry on failure
- Queues failed messages for later retry
- Categorizes failures (API, Auth, Network, Rate Limit)
- Logs all operations for audit
- Supports graceful degradation when WhatsApp is unavailable

## Approval Requirements

| Action | Approval Required |
|--------|------------------|
| Send to known contacts | No |
| Send to unknown contacts | May require |
| Send media | May require |
| Initiate new conversation | May require |

## Logging

All WhatsApp operations are logged to the audit system with:
- Actor: WhatsApp_Agent
- Source: whatsapp
- Parameters: (sanitized)
- Result: success/failure

## Related Skills
- Human_Approval_Gatekeeper_Skill
- MCP_Executor_Skill