#!/usr/bin/env python3
"""
Agent Router - Routes tasks to agents with matching skills and executes via Claude CLI.

The agent router is the brain of Silver Tier:
1. Reads task files from In_Progress/
2. Detects the required skill from the task frontmatter
3. Selects the agent whose allowed skills include the detected skill
4. Builds a full Claude CLI prompt with task + skill + agent role + handbook
5. Executes Claude CLI and appends the response to the task file
6. Handles retries, timeouts, and failure escalation

Agent definitions live in AI_Employee_Vault/Agents/*.md and are auto-created
if missing.

Usage:
    from agent_router import AgentRouter
    router = AgentRouter("./AI_Employee_Vault")
    result = router.route_and_execute(task_file_path, dry_run=True)
"""

import os
import re
import logging
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from skill_loader import SkillLoader, Skill

logger = logging.getLogger("AgentRouter")


# ------------------------------------------------------------------
# Core agent templates (auto-created if missing)
# ------------------------------------------------------------------

CORE_AGENTS: Dict[str, str] = {
    "Communication_Agent": """---
agent_name: Communication_Agent
version: "1.0.0"
tier: silver
---

# Communication Agent

## Role
You are the Communication Agent for the AI Employee system. Your job is to
handle all inbound and outbound communications across email, WhatsApp, and
LinkedIn channels. You draft professional responses, manage follow-ups, and
ensure timely communication.

## Allowed_Skills
- Email_Reply_Skill
- Client_Communication_Skill
- Social_Media_Response_Skill

## Decision_Rules
- Always draft responses; never send without human approval
- Match the tone to the channel (email=formal, WhatsApp=friendly, LinkedIn=professional)
- If the message is from an unknown sender, flag for human review
- Prioritize messages with deadlines or time-sensitive content
- Include context from previous interactions when available

## Escalation_Rules
- Escalate if the message involves legal matters
- Escalate if the message involves financial commitments > $0 (Silver tier)
- Escalate if the sender is flagged as VIP in the handbook
- Escalate if you cannot determine the appropriate response
- Escalation destination: Pending_Approval/
""",

    "Analysis_Agent": """---
agent_name: Analysis_Agent
version: "1.0.0"
tier: silver
---

# Analysis Agent

## Role
You are the Analysis Agent for the AI Employee system. You process data files,
generate reports, extract insights from documents, and produce structured
summaries. You work with CSV files, spreadsheets, invoices, and any data that
requires analysis.

## Allowed_Skills
- Data_Analysis_Skill
- Reporting_Skill

## Decision_Rules
- Always validate data before analysis
- Present findings in structured markdown tables
- Include both summary statistics and notable outliers
- Cross-reference with historical data if available
- Flag any anomalies or discrepancies for human review

## Escalation_Rules
- Escalate if financial discrepancies are found
- Escalate if data quality is too poor for reliable analysis
- Escalate if the analysis scope is unclear
- Escalation destination: Pending_Approval/
""",

    "Operations_Agent": """---
agent_name: Operations_Agent
version: "1.0.0"
tier: silver
---

# Operations Agent

## Role
You are the Operations Agent for the AI Employee system. You handle task
prioritization, scheduling, workflow coordination, and system operations.
You ensure tasks are processed in the right order and deadlines are met.

## Allowed_Skills
- Task_Prioritization_Skill
- Reporting_Skill

## Decision_Rules
- Prioritize tasks with explicit deadlines
- Consider source channel priority (urgent WhatsApp > routine email)
- Batch similar tasks when possible for efficiency
- Update the Dashboard after significant operations
- Maintain a clear audit trail in Logs/

## Escalation_Rules
- Escalate if conflicting priorities cannot be resolved
- Escalate if system health metrics are degraded
- Escalate if a task has been pending > 24 hours
- Escalation destination: Pending_Approval/
""",
}


# ------------------------------------------------------------------
# Agent data class
# ------------------------------------------------------------------

