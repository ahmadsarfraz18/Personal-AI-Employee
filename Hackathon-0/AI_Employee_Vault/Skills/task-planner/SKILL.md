---
skill_name: Task_Planner
version: "1.0.0"
tier: silver
---

# Task Planner

## Description

Analyzes incoming tasks from the Inbox, breaks them into structured execution steps, assigns priorities, determines approval requirements, and generates a comprehensive execution plan saved to Needs_Action/.

## When_To_Use

- When a new task appears in Inbox/
- When task intent is unclear and needs decomposition
- When multiple subtasks are required
- Before any task reaches the execution phase

## Input_Format

```yaml
---
Source: gmail | whatsapp | linkedin | filesystem
From: sender_identity
Subject: task_summary
Timestamp: ISO-8601
Priority: high | medium | low
---

Task content from user request
```

## Output_Format

```yaml
---
Plan_ID: PLAN_<timestamp>
Task_ID: <original_task_id>
Status: planned
Priority: high | medium | low
Estimated_Steps: <number>
Approval_Required: true | false
Created_At: ISO-8601
---

## Task Summary
<Original task description>

## Execution Steps

### Step 1: <step_name>
- **Action**: <what to do>
- **Skill Required**: <skill_name>
- **Estimated Time**: <duration>
- **Dependencies**: none | <other steps>

### Step 2: <step_name>
- **Action**: <what to do>
- **Skill Required**: <skill_name>
- **Estimated Time**: <duration>
- **Dependencies**: <previous step>

...

## Approval Requirements
- **Required**: yes | no
- **Reason**: <why approval is/isn't needed>
- **Approver**: <role or person>

## Resources Needed
- <list of resources, files, or context>

## Success Criteria
- <what defines successful completion>
```

## Workflow

### 1. Read Task
- Load task file from Inbox/
- Extract frontmatter metadata
- Parse task content

### 2. Analyze Intent
- Identify the core objective
- Determine task type (communication, analysis, operation, etc.)
- Extract key entities (people, dates, actions)

### 3. Break Into Steps
- Decompose into atomic, executable steps
- Identify dependencies between steps
- Assign appropriate skills to each step
- Estimate time for each step

### 4. Assign Priority
- High: Urgent, deadline-driven, revenue-impacting
- Medium: Normal operations, no immediate deadline
- Low: Nice-to-have, background tasks

### 5. Check Approval Requirements
- Evaluate against Human_Approval_Gatekeeper criteria
- Flag sensitive actions
- Mark high-priority tasks for approval

### 6. Save Plan.md
- Create structured plan file in Needs_Action/
- Include all metadata and steps
- Reference original task

## Constraints

- Maximum 10 steps per plan (break into sub-plans if more)
- Each step must be actionable and independent where possible
- Always include success criteria
- Never skip approval check for sensitive tasks
- Preserve original task context in summary

## Integration

- **Reads from**: Inbox/
- **Writes to**: Needs_Action/
- **Depends on**: Human_Approval_Gatekeeper_Skill (for approval logic)
- **Next Skill**: Typically MCP_Executor_Skill or relevant domain skill

## Error Handling

| Error | Action |
|-------|--------|
| Empty task content | Return to Inbox with error note |
| Cannot parse intent | Mark as "needs clarification" |
| Too many steps | Split into multiple plans |
| Missing required info | Request clarification in plan |
