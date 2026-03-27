---
skill_name: Email_Reply_Skill
version: "1.0.0"
tier: silver
---

# Email Reply Skill

## Description
Drafts professional email replies based on incoming email content and context.

## When_To_Use
- When a new email arrives that requires a response
- When the source is gmail and the task requires communication
- When the Detected_Skill field matches Email_Reply_Skill

## Input_Format
- Original email content (from, subject, body)
- Company_Handbook context for tone/style
- Any prior thread context if available

## Output_Format
- Draft reply text in professional tone
- Suggested subject line
- Flag if escalation is needed

## Constraints
- Never send emails without human approval (move to Pending_Approval)
- Keep replies under 300 words unless context demands more
- Always address the sender by name if available
- Include a clear call-to-action or next step
