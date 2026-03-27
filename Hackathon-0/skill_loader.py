#!/usr/bin/env python3
"""
Skill Loader - Dynamic skill system for the AI Employee.

Loads skill definitions from AI_Employee_Vault/Skills/*.md files.
If core skills are missing, auto-creates them on startup.

Each skill .md file defines:
    - Description
    - When_To_Use
    - Input_Format
    - Output_Format
    - Constraints

The loader provides:
    - Dynamic discovery and loading of skills
    - Skill matching (given a task, find the best skill)
    - Prompt fragment generation for Claude CLI execution

Usage:
    from skill_loader import SkillLoader
    loader = SkillLoader("./AI_Employee_Vault")
    skill = loader.match_skill("Email_Reply_Skill")
    prompt_fragment = loader.get_skill_prompt(skill)
"""

import re
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("SkillLoader")


# ------------------------------------------------------------------
# Core skill templates (auto-created if missing)
# ------------------------------------------------------------------

CORE_SKILLS: Dict[str, str] = {
    "Email_Reply_Skill": """---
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
""",

    "Client_Communication_Skill": """---
skill_name: Client_Communication_Skill
version: "1.0.0"
tier: silver
---

# Client Communication Skill

## Description
Handles client-facing communication across all channels (email, WhatsApp, LinkedIn).

## When_To_Use
- When a message from a known or potential client is received
- When the task involves relationship management
- When follow-up or outreach is required

## Input_Format
- Client message content and channel source
- Client history if available
- Company_Handbook guidelines

## Output_Format
- Professional response draft
- Recommended follow-up actions
- Priority assessment

## Constraints
- Always professional and courteous
- Respect channel norms (WhatsApp is less formal than email)
- Flag any revenue-related discussions for human review
- Never share confidential information
""",

    "Data_Analysis_Skill": """---
skill_name: Data_Analysis_Skill
version: "1.0.0"
tier: silver
---

# Data Analysis Skill

## Description
Analyzes data files (CSV, spreadsheets, JSON) and produces summaries and insights.

## When_To_Use
- When a data file is received (CSV, XLSX, JSON)
- When an email contains financial data (invoices, receipts)
- When the Detected_Skill matches Data_Analysis_Skill

## Input_Format
- Data file content or reference
- Context about what analysis is needed
- Any specific questions to answer

## Output_Format
- Summary statistics
- Key findings and anomalies
- Recommended actions
- Formatted tables where appropriate

## Constraints
- Never modify original data files
- Flag financial discrepancies for human review
- Include data source and timestamp in all outputs
- Limit analysis scope to what was requested
""",

    "Task_Prioritization_Skill": """---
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
""",

    "Reporting_Skill": """---
skill_name: Reporting_Skill
version: "1.0.0"
tier: silver
---

# Reporting Skill

## Description
Generates structured reports and summaries from processed tasks, data, and system activity.

## When_To_Use
- When a status report or summary is requested
- When aggregating results from multiple completed tasks
- When updating the Dashboard with detailed metrics

## Input_Format
- Completed task files from /Done
- System metrics from the orchestrator
- Time period for the report

## Output_Format
- Markdown-formatted report
- Executive summary section
- Detailed breakdown tables
- Recommendations section

## Constraints
- Reports must include date range and scope
- Always cite source tasks/files
- Keep executive summary under 200 words
- Include both quantitative and qualitative findings
""",

    "Social_Media_Response_Skill": """---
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
""",
}


# ------------------------------------------------------------------
# Skill data class
# ------------------------------------------------------------------

@dataclass
class Skill:
    """Represents a loaded skill definition."""
    name: str
    version: str
    tier: str
    description: str
    when_to_use: str
    input_format: str
    output_format: str
    constraints: str
    raw_content: str
    file_path: Path

    # Usage tracking
    usage_count: int = 0
    last_used: Optional[str] = None


# ------------------------------------------------------------------
# SkillLoader
# ------------------------------------------------------------------

