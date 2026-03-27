---
skill_name: Social_Media_Response_Skill
version: "1.0.0"
tier: silver
---

# Social Media Response Skill

## Description
Crafts appropriate responses for social media platforms (LinkedIn, etc.).

## When_To_Use
- When a LinkedIn message or connection request is received
- When social media engagement is needed
- When the source is linkedin

## Input_Format
- Social media message content
- Platform context (LinkedIn, etc.)
- Sender profile information if available

## Output_Format
- Platform-appropriate response draft
- Recommended engagement action (reply, connect, ignore)
- Follow-up task if needed

## Constraints
- Match platform tone (LinkedIn = professional)
- Never auto-post without human approval
- Keep LinkedIn messages concise and professional
- Flag recruitment/sales outreach for human review
