"""runtime.py — Unified, stateful, evidence-grounded FinMind Financial Agent orchestrator.

Execution modes:
  1. fast_path        — deterministic zero-LLM execution for exact single-step queries
  2. standard         — bounded LLM tool-calling loop with verification & error recovery
  3. complex_workflow — explicit subtask decomposition with safe parallel read execution
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from backend.agent import AGENT_VERSION, PROMPT_VERSION, TOOL_REGISTRY_VERSION
from backend.agent.memory import DEFAULT_CONVERSATION_STORE, InMemoryConversationStore
from backend.agent.policies import check_user_request_policy, wrap_untrusted_context
from backend.agent.prompts.templates import build_system_prompt
from backend.agent.providers.base import ModelProvider, ProviderError, ProviderUnavailable
from backend.agent.registry import ToolRegistry
from backend.agent.router import RoutingDecision, classify_and_route
from backend.agent.state import (
    AgentResponseContract,
    ChartSpec,
    Citation,
    ExecutionContext,
    TableSpec,
    ToolExecutionSummary,
    VerificationReport,
)
from backend.agent.tools.catalog import build_default_registry
from backend.agent.verifier import verify_agent_response

log = logging.getLogger("finmind.agent.runtime")

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]

_DEFAULT_REGISTRY = build_default_registry()


def _compose_deterministic_reply(tool_name: str, payload: dict[str, Any]) -> tuple[str, list[TableSpec], list[ChartSpec], list[str]]:
    """Compose exact grounded text, tables, charts, and follow-ups straight from tool output (zero LLM hallucination)."""
    tables: list[TableSpec] = []
    charts: list[ChartSpec] = []
    follow_ups: list[str] = []

    if tool_name == "aggregate_spending":
        reply = f"Total spending in **{payload['month']}**: **₹{float(payload['total_spent']):,.2f}** across **{payload['row_count']}** expense(s)."
        by_cat = payload.get("by_category") or []
        if by_cat:
            tables.append(TableSpec(title=f"Spending by Category ({payload['month']})", columns=["Category", "Amount (INR)"], rows=[[k, f"₹{float(v):,.2f}"] for k, v in by_cat[:8]]))
            charts.append(ChartSpec(title=f"Category Spend ({payload['month']})", chart_type="bar", x_key="category", y_key="amount", data=[{"category": k, "amount": float(v)} for k, v in by_cat[:8]], source_tool=tool_name))
            follow_ups = ["Compare spending with last month", "Show my top merchants this month", "Check my budget status"]
        return reply, tables, charts, follow_ups

    if tool_name == "compare_spending_periods":
        pct = f" ({payload['delta_pct']}%)" if payload.get("delta_pct") is not None else ""
        reply = f"Spending changed from **₹{float(payload['total_a']):,.2f}** ({payload['month_a']}) to **₹{float(payload['total_b']):,.2f}** ({payload['month_b']}) — Δ **₹{float(payload['delta']):+,.2f}**{pct}."
        ch = payload.get("category_changes") or []
        if ch:
            tables.append(TableSpec(title="Category Changes", columns=["Category", payload["month_a"], payload["month_b"], "Delta"], rows=[[c[0], f"₹{float(c[1]):,.2f}", f"₹{float(c[2]):,.2f}", f"₹{float(c[3]):+,.2f}"] for c in ch[:8]]))
            follow_ups = ["Which merchants drove the biggest increase?", "Show my flagged transactions"]
        return reply, tables, charts, follow_ups

    if tool_name == "get_income_expense_summary":
        reply = f"**{payload['month']} Cashflow** — Income: **₹{float(payload['income']):,.2f}**, Expense: **₹{float(payload['expense']):,.2f}**, Net: **₹{float(payload['net_cashflow']):+,.2f}**."
        follow_ups = ["Compare spending with last month", "Check my budget status"]
        return reply, tables, charts, follow_ups

    if tool_name == "get_budget_status":
        budgets = payload.get("budgets") or []
        if not budgets:
            return f"No budgets are configured for **{payload.get('month', 'this month')}**.", [], [], ["Check my spending this month"]
        detail_lines = [
            f"- **{b['category']}**: ₹{float(b['spent_amount']):,.2f} / ₹{float(b['limit_amount']):,.2f} ({'Over Budget' if b.get('over_budget') else 'Within Limit'})"
            for b in budgets
        ]
        reply = f"Found **{len(budgets)}** budget(s) for **{payload['month']}**:\n" + "\n".join(detail_lines)
        tables.append(TableSpec(title=f"Budgets ({payload['month']})", columns=["Category", "Spent", "Limit", "Status"], rows=[[b["category"], f"₹{float(b['spent_amount']):,.2f}", f"₹{float(b['limit_amount']):,.2f}", "Over Budget" if b.get("over_budget") else "Within Limit"] for b in budgets]))
        follow_ups = ["Show my top merchants this month"]
        return reply, tables, charts, follow_ups

    if tool_name == "find_flagged_transactions":
        items = payload.get("items") or []
        if not items:
            return "No high-risk or flagged transactions were found for your account.", [], [], ["Show my cashflow summary"]
        reply = f"Found **{len(items)}** flagged transaction(s) requiring review."
        tables.append(TableSpec(title="Flagged Transactions", columns=["Description", "Amount", "Risk", "Score"], rows=[[i.get("description"), f"₹{float(i.get('amount', 0)):,.2f}", i.get("risk_level"), str(i.get("fraud_score", ""))] for i in items[:8]]))
        return reply, tables, charts, ["Explain risk factors on the highest-risk transaction"]

    if tool_name == "search_tax_knowledge":
        hits = payload.get("hits") or []
        if not hits:
            return "No matching reviewed public tax rules were found for that query (unverified drafts are excluded by default).", [], [], ["List supported tax periods"]
        top = hits[0]
        reply = f"**{top['title']}** (`{top['section_ref']}` · `{top['verification_status']}`)\n\n{top['content']}\n\n_Source: {top['issuing_authority']} ({top['source_url']}) · Retrieval: {payload.get('retrieval_mode')}_"
        return reply, tables, charts, ["Compare Old vs New regime for FY 2025-26", "List supported tax periods"]

    if tool_name == "generate_financial_summary":
        cf = payload.get("cashflow") or {}
        bud = payload.get("budgets") or {}
        flg = payload.get("flagged") or {}
        reply = f"**Financial Summary ({cf.get('month', '')})** — Income: **₹{float(cf.get('income', 0)):,.2f}**, Expense: **₹{float(cf.get('expense', 0)):,.2f}**, Net: **₹{float(cf.get('net_cashflow', 0)):+,.2f}**. Budgets tracked: **{bud.get('row_count', 0)}**. Flagged alerts: **{flg.get('row_count', 0)}**."
        return reply, tables, charts, ["Compare spending with last month", "Review open reconciliation findings"]

    if tool_name == "get_top_merchants":
        merchants = payload.get("merchants") or []
        reply = f"Top **{len(merchants)}** merchant(s) in **{payload.get('month', '')}**."
        if merchants:
            tables.append(TableSpec(title="Top Merchants", columns=["Merchant", "Total (INR)"], rows=[[m[0], f"₹{float(m[1]):,.2f}"] for m in merchants]))
        return reply, tables, charts, ["Compare spending with last month"]

    return str(payload.get("summary", "Completed.")), tables, charts, []


def _plan_complex_subtasks(decision: RoutingDecision, question: str) -> list[tuple[str, dict[str, Any]]]:
    fy = decision.resolved_fy or "FY 2025-26"
    tasks: list[tuple[str, dict[str, Any]]] = []
    if "reconciliation" in decision.intents or "document_evidence" in decision.intents:
        tasks.append(("get_financial_profile", {"financial_year": fy}))
        tasks.append(("get_document_reconciliation_findings", {"financial_year": fy}))
        tasks.append(("get_extracted_financial_facts", {"financial_year": fy}))
    if "transaction_analysis" in decision.intents or "cashflow" in question.lower() or "ledger" in question.lower():
        tasks.append(("get_income_expense_summary", {"month": decision.resolved_month} if decision.resolved_month else {}))
    if "tax_comparison" in decision.intents or "tax_calculation" in decision.intents or "tax_rules" in decision.intents:
        tasks.append(("get_supported_tax_periods", {}))
    if "cashflow" in question.lower() or "cash flow" in question.lower():
        cf_entry = ("get_income_expense_summary", {"month": decision.resolved_month} if decision.resolved_month else {})
        if cf_entry not in tasks:
            tasks.append(cf_entry)
    if "financial_reporting" in decision.intents:
        tasks.append(("generate_financial_summary", {"month": decision.resolved_month} if decision.resolved_month else {}))
    if not tasks:
        tasks.append(("get_financial_profile", {"financial_year": fy}))
    return tasks[:6]


def _select_tool_names_for_decision(reg: ToolRegistry, decision: RoutingDecision, question: str) -> set[str] | None:
    """Narrow exported tool schemas to the routed domain(s) to cut prompt tokens & TPM throttling.

    Always retains lightweight read/lookup helpers so cross-domain follow-ups still work safely.
    """
    q = question.lower()
    intents = set(decision.intents)
    domains: set[str] = set()
    always_include: set[str] = {
        "get_financial_profile",
        "generate_financial_summary",
        "get_supported_tax_periods",
        "search_tax_knowledge",
        "get_income_expense_summary",
        "get_budget_status",
        "find_flagged_transactions",
    }

    if intents & {"transaction_analysis", "transaction_search", "spending_forecast", "budget_analysis"}:
        domains.update({"transactions", "risk"})
        always_include.update({"get_spending_forecast", "get_cashflow_summary", "get_recurring_transactions", "get_financial_position"})
    if intents & {"fraud_investigation"}:
        domains.update({"risk", "transactions"})
    if intents & {"document_search", "document_evidence", "reconciliation"}:
        domains.update({"documents", "profile", "transactions"})
        always_include.update({"get_tax_rule_evidence"})
    if intents & {"tax_calculation", "tax_comparison", "deduction_eligibility", "scenario_analysis", "tax_rules"}:
        domains.update({"tax", "documents", "profile"})
        always_include.update({"get_income_expense_summary"})
    if intents & {"financial_reporting"}:
        domains.update({"transactions", "documents", "risk", "profile", "reporting"})
    if intents & {"financial_education"}:
        domains.update({"tax", "profile"})
        always_include.update({"get_financial_position"})

    # Extra keyword guardrails for phrasing that doesn't match primary intent tags
    if any(k in q for k in ("tax", "regime", "80c", "80d", "80ccd", "nps", "hra", "tds", "deduction", "slab", "rebate", "itr", "lakh", "salary", "pf", "ppf", "old", "new")):
        domains.add("tax")
    if any(k in q for k in ("loan", "emi", "debt", "goal", "emergency", "reserve", "retire", "saving", "scenario", "what if", "project", "forecast", "budget", "recurring", "subscription", "insight", "okay financially", "doing okay", "plan")):
        domains.add("planning")
    if any(k in q for k in ("doc", "pdf", "form 16", "form16", "26as", "ais", "upload", "mismatch", "reconcil", "evidence", "page", "receipt", "slip")):
        domains.add("documents")
    if any(k in q for k in ("fraud", "flag", "suspicious", "shady", "risk", "alert", "anomal", "crypto", "score", "wire", "weird")):
        domains.add("risk")
    if any(k in q for k in ("spend", "expense", "income", "merchant", "category", "tx", "transaction", "cash", "food", "bill", "gym", "nov", "dec", "month", "day", "above", "count", "ratio", "percent")):
        domains.add("transactions")

    if not domains:
        domains.update({"transactions", "risk", "documents"})
        always_include.update({"get_financial_position", "get_spending_forecast", "get_proactive_financial_insights"})

    selected: set[str] = set(always_include)
    for spec in reg.list_specs(role="user", include_restricted=True):
        if spec.domain in domains:
            # Exclude giant simulation schemas unless explicitly tax/planning/scenario oriented
            if spec.name == "simulate_financial_scenario" and not any(k in q for k in ("what if", "simulate", "scenario", "grow", "increase", "decrease", "prepay", "loan", "emi", "salary")):
                continue
            selected.add(spec.name)
    return selected


def _make_follow_ups(decision: RoutingDecision, trace: list[ToolExecutionSummary], conflicts: list[str]) -> list[str]:
    out: list[str] = []
    if conflicts:
        out.append("Review conflicting financial facts and evidence quotes")
    if any(t.tool_name == "get_document_reconciliation_findings" and t.ok for t in trace):
        out.append("Inspect Form 16 vs Form 26AS evidence details")
    if decision.resolved_fy:
        out.append(f"Compare Old vs New tax regime for {decision.resolved_fy}")
    if any(not t.ok for t in trace):
        out.append("Retry after required infrastructure or document data is available")
    return out[:4]


async def run_unified_agent(
    *,
    ctx: ExecutionContext,
    question: str,
    provider: ModelProvider | None = None,
    registry: ToolRegistry | None = None,
    history: list[dict[str, str]] | None = None,
    conv_store: InMemoryConversationStore | None = None,
    on_event: EventCallback | None = None,
) -> AgentResponseContract:
    started = time.perf_counter()
    reg = registry or _DEFAULT_REGISTRY
    store = conv_store or DEFAULT_CONVERSATION_STORE

    async def _emit(ev: str, data: dict[str, Any]) -> None:
        if on_event is not None:
            await on_event(ev, data)

    await _emit("run_started", {"agent_version": AGENT_VERSION, "prompt_version": PROMPT_VERSION, "registry_version": TOOL_REGISTRY_VERSION})

    if ctx.cancel_event.is_set():
        await _emit("run_cancelled", {"reason": "Cancelled before start."})
        return AgentResponseContract(
            run_id=ctx.run_id, conversation_id=str(ctx.conversation_id) if ctx.conversation_id else None,
            status="cancelled", execution_mode="fast_path", reply="Execution cancelled.",
        )

    # 1. Hard policy gate OUTSIDE the LLM
    allowed, block_code, block_msg = check_user_request_policy(question)
    if not allowed:
        await _emit("response_completed", {"status": "refused", "reason": block_code})
        return AgentResponseContract(
            run_id=ctx.run_id,
            conversation_id=str(ctx.conversation_id) if ctx.conversation_id else None,
            status="refused",
            execution_mode="fast_path",
            intents=["unsupported_or_prohibited"],
            reply=block_msg or "Request blocked by security policy.",
            warnings=[f"Policy block: {block_code}"],
            verification=VerificationReport(passed=True, checks_run=["hard_policy_gate"]),
            metrics={"latency_ms": round((time.perf_counter() - started) * 1000, 2), "policy_code": block_code},
        )

    # 2. Load server-side conversation history if bound
    hist = list(history or [])
    if ctx.conversation_id is not None and not hist:
        hist = store.context_history(ctx.user_id, str(ctx.conversation_id), limit=8)
        rec = store.get(ctx.user_id, str(ctx.conversation_id))
        if rec and rec.active_financial_year and not ctx.active_financial_year:
            ctx.active_financial_year = rec.active_financial_year

    # 3. Intent routing, FY resolution, clarification check
    decision = classify_and_route(question, now=ctx.now, tz_name=ctx.tz_name, active_fy=ctx.active_financial_year)
    if decision.needs_clarification:
        await _emit("clarification_required", {"question": decision.clarification_question})
        return AgentResponseContract(
            run_id=ctx.run_id,
            conversation_id=str(ctx.conversation_id) if ctx.conversation_id else None,
            status="clarification_required",
            execution_mode="fast_path",
            intents=decision.intents,
            reply=decision.clarification_question or "Please clarify which financial year applies.",
            missing_information=["financial_year"],
            suggested_follow_ups=["Use FY 2025-26", "Use FY 2024-25"],
            metrics={"latency_ms": round((time.perf_counter() - started) * 1000, 2)},
        )

    trace: list[ToolExecutionSummary] = []
    payloads: list[dict[str, Any]] = []
    citations: list[Citation] = []
    tables: list[TableSpec] = []
    charts: list[ChartSpec] = []
    warnings: list[str] = []
    assumptions: list[str] = []
    missing_info: list[str] = []
    reply = ""
    status: str = "completed"

    # 4A. FAST PATH (zero LLM call!)
    if decision.mode == "fast_path" and decision.fast_path_tool:
        tname = decision.fast_path_tool
        await _emit("tool_started", {"tool_name": tname, "mode": "fast_path"})
        payload, summary, cites = await reg.execute(ctx, "fp_1", tname, decision.fast_path_args)
        trace.append(summary)
        if summary.ok:
            payloads.append(payload)
            citations.extend(cites)
            await _emit("tool_completed", {"tool_name": tname, "row_count": summary.row_count, "duration_ms": summary.duration_ms})
            if cites:
                await _emit("evidence_available", {"count": len(cites)})
            reply, tables, charts, follow_ups = _compose_deterministic_reply(tname, payload)
        else:
            await _emit("tool_failed", {"tool_name": tname, "error_code": summary.error_code, "error": summary.error})
            status = "unavailable" if summary.error_code in ("private_data_gate_closed", "dependency_unavailable") else "failed"
            reply = f"Unable to complete `{tname}`: {summary.error}"
            follow_ups = ["Search public reviewed tax rules instead"]

    # 4B. COMPLEX WORKFLOW PATH (parallel safe read subtasks + bounded synthesis)
    elif decision.mode == "complex_workflow":
        subtasks = _plan_complex_subtasks(decision, question)

        async def _exec_sub(idx: int, name: str, args: dict[str, Any]):
            await _emit("tool_started", {"tool_name": name, "subtask": idx + 1})
            p, s, c = await reg.execute(ctx, f"wf_{idx+1}", name, args)
            await _emit("tool_completed" if s.ok else "tool_failed", {"tool_name": name, "ok": s.ok, "error": s.error})
            return p, s, c

        results = await asyncio.gather(*[_exec_sub(i, n, a) for i, (n, a) in enumerate(subtasks)])
        lines: list[str] = [f"**Multi-Step Analysis ({decision.resolved_fy or 'Current Period'})**"]
        ok_count = 0
        for p, s, c in results:
            trace.append(s)
            if s.ok:
                ok_count += 1
                payloads.append(p)
                citations.extend(c)
                lines.append(f"- **{s.tool_name}**: {s.summary}")
                for finding in (p.get("findings") or [])[:5]:
                    diff_val = finding.get("computed_difference")
                    diff_str = f" (diff ₹{float(diff_val):,.2f})" if diff_val is not None else ""
                    lines.append(f"  - [{finding.get('severity', 'info')}] {finding.get('explanation', finding.get('finding_type', 'finding'))}{diff_str}")
                for fact in (p.get("facts") or [])[:6]:
                    amt_val = fact.get("amount")
                    amt_str = f"₹{float(amt_val):,.2f}" if amt_val is not None else "unknown"
                    lines.append(f"  - Fact `{fact.get('field_key')}`: {amt_str} ({fact.get('doc_title', 'doc')} p.{fact.get('page_number', '?')})")
                if p.get("conflicts"):
                    for cf in p["conflicts"]:
                        lines.append(f"  - Conflict: {cf.get('message', cf)}")
            else:
                lines.append(f"- **{s.tool_name}** (unavailable/failed): {s.error}")
        if ok_count == 0:
            status = "unavailable"
        elif ok_count < len(results):
            status = "partial"
        reply = "\n".join(lines)
        follow_ups = _make_follow_ups(decision, trace, [])

    # 4C. STANDARD AGENT PATH (bounded LLM tool-calling loop)
    else:
        if provider is None:
            status = "unavailable"
            reply = "The AI model provider is not configured (GROQ_API_KEY missing). Deterministic fast-path queries (spending totals, budgets, public tax rules) remain available without an LLM."
            follow_ups = ["Total spending this month", "Search 87A rebate rules for FY 2025-26"]
            await _emit("run_failed", {"error_code": "provider_unavailable", "message": reply})
        else:
            messages: list[dict[str, Any]] = [
                {"role": "system", "content": build_system_prompt(ctx.now, ctx.tz_name, ctx.currency_code, decision.resolved_fy)},
                *[{"role": h["role"], "content": h["content"]} for h in hist[-8:]],
                {"role": "user", "content": question},
            ]
            allowed_tool_names = _select_tool_names_for_decision(reg, decision, question)
            openai_tools = reg.export_openai_tools(role=ctx.role, allowed_names=allowed_tool_names)
            sql_failures = 0
            llm_errors = 0

            for step in range(ctx.budget.max_model_calls):
                if ctx.cancel_event.is_set() or (time.perf_counter() - started) > ctx.budget.max_wall_seconds:
                    status = "cancelled" if ctx.cancel_event.is_set() else "partial"
                    reply = reply or "Execution stopped due to cancellation or time budget."
                    break
                if (ctx.input_tokens + ctx.output_tokens) >= ctx.budget.max_tokens:
                    status = "partial"
                    warnings.append("Token budget reached before final synthesis.")
                    reply = reply or "Token budget reached; partial tool results attached below."
                    break

                try:
                    ctx.model_calls += 1
                    resp = await provider.chat(messages, openai_tools)
                    ctx.input_tokens += resp.input_tokens
                    ctx.output_tokens += resp.output_tokens
                except ProviderUnavailable as exc:
                    log.error("LLM unavailable: %s", exc)
                    status = "unavailable"
                    reply = "The configured AI model is unavailable for this API key. Update `LLM_MODEL` or verify provider access."
                    break
                except ProviderError as exc:
                    llm_errors += 1
                    if llm_errors > 1:
                        status = "failed"
                        reply = "The AI model provider failed after retry. No answer was fabricated."
                        break
                    await asyncio.sleep(0.05 * llm_errors)
                    messages.append({"role": "user", "content": "Previous response was invalid. Retry with valid JSON tool arguments."})
                    continue

                if not resp.tool_calls:
                    reply = (resp.content or "").strip()
                    if not reply:
                        status = "failed"
                        reply = "The model returned an empty response; refusing to emit a blank answer."
                    break

                calls = resp.tool_calls[:3]
                messages.append({
                    "role": "assistant",
                    "content": resp.content or "",
                    "tool_calls": [{"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}} for c in calls],
                })
                for tc in calls:
                    await _emit("tool_started", {"tool_name": tc.name, "call_id": tc.id})
                    payload, summary, cites = await reg.execute(ctx, tc.id, tc.name, tc.arguments)
                    trace.append(summary)
                    if summary.ok:
                        payloads.append(payload)
                        citations.extend(cites)
                        await _emit("tool_completed", {"tool_name": tc.name, "row_count": summary.row_count})
                        if cites:
                            await _emit("evidence_available", {"count": len(cites)})
                    else:
                        await _emit("tool_failed", {"tool_name": tc.name, "error_code": summary.error_code, "error": summary.error})
                        if tc.name == "run_sql_query":
                            sql_failures += 1
                    wrapped = wrap_untrusted_context(tc.name, json.dumps(payload, default=str))
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": wrapped})

                if sql_failures > ctx.budget.max_sql_retries:
                    status = "partial"
                    reply = "I could not get a valid SQL result after multiple attempts, so I will not guess."
                    break
            else:
                if not reply:
                    status = "partial"
                    reply = "Maximum reasoning steps reached; review the verified tool traces below."
            follow_ups = _make_follow_ups(decision, trace, [])

    # 5. Deterministic verification BEFORE marking completed
    verification = verify_agent_response(
        reply=reply,
        tool_trace=trace,
        tool_payloads=payloads,
        citations=citations,
        require_numeric_grounding=decision.mode == "standard" and bool(payloads),
    )
    if verification.warnings:
        warnings.extend(verification.warnings)
    if not verification.passed and status == "completed":
        status = "partial"

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

    # 6. Persist conversation turn (marked by origin so model replies are never treated as evidence!)
    if ctx.conversation_id is not None:
        store.append_message(
            ctx.user_id, str(ctx.conversation_id),
            role="user", content=question, origin="user_statement",
            run_id=ctx.run_id, active_fy=decision.resolved_fy,
        )
        store.append_message(
            ctx.user_id, str(ctx.conversation_id),
            role="assistant", content=reply, origin="model_explanation",
            run_id=ctx.run_id,
            last_tool_summary="; ".join(f"{t.tool_name}:{'ok' if t.ok else 'err'}" for t in trace[:4]) or None,
        )

    contract = AgentResponseContract(
        run_id=ctx.run_id,
        conversation_id=str(ctx.conversation_id) if ctx.conversation_id else None,
        status=status,  # type: ignore[arg-type]
        execution_mode=decision.mode,
        intents=decision.intents,
        reply=reply,
        citations=citations,
        assumptions=assumptions,
        warnings=list(dict.fromkeys(warnings)),
        missing_information=missing_info,
        tables=tables,
        charts=charts,
        suggested_follow_ups=follow_ups,
        available_actions=["retry", "inspect_evidence", "export_report"] if trace else ["retry"],
        tool_trace=trace,
        verification=verification,
        metrics={
            "agent_version": AGENT_VERSION,
            "prompt_version": PROMPT_VERSION,
            "registry_version": TOOL_REGISTRY_VERSION,
            "latency_ms": elapsed_ms,
            "model_calls": ctx.model_calls,
            "tool_calls": ctx.tool_calls,
            "input_tokens": ctx.input_tokens,
            "output_tokens": ctx.output_tokens,
        },
    )

    if status in ("failed", "unavailable"):
        await _emit("run_failed", {"status": status, "reply": reply})
    elif status == "cancelled":
        await _emit("run_cancelled", {"status": status})
    else:
        await _emit("response_delta", {"text": reply})
        await _emit("response_completed", contract.model_dump(mode="json"))

    return contract
