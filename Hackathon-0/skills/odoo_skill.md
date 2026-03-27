# Odoo Skill

## Overview
The Odoo Skill enables the AI Employee to interact with Odoo ERP system for business operations.

## Capabilities

### CRM Operations
- Create/update leads and opportunities
- Track customer interactions
- Manage pipeline stages
- Log calls and meetings

### Sales
- Create quotations
- Generate invoices
- Process sales orders
- Track deliveries

### Inventory
- Check stock levels
- Create transfer orders
- Update product info

### Contacts
- Create/update contacts
- Search contacts
- Manage address book

### Projects
- Create tasks
- Update project status
- Log time entries

## Configuration

Required environment variables:
```
ODOO_URL=https://your-odoo-instance.com
ODOO_DB=your_database
ODOO_USERNAME=your_username
ODOO_API_KEY=your_api_key
```

## Implementation

### Search Contacts
```python
from skills.odoo_skill import OdooSkill

skill = OdooSkill()
contacts = skill.search_contacts(
    query="John",
    limit=10
)
```

### Create Lead
```python
lead = skill.create_lead(
    name="New Lead",
    partner_id=1,
    stage_id=1,
    expected_revenue=5000
)
```

### Create Invoice
```python
invoice = skill.create_invoice(
    partner_id=1,
    lines=[
        {"product_id": 1, "quantity": 2, "price_unit": 100}
    ]
)
```

### Check Stock
```python
stock = skill.get_stock_level(product_id=1, warehouse_id=1)
```

## Error Handling

- Uses exponential backoff for retry on failure
- Queues failed operations for later retry
- Categorizes failures (API, Auth, Network)
- Logs all operations for audit
- Supports offline mode for read operations

## Approval Requirements

| Action | Approval Required |
|--------|------------------|
| Search/Read operations | No |
| Create lead/opportunity | No |
| Create quotation | May require |
| Create invoice | May require |
| Modify pricing | Yes |
| Delete records | Yes |

## Logging

All Odoo operations are logged to the audit system with:
- Actor: Odoo_Agent
- Source: odoo
- Parameters: (sanitized)
- Result: success/failure
- Record ID for created/modified records

## Related Skills
- Human_Approval_Gatekeeper_Skill
- MCP_Executor_Skill
- Data_Analysis_Skill