"""
==========================================================
NexusERP-AI — AI Service
==========================================================

The main orchestrator for the AI module.

Flow:
    1. Receive question + context
    2. Planner selects tools
    3. Executor runs tools
    4. LLM generates natural language response (or tool output fallback)
    5. Return response
==========================================================
"""

import json

from ai.llm.ollama_client import OllamaClient
from ai.planner import Planner
from ai.executor import Executor
from ai.memory import ConversationMemory
from ai.prompts import SYSTEM_PROMPT, RESPONSE_PROMPT
from ai.tools.base import ToolContext
from ai.exceptions import AIException, LLMConnectionException


class AIService:
    """
    Main entry point for the AI module.

    Called by AIChatAPIView.
    Coordinates Planner, Executor, and LLM.
    """

    def __init__(self):
        from ai.tools import registry
        self.registry = registry
        self.client = OllamaClient()
        self.planner = Planner(self.client, self.registry)
        self.executor = Executor(self.registry)

    def _is_personal_query(self, q: str) -> bool:
        """Return True if the question clearly asks about the caller's own self-service records."""
        padded = f" {q} "
        personal_markers = (" my ", " i ", " me ", " mine ", " myself ")
        company_markers = ("company", "all employees", "department", "pending", "exception", "team", "everyone", "today's attendance", "attendance report", "payroll cost", "total payroll")
        if any(cm in q for cm in company_markers):
            return False
        return any(pm in padded for pm in personal_markers)

    def _detect_restricted_topics(self, question: str, user) -> list:
        """Return restricted report areas requested by a user who lacks the required permission."""
        if user is None:
            return []
        q = question.lower()
        if self._is_personal_query(q):
            return []

        checks = [
            (("attendance", "absent", "present", "late", "early", "exception"), "attendance.view", "Attendance"),
            (("leave", "vacation", "holiday", "pending leave"), "leave.view", "Leave"),
            (("payroll", "salary", "payslip", "cost", "payment", "due"), "payroll.view", "Payroll & Payments"),
            (("employee", "staff", "headcount", "department"), "employee.view", "Employee Directory"),
            (("asset", "inventory", "maintenance", "repair"), "inventory.view", "Inventory"),
        ]
        denied = []
        for keywords, perm_code, label in checks:
            if any(kw in q for kw in keywords) and not user.has_perm_code(perm_code):
                denied.append(label)
        return denied

    def _keyword_plan(self, question: str, user=None) -> list:
        """
        Fallback keyword tool selector when LLM is unreachable.
        Supports multi-intent queries, personal self-service tools, and RBAC filtering.
        """
        q = question.lower()
        tools = []

        if self._is_personal_query(q):
            if "leave" in q:
                tools.append("my_leave_balance")
            if "payslip" in q or "salary" in q or "pay" in q:
                tools.append("my_payslips")
            if "asset" in q or "laptop" in q or "equipment" in q:
                tools.append("my_assets")
            if "attendance" in q or "absent" in q or "present" in q or "late" in q:
                tools.append("my_attendance")
            return list(dict.fromkeys(tools))

        if "exception" in q or "late" in q or "early" in q:
            tools.append("attendance_exceptions")
        if "absent" in q or "attendance" in q or "present" in q:
            tools.append("attendance_dashboard")
        if "pending" in q and "leave" in q:
            tools.append("pending_leaves")
        elif "leave" in q or "vacation" in q or "holiday" in q:
            tools.append("leave_summary")
        if "payroll" in q or "salary" in q or "payslip" in q or "cost" in q:
            tools.append("payroll_summary")
        if "employee" in q or "staff" in q or "headcount" in q or "department" in q:
            tools.append("employee_summary")
        if "maintenance" in q or "repair" in q:
            tools.append("maintenance_history")
        if "asset" in q or "inventory" in q:
            tools.append("inventory_summary")
        if "pending" in q and "payment" in q:
            tools.append("pending_payments")
        elif "payment" in q or "due" in q:
            tools.append("payment_summary")

        deduped = list(dict.fromkeys(tools))
        if user is not None:
            deduped = [
                name for name in deduped
                if name in self.registry and self.registry.get(name).user_has_access(user)
            ]
        return deduped

    def chat(
        self,
        question: str,
        company,
        user,
        conversation_history: list = None,
    ) -> dict:
        """
        Process a chat message and return the AI response.
        """

        if company is None:
            return {
                "response": "Access denied: Your account is not associated with an active company workspace.",
                "tools_used":   [],
                "tool_results": [],
                "success":      True,
            }

        context = ToolContext(
            company=company,
            user=user,
        )

        # Enforce RBAC before running LLM or tools on restricted company reports
        denied_topics = self._detect_restricted_topics(question, user)
        if denied_topics:
            topics_str = ", ".join(denied_topics)
            return {
                "response": (
                    f"Access denied: You do not have permission to view company-wide {topics_str} reports. "
                    "That information is restricted to authorized HR, Manager, or Admin roles. "
                    "You can ask about your own personal leave balance, payslips, assigned assets, or attendance."
                ),
                "tools_used":   [],
                "tool_results": [],
                "success":      True,
            }

        is_ollama_online = self.client.is_available()
        tool_names = []

        if is_ollama_online:
            try:
                tool_names = self.planner.plan(question, user=user)
            except Exception:
                tool_names = self._keyword_plan(question, user=user)
        else:
            tool_names = self._keyword_plan(question, user=user)

        if not tool_names:
            tool_names = self._keyword_plan(question, user=user)

        # Off-topic / Unmapped guardrail
        if not tool_names:
            return {
                "response": (
                    "I am NexusERP AI, an enterprise assistant built exclusively for NexusERP. "
                    "I can only assist with enterprise operations such as Employees, Attendance, "
                    "Leave Management, Payroll, Inventory, Payments, and Company Reports."
                ),
                "tools_used":   [],
                "tool_results": [],
                "success":      True,
            }

        # Execute tools
        tool_results = []
        tools_used = []

        results = self.executor.execute(
            tool_names=tool_names,
            context=context,
        )

        for result in results:
            tools_used.append(result.tool)
            tool_results.append(result.to_dict())

        # Build natural language response
        if is_ollama_online:
            tool_results_text = json.dumps(
                tool_results,
                indent=2,
                default=str,
            )

            response_prompt = RESPONSE_PROMPT.format(
                question=question,
                tool_results=tool_results_text,
            )

            messages = [
                {
                    "role":    "system",
                    "content": SYSTEM_PROMPT,
                },
            ]

            if conversation_history:
                sanitized_history = [
                    {"role": msg["role"], "content": str(msg.get("content", ""))}
                    for msg in conversation_history
                    if isinstance(msg, dict) and msg.get("role") in ("user", "assistant")
                ]
                messages.extend(sanitized_history)

            messages.append({
                "role":    "user",
                "content": response_prompt,
            })

            try:
                response_text = self.client.chat(
                    messages=messages,
                    temperature=0.3,
                )
                return {
                    "response":     response_text,
                    "tools_used":   tools_used,
                    "tool_results": tool_results,
                    "success":      True,
                }
            except Exception:
                pass

        # Fallback to direct tool result message if LLM formatting unavailable
        messages = [r.message for r in results if r.success and r.message]
        response_text = "\n\n".join(messages) if messages else "Execution completed."

        return {
            "response":     response_text,
            "tools_used":   tools_used,
            "tool_results": tool_results,
            "success":      True,
        }