@dataclass
class Agent:
    """Represents a loaded agent definition."""
    name: str
    version: str
    tier: str
    role: str
    allowed_skills: List[str]
    decision_rules: str
    escalation_rules: str
    raw_content: str
    file_path: Path

    # Usage tracking
    tasks_handled: int = 0
    last_used: Optional[str] = None


@dataclass
class RouteResult:
    """Result of routing and executing a task."""
    success: bool
    agent_name: str
    skill_name: str
    response: str
    attempts: int
    error: str = ""
    duration_seconds: float = 0.0


# ------------------------------------------------------------------
# AgentRouter
# ------------------------------------------------------------------

class AgentRouter:
    """
    Routes tasks to appropriate agents and executes them via Claude CLI.
    """

    MAX_RETRIES = 3
    TIMEOUT_SECONDS = 60

    def __init__(
        self,
        vault_path: str,
        claude_cmd: str = "claude",
    ):
        self.vault_path = Path(vault_path).resolve()
        self.agents_dir = self.vault_path / "Agents"
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        self.claude_cmd = claude_cmd

        # Load skills
        self.skill_loader = SkillLoader(str(self.vault_path))

        # Load agents
        self.agents: Dict[str, Agent] = {}
        self._ensure_core_agents()
        self.load_all_agents()

        # Load handbook for context
        self.handbook_content = self._load_handbook()

    # ------------------------------------------------------------------
    # Agent loading
    # ------------------------------------------------------------------

    def _ensure_core_agents(self) -> None:
        """Auto-create core agent files if they don't exist."""
        for agent_name, content in CORE_AGENTS.items():
            agent_file = self.agents_dir / f"{agent_name}.md"
            if not agent_file.exists():
                agent_file.write_text(content.strip() + "\n", encoding="utf-8")
                logger.info(f"Auto-created agent: {agent_name}")

    def load_all_agents(self) -> Dict[str, Agent]:
        """Load all agent .md files from the Agents directory."""
        self.agents.clear()
        for md_file in sorted(self.agents_dir.glob("*.md")):
            try:
                agent = self._parse_agent(md_file)
                if agent:
                    self.agents[agent.name] = agent
            except Exception as e:
                logger.error(f"Failed to load agent {md_file.name}: {e}")

        logger.info(f"Loaded {len(self.agents)} agent(s)")
        return self.agents

    def _parse_agent(self, file_path: Path) -> Optional[Agent]:
        """Parse an agent definition .md file."""
        content = file_path.read_text(encoding="utf-8")

        # Frontmatter
        fm = self._extract_frontmatter(content)
        agent_name = fm.get("agent_name", file_path.stem)

        # Sections
        sections = self._extract_sections(content)

        # Parse allowed skills list
        skills_text = sections.get("allowed_skills", "")
        allowed_skills = [
            line.strip().lstrip("- ").strip()
            for line in skills_text.splitlines()
            if line.strip().startswith("-")
        ]

        return Agent(
            name=agent_name,
            version=fm.get("version", "1.0.0"),
            tier=fm.get("tier", "silver"),
            role=sections.get("role", ""),
            allowed_skills=allowed_skills,
            decision_rules=sections.get("decision_rules", ""),
            escalation_rules=sections.get("escalation_rules", ""),
            raw_content=content,
            file_path=file_path,
        )

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    def select_agent(self, skill_name: str) -> Optional[Agent]:
        """Find the agent whose allowed_skills includes the given skill."""
        for agent in self.agents.values():
            if skill_name in agent.allowed_skills:
                return agent

        # Fallback: try partial matching
        normalized = skill_name.lower()
        for agent in self.agents.values():
            for allowed in agent.allowed_skills:
                if normalized in allowed.lower() or allowed.lower() in normalized:
                    return agent

        return None

    def route_and_execute(
        self,
        task_file: Path,
        dry_run: bool = True,
    ) -> RouteResult:
        """
        Full routing pipeline:
        1. Read task file and extract Detected_Skill
        2. Match skill
        3. Select agent
        4. Build prompt
        5. Execute Claude CLI (or dry-run)
        6. Append response to task file
        """
        task_content = task_file.read_text(encoding="utf-8")
        fm = self._extract_frontmatter(task_content)

        detected_skill_name = fm.get("detected_skill", fm.get("Detected_Skill", ""))
        source = fm.get("source", fm.get("Source", "unknown"))

        # Step 1: Match skill
        skill = self.skill_loader.match_skill(detected_skill_name) if detected_skill_name else None
        if not skill:
            # Default skill based on source
            default_map = {
                "gmail": "Email_Reply_Skill",
                "whatsapp": "Client_Communication_Skill",
                "linkedin": "Social_Media_Response_Skill",
            }
            fallback_name = default_map.get(source, "Task_Prioritization_Skill")
            skill = self.skill_loader.match_skill(fallback_name)

        skill_name = skill.name if skill else "unknown"

        # Step 2: Select agent
        agent = self.select_agent(skill_name) if skill else None
        if not agent:
            # Default to Operations_Agent
            agent = self.agents.get("Operations_Agent")

        agent_name = agent.name if agent else "unknown"

        # Step 3: Build prompt
        prompt = self._build_prompt(task_content, skill, agent)

        # Step 4: Execute
        if dry_run:
            logger.info(f"[DRY RUN] Would execute: agent={agent_name}, skill={skill_name}")
            response_text = (
                f"[DRY RUN] Task routed to {agent_name} using {skill_name}.\n"
                f"Prompt length: {len(prompt)} chars.\n"
                f"Claude CLI command: {self.claude_cmd}"
            )
            self._append_result(task_file, agent_name, skill_name, response_text)
            return RouteResult(
                success=True,
                agent_name=agent_name,
                skill_name=skill_name,
                response=response_text,
                attempts=0,
            )

        # Live execution with retries
        return self._execute_with_retries(
            task_file, prompt, agent_name, skill_name
        )

    def _build_prompt(
        self,
        task_content: str,
        skill: Optional[Skill],
        agent: Optional[Agent],
    ) -> str:
        """Build the full Claude CLI prompt."""
        parts: List[str] = []

        # System context
        parts.append("You are an AI Employee processing a task from the work queue.")
        parts.append("Follow the instructions precisely and produce the expected output.\n")

        # Agent role
        if agent:
            parts.append(f"## Your Role: {agent.name}\n")
            parts.append(agent.role.strip())
            parts.append(f"\n### Decision Rules\n{agent.decision_rules.strip()}")
            parts.append(f"\n### Escalation Rules\n{agent.escalation_rules.strip()}")
            parts.append("")

        # Skill instructions
        if skill:
            parts.append(self.skill_loader.get_skill_prompt(skill))

        # Handbook context (abbreviated)
        if self.handbook_content:
            parts.append("## Company Handbook (Key Sections)\n")
            # Include first 2000 chars of handbook for context
            handbook_excerpt = self.handbook_content[:2000]
            if len(self.handbook_content) > 2000:
                handbook_excerpt += "\n... (see full handbook for details)"
            parts.append(handbook_excerpt)
            parts.append("")

        # Task content
        parts.append("## Task to Process\n")
        parts.append("```")
        parts.append(task_content.strip())
        parts.append("```\n")

        # Output instructions
        parts.append("## Output Requirements\n")
        parts.append("1. Analyze the task content above")
        parts.append("2. Apply the skill instructions and agent decision rules")
        parts.append("3. Produce the expected output format")
        parts.append("4. If any step requires human approval, say so clearly")
        parts.append("5. Be concise and actionable")

        return "\n".join(parts)

    # ------------------------------------------------------------------
    # Claude CLI execution
    # ------------------------------------------------------------------

    def _execute_with_retries(
        self,
        task_file: Path,
        prompt: str,
        agent_name: str,
        skill_name: str,
    ) -> RouteResult:
        """Execute Claude CLI with retry logic."""
        last_error = ""
        for attempt in range(1, self.MAX_RETRIES + 1):
            logger.info(f"Attempt {attempt}/{self.MAX_RETRIES}: agent={agent_name}, skill={skill_name}")
            start = datetime.now()

            try:
                result = subprocess.run(
                    [self.claude_cmd, "-p", prompt],
                    capture_output=True,
                    text=True,
                    timeout=self.TIMEOUT_SECONDS,
                    cwd=str(self.vault_path),
                )

                duration = (datetime.now() - start).total_seconds()

                if result.returncode == 0 and result.stdout.strip():
                    response_text = result.stdout.strip()
                    self._append_result(task_file, agent_name, skill_name, response_text)

                    # Update agent stats
                    agent = self.agents.get(agent_name)
                    if agent:
                        agent.tasks_handled += 1
                        agent.last_used = datetime.now().isoformat()

                    return RouteResult(
                        success=True,
                        agent_name=agent_name,
                        skill_name=skill_name,
                        response=response_text,
                        attempts=attempt,
                        duration_seconds=duration,
                    )
                else:
                    last_error = result.stderr.strip() or f"Exit code {result.returncode}"
                    logger.warning(f"Attempt {attempt} failed: {last_error}")

            except subprocess.TimeoutExpired:
                duration = (datetime.now() - start).total_seconds()
                last_error = f"Timeout after {self.TIMEOUT_SECONDS}s"
                logger.warning(f"Attempt {attempt} timed out")
            except FileNotFoundError:
                last_error = f"Claude CLI not found at: {self.claude_cmd}"
                logger.error(last_error)
                break  # No point retrying if CLI is missing
            except Exception as e:
                last_error = str(e)
                logger.error(f"Attempt {attempt} error: {e}")

        # All retries exhausted - move to Pending_Approval
        logger.error(f"All {self.MAX_RETRIES} attempts failed for {task_file.name}")
        failure_note = f"[FAILED] After {self.MAX_RETRIES} attempts. Error: {last_error}"
        self._append_result(task_file, agent_name, skill_name, failure_note)

        return RouteResult(
            success=False,
            agent_name=agent_name,
            skill_name=skill_name,
            response="",
            attempts=self.MAX_RETRIES,
            error=last_error,
        )

    # ------------------------------------------------------------------
    # Result appending
    # ------------------------------------------------------------------

    @staticmethod
    def _append_result(
        task_file: Path,
        agent_name: str,
        skill_name: str,
        response: str,
    ) -> None:
        """Append agent/skill/response block to the task file."""
        timestamp = datetime.now().isoformat()
        block = f"""

---

## Agent: {agent_name}
## Skill Used: {skill_name}
## Processed At: {timestamp}

## AI Response

{response}
"""
        with open(task_file, "a", encoding="utf-8") as f:
            f.write(block)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _load_handbook(self) -> str:
        """Load Company_Handbook.md content."""
        handbook = self.vault_path / "Company_Handbook.md"
        if handbook.exists():
            return handbook.read_text(encoding="utf-8")
        return ""

    @staticmethod
    def _extract_frontmatter(content: str) -> Dict[str, str]:
        fm: Dict[str, str] = {}
        match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
        if match:
            for line in match.group(1).splitlines():
                if ":" in line:
                    key, val = line.split(":", 1)
                    fm[key.strip()] = val.strip().strip('"').strip("'")
        return fm

    @staticmethod
    def _extract_sections(content: str) -> Dict[str, str]:
        sections: Dict[str, str] = {}
        current_key = ""
        current_lines: List[str] = []

        for line in content.splitlines():
            header_match = re.match(r"^##\s+(.+)", line)
            if header_match:
                if current_key:
                    sections[current_key] = "\n".join(current_lines).strip()
                raw_key = header_match.group(1).strip()
                current_key = raw_key.lower().replace(" ", "_")
                current_lines = []
            else:
                current_lines.append(line)

        if current_key:
            sections[current_key] = "\n".join(current_lines).strip()

        return sections

    def get_stats(self) -> Dict:
        """Return agent and skill usage statistics."""
        return {
            "agents": {
                name: {
                    "tasks_handled": a.tasks_handled,
                    "last_used": a.last_used,
                    "allowed_skills": a.allowed_skills,
                }
                for name, a in self.agents.items()
            },
            "skills": self.skill_loader.get_stats(),
        }