class SkillLoader:
    """
    Dynamically loads and manages skill definitions from the vault.

    Skills are .md files in AI_Employee_Vault/Skills/ with YAML frontmatter
    and structured markdown sections.
    """

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path).resolve()
        self.skills_dir = self.vault_path / "Skills"
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self.skills: Dict[str, Skill] = {}
        self._ensure_core_skills()
        self.load_all()

    def _ensure_core_skills(self) -> None:
        """Auto-create core skill files if they don't exist."""
        for skill_name, content in CORE_SKILLS.items():
            skill_file = self.skills_dir / f"{skill_name}.md"
            if not skill_file.exists():
                skill_file.write_text(content.strip() + "\n", encoding="utf-8")
                logger.info(f"Auto-created skill: {skill_name}")

    def load_all(self) -> Dict[str, Skill]:
        """Load all skill .md files from the Skills directory."""
        self.skills.clear()
        for md_file in sorted(self.skills_dir.glob("*.md")):
            try:
                skill = self._parse_skill(md_file)
                if skill:
                    self.skills[skill.name] = skill
            except Exception as e:
                logger.error(f"Failed to load skill {md_file.name}: {e}")

        logger.info(f"Loaded {len(self.skills)} skill(s)")
        return self.skills

    def _parse_skill(self, file_path: Path) -> Optional[Skill]:
        """Parse a skill definition .md file."""
        content = file_path.read_text(encoding="utf-8")

        # Extract YAML frontmatter
        fm = self._extract_frontmatter(content)
        skill_name = fm.get("skill_name", file_path.stem)
        version = fm.get("version", "1.0.0")
        tier = fm.get("tier", "silver")

        # Extract sections
        sections = self._extract_sections(content)

        return Skill(
            name=skill_name,
            version=version,
            tier=tier,
            description=sections.get("description", ""),
            when_to_use=sections.get("when_to_use", ""),
            input_format=sections.get("input_format", ""),
            output_format=sections.get("output_format", ""),
            constraints=sections.get("constraints", ""),
            raw_content=content,
            file_path=file_path,
        )

    @staticmethod
    def _extract_frontmatter(content: str) -> Dict[str, str]:
        """Extract YAML-style frontmatter from markdown."""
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
        """Extract named markdown sections (## Section_Name)."""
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

    # ------------------------------------------------------------------
    # Skill lookup & matching
    # ------------------------------------------------------------------

    def get_skill(self, name: str) -> Optional[Skill]:
        """Get a skill by exact name."""
        return self.skills.get(name)

    def match_skill(self, detected_skill: str) -> Optional[Skill]:
        """Find the best matching skill for a detected skill name."""
        # Exact match
        if detected_skill in self.skills:
            return self.skills[detected_skill]

        # Fuzzy match - normalize and compare
        normalized = detected_skill.lower().replace(" ", "_").replace("-", "_")
        for name, skill in self.skills.items():
            if name.lower().replace(" ", "_").replace("-", "_") == normalized:
                return skill

        # Partial match
        for name, skill in self.skills.items():
            if normalized in name.lower() or name.lower() in normalized:
                return skill

        return None

    def list_skills(self) -> List[str]:
        """Return list of available skill names."""
        return list(self.skills.keys())

    # ------------------------------------------------------------------
    # Prompt generation
    # ------------------------------------------------------------------

    def get_skill_prompt(self, skill: Skill) -> str:
        """
        Generate a prompt fragment containing skill instructions
        for inclusion in a Claude CLI prompt.
        """
        skill.usage_count += 1
        skill.last_used = datetime.now().isoformat()

        return f"""## Skill: {skill.name} (v{skill.version})

### Description
{skill.description}

### When To Use
{skill.when_to_use}

### Expected Input
{skill.input_format}

### Expected Output
{skill.output_format}

### Constraints
{skill.constraints}
"""

    def get_stats(self) -> Dict:
        """Return skill usage statistics."""
        return {
            "total_skills": len(self.skills),
            "skills": {
                name: {
                    "usage_count": s.usage_count,
                    "last_used": s.last_used,
                    "version": s.version,
                }
                for name, s in self.skills.items()
            },
        }
