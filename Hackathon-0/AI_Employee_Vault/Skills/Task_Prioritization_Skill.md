---
skill_name: Task_Prioritization_Skill
version: "1.0.0"
tier: silver
---

# Task Prioritization Skill

## Description
Assesses incoming tasks and assigns priority levels based on urgency, impact, and deadlines.

## When_To_Use
- When multiple tasks are pending and need ordering
- When a new task mentions scheduling, deadlines, or meetings
- When the orchestrator needs to determine processing order

## Input_Format
- Task content with any deadline information
- Current queue state (pending tasks count)
- Calendar context if available

## Output_Format
- Priority assignment (high / medium / low)
- Recommended processing order
- Deadline flags and urgency notes

## Constraints
- Default to medium priority if unclear
- Always flag items with explicit deadlines as high
- Consider source channel (urgent WhatsApp > FYI email)
- Never deprioritize escalation requests
