---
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
