#!/usr/bin/env python3
"""
Odoo Skill Implementation.

Provides integration with Odoo ERP system.
"""

import os
import json
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime
import requests
from xmlrpc import client as xmlrpc_client

from error_handler import retry_with_backoff, FailureCategory, handle_failure, ActionQueue
from audit_logger import AuditLogger


class OdooSkill:
    """Skill for interacting with Odoo ERP."""

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.url = os.getenv("ODOO_URL")
        self.db = os.getenv("ODOO_DB")
        self.username = os.getenv("ODOO_USERNAME")
        self.api_key = os.getenv("ODOO_API_KEY")
        self.uid: Optional[int] = None
        self.models: Optional[xmlrpc_client.ServerProxy] = None
        self.audit_logger = AuditLogger(vault_path)
        self.action_queue = ActionQueue(vault_path)

    def _connect(self) -> bool:
        """Connect to Odoo XML-RPC interface."""
        if not all([self.url, self.db, self.username, self.api_key]):
            return False

        try:
            common = xmlrpc_client.ServerProxy(f"{self.url}/xmlrpc/2/common")
            self.uid = common.authenticate(self.db, self.username, self.api_key, {})
            self.models = xmlrpc_client.ServerProxy(f"{self.url}/xmlrpc/2/object")
            return bool(self.uid)
        except Exception as e:
            print(f"Odoo connection failed: {e}")
            return False

    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def search_contacts(
        self,
        query: str,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Search for contacts in Odoo.

        Args:
            query: Search query (name, email, phone)
            limit: Maximum results

        Returns:
            List of contact dicts
        """
        if not self._connect():
            return []

        try:
            # Search partners
            domain = [
                "|",
                ("name", "ilike", query),
                ("email", "ilike", query),
            ]
            partner_ids = self.models.execute_kw(
                self.db, self.uid, self.api_key,
                "res.partner",
                "search",
                [domain, 0, limit]
            )

            if not partner_ids:
                return []

            # Read partner details
            partners = self.models.execute_kw(
                self.db, self.uid, self.api_key,
                "res.partner",
                "read",
                [partner_ids, ["id", "name", "email", "phone", "street", "city"]]
            )

            self.audit_logger.log_action(
                action="odoo_search_contacts",
                actor="Odoo_Agent",
                actor_type="ai_agent",
                parameters={"query": query, "results": len(partners)},
                result="success",
                source="odoo",
            )

            return partners

        except Exception as e:
            self.audit_logger.log_error("odoo_search_contacts", "Odoo_Agent", e)
            return []

    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def create_lead(
        self,
        name: str,
        partner_id: Optional[int] = None,
        stage_id: Optional[int] = None,
        expected_revenue: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Create a new CRM lead.

        Args:
            name: Lead name
            partner_id: Partner ID (customer)
            stage_id: Stage ID
            expected_revenue: Expected revenue amount

        Returns:
            Dict with success status and lead ID
        """
        if not self._connect():
            return {"success": False, "error": "Not connected to Odoo"}

        try:
            values = {"name": name}
            if partner_id:
                values["partner_id"] = partner_id
            if stage_id:
                values["stage_id"] = stage_id
            if expected_revenue:
                values["expected_revenue"] = expected_revenue

            lead_id = self.models.execute_kw(
                self.db, self.uid, self.api_key,
                "crm.lead",
                "create",
                [values]
            )

            self.audit_logger.log_action(
                action="odoo_create_lead",
                actor="Odoo_Agent",
                actor_type="ai_agent",
                parameters={"name": name, "lead_id": lead_id},
                result="success",
                source="odoo",
            )

            return {"success": True, "lead_id": lead_id}

        except Exception as e:
            failure_type = FailureCategory.categorize(exception=e)

            handle_failure(
                failure_type,
                {
                    "action_type": "odoo_create_lead",
                    "parameters": {"name": name},
                    "vault_path": str(self.vault_path),
                    "error": str(e),
                },
                action_queue=self.action_queue,
            )

            self.audit_logger.log_error("odoo_create_lead", "Odoo_Agent", e)
            return {"success": False, "error": str(e)}

    def create_invoice(
        self,
        partner_id: int,
        lines: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Create an invoice.

        Args:
            partner_id: Customer partner ID
            lines: List of invoice lines [{"product_id": 1, "quantity": 2, "price_unit": 100}]

        Returns:
            Dict with success status and invoice ID
        """
        if not self._connect():
            return {"success": False, "error": "Not connected to Odoo"}

        try:
            # Create invoice
            invoice_data = {
                "partner_id": partner_id,
                "move_type": "out_invoice",
            }

            invoice_id = self.models.execute_kw(
                self.db, self.uid, self.api_key,
                "account.move",
                "create",
                [invoice_data]
            )

            # Add invoice lines
            for line in lines:
                self.models.execute_kw(
                    self.db, self.uid, self.api_key,
                    "account.move.line",
                    "create",
                    [{
                        "move_id": invoice_id,
                        "product_id": line.get("product_id"),
                        "quantity": line.get("quantity", 1),
                        "price_unit": line.get("price_unit", 0),
                    }]
                )

            self.audit_logger.log_action(
                action="odoo_create_invoice",
                actor="Odoo_Agent",
                actor_type="ai_agent",
                parameters={"partner_id": partner_id, "invoice_id": invoice_id, "lines": len(lines)},
                result="success",
                source="odoo",
            )

            return {"success": True, "invoice_id": invoice_id}

        except Exception as e:
            self.audit_logger.log_error("odoo_create_invoice", "Odoo_Agent", e)
            return {"success": False, "error": str(e)}

    def get_stock_level(
        self,
        product_id: int,
        warehouse_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Get stock level for a product.

        Args:
            product_id: Product ID
            warehouse_id: Warehouse ID (optional)

        Returns:
            Dict with stock quantities
        """
        if not self._connect():
            return {"available": 0, "reserved": 0}

        try:
            # Get stock quant
            domain = [("product_id", "=", product_id)]
            if warehouse_id:
                domain.append(("warehouse_id", "=", warehouse_id))

            quants = self.models.execute_kw(
                self.db, self.uid, self.api_key,
                "stock.quant",
                "search_read",
                [domain, ["quantity", "reserved_quantity", "location_id"]]
            )

            total_available = sum(q.get("quantity", 0) for q in quants)
            total_reserved = sum(q.get("reserved_quantity", 0) for q in quants)

            return {
                "available": total_available,
                "reserved": total_reserved,
                "product_id": product_id,
            }

        except Exception as e:
            self.audit_logger.log_error("odoo_get_stock", "Odoo_Agent", e)
            return {"available": 0, "reserved": 0, "error": str(e)}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Odoo Skill Test")
    parser.add_argument("--search", type=str, help="Search query")
    args = parser.parse_args()

    skill = OdooSkill()
    if args.search:
        results = skill.search_contacts(args.search)
        print(results)