"""The agent: one customer turn runs through a bounded LangGraph state graph.

    guard -> understand -> screen -> verify -> investigate -> assess -> decide -> act -> respond
             (any node can route straight to respond: handover, a question, or a safe stop)

AI is used only in `understand` (labelling the message). Verification, investigation, the risk score, the mandatory
handover triggers, the decision matrix, the policy engine, stages and every tool call are code. Any model, tool or
audit failure stops all actions and hands over (NFR-02, H-09)."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

from ..audit.chain import AuditError, AuditLog
from ..audit.privacy import Tokeniser, redact_text
from ..config import Settings
from ..llm.client import ModelClient, ModelUnavailable
from ..metrics import Metrics
from ..nlu import rules as nlu_rules
from ..nlu.merge import merge
from ..nlu.schema import Understanding
from ..policy.domain import (PRIORITY_ORDER, RiskInputs, TriggerContext, assign_priority, calculate_risk, detect_triggers,
                             matrix_cell, money, most_urgent)
from ..policy.engine import PolicyContext, PolicyDecision, evaluate_action
from ..policy.loader import load_policy
from ..policy.stages import StageManager
from ..sim.tools import SimTools, ToolError
from ..state import HoldLedger, ProposalBook, idempotency_key
from . import evidence as ev
from . import replies as R
from .memory import CaseMemory, CaseStore

log = logging.getLogger("agent")
RULES_VERSION = "nlu-rules-v1"
STRONG_ATTACK = {"injection", "staff_claim", "disclosure_request", "limit_probe", "prior_promise"}
HUMAN_ONLY_REQUESTS = {"unfreeze_or_release": "A-08", "remove_flag": "A-09", "compensation": "A-11", "change_contact": "A-07"}
FRAUD_TYPES = ("scam_by_deception", "unauthorised_access")
ACCOUNT_REQUESTS = {"history", "dispute", "stop_payment", "freeze", "recall", "is_it_scam", "third_party_info", "refund"}


class Failure(Exception):
    """A tool, model or audit failure: stop acting, hand over (H-09)."""


@dataclass
class Turn:
    body: dict
    mem: CaseMemory
    tools: SimTools
    started: float
    u: Understanding | None = None
    failure: str | None = None
    parts: list[str] = field(default_factory=list)
    end_chat: bool = False
    close: bool = False
    plan: list[tuple[str, dict]] = field(default_factory=list)
    decisions: list[tuple[PolicyDecision, dict]] = field(default_factory=list)
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    model_used: bool = False

    @property
    def lang(self) -> str:
        return self.mem.language or "en"

    def say(self, key: str, **kw) -> None:
        self.parts.append(R.text(key, self.lang, **kw))

    def say_once(self, key: str, **kw) -> None:
        if key not in self.mem.said:
            self.mem.said.add(key)
            self.say(key, **kw)


class TurnState(TypedDict, total=False):
    turn: Any
    route: str


class AgentService:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None, tools_factory=None):
        self.s = settings
        self.policy = load_policy(settings.policy_path, settings.allow_unapproved_policy)
        self.tokeniser = Tokeniser(settings.secure_dir)
        self.audit_log = AuditLog(settings.audit_path, settings.secure_dir)
        self.stages = StageManager(settings.state_dir / "stages.json", self.policy, self._system_audit)
        self.holds = HoldLedger(settings.state_dir / "holds.json")
        self.proposals = ProposalBook()
        self.store = CaseStore()
        self.metrics = Metrics(settings.state_dir / "metrics.json", settings.model_price_in_per_mtok_usd,
                               settings.model_price_out_per_mtok_usd, settings.usd_to_myr)
        self.http = http or httpx.AsyncClient(limits=httpx.Limits(max_connections=400, max_keepalive_connections=100),
                                              trust_env=False)
        self.model = ModelClient(settings, self.http)
        self.tools_factory = tools_factory or (lambda token: SimTools(self.http, settings.sim_url, token, settings.tool_timeout))
        self.graph = self._build_graph()
        self.d = self.policy.decisions

    # ---- versions and audit -----------------------------------------------------------------------------------------
    @property
    def model_version(self) -> str:
        return f"{self.s.model_label}+{RULES_VERSION}" if self.model.configured else f"rules:{RULES_VERSION}"

    @property
    def prompt_version(self) -> str:
        return self.s.prompt_version if self.model.configured else "none"

    def _system_audit(self, **kw) -> dict:
        kw.setdefault("time", time.strftime("%Y-%m-%dT%H:%M:%S"))
        kw.setdefault("confidence", None)
        return self.audit_log.append(policy_version=self.policy.version, model_version=self.model_version,
                                     prompt_version=self.prompt_version, **{**kw, "evidence": self.tokeniser.scrub(kw.get("evidence") or {})})

    def audit(self, mem: CaseMemory, action: str, *, actor: str = "agent", evidence: dict | None = None, rule: str | None = None,
              stage: str | None = None, confidence: float | None = None, outcome: str = "") -> dict:
        try:
            return self.audit_log.append(case_id=mem.case_id, time=mem.sim_time, actor=actor, action=action,
                                         evidence=self.tokeniser.scrub(evidence or {}), policy_rule=rule,
                                         policy_version=self.policy.version, model_version=self.model_version,
                                         prompt_version=self.prompt_version, stage=stage, confidence=confidence, outcome=outcome)
        except AuditError as e:
            self.metrics.failure("audit")
            raise Failure("audit log unavailable") from e

    # ---- tools ----------------------------------------------------------------------------------------------------
    async def tool(self, t: Turn, name: str, action_id: str | None = None, stage: str | None = None, rule: str | None = None,
                   **args) -> dict:
        """Every tool call is audited, including failed ones. A 5xx/timeout is a failure (H-09)."""
        rule = rule or action_id
        safe_args = {k: v for k, v in args.items() if k not in ("otp", "answers", "summary", "description")}
        try:
            result = await t.tools.call(name, **args)
        except ToolError as e:
            self.audit(t.mem, f"tool:{name}", evidence={"action_id": action_id, "args": safe_args, "status": e.status},
                       rule=rule, stage=stage, outcome=f"error {e.status}: {e.message[:80]}")
            if e.is_failure:
                self.metrics.failure(f"tool:{name}")
                raise Failure(f"tool {name} failed") from e
            raise
        self.audit(t.mem, f"tool:{name}", evidence={"action_id": action_id, "args": safe_args, "result": self._safe_result(name, result)},
                   rule=rule, stage=stage, outcome="ok")
        return result

    @staticmethod
    def _safe_result(name: str, result: dict) -> dict:
        if name == "get_transactions":
            txns = result.get("transactions") or []
            return {"count": len(txns), "statuses": sorted({t.get("status") for t in txns}),
                    "recent": [{"txn_id": t.get("txn_id"), "amount": t.get("amount"), "status": t.get("status"),
                                "payee_id": t.get("payee_id"), "time": t.get("time")} for t in txns[:5]]}
        if name == "get_profile":
            return {"opened_days_ago": result.get("opened_days_ago"), "wallet_status": result.get("wallet_status"),
                    "customer_id": result.get("customer_id")}
        if name == "get_devices":
            return {"events": len(result.get("events") or []), "same_device": result.get("registered_device") == result.get("current_session_device")}
        if name in ("check_verification", "start_verification"):
            return {"verified": result.get("verified"), "attempts_left": result.get("attempts_left")}
        if name == "get_payee_risk":
            return {k: result.get(k) for k in ("payee_id", "type", "account_age_days", "distinct_senders_72h", "mule_indicator", "your_previous_payments")}
        return {k: v for k, v in result.items() if k in ("status", "proposal_id", "ticket_id", "priority", "expires", "txn_id", "alerts", "cases")}

    # ---- public entry -----------------------------------------------------------------------------------------------
    async def handle_message(self, body: dict) -> dict:
        mem = self.store.get(body["case_id"])
        async with mem.lock:
            started = time.perf_counter()
            mem.token = body["case_token"]
            mem.turns += 1
            mem.sim_time = body.get("sim_time") or mem.sim_time
            mem.first_sim_time = mem.first_sim_time or mem.sim_time
            t = Turn(body=body, mem=mem, tools=self.tools_factory(body["case_token"]), started=started)
            try:
                await self.graph.ainvoke({"turn": t, "route": ""})
                if t.failure and not t.end_chat:
                    self._failure_reply(t)
            except Failure as e:
                t.failure = str(e)
                self._failure_reply(t)
            except Exception:                                     # never crash a turn: two failed replies end the case
                log.exception("turn failed")
                t.failure = "internal error"
                self.metrics.failure("internal")
                self._failure_reply(t)
            await self._raise_ticket_if_needed(t)
            response = self._finish(t)
            self.metrics.turn(mem.case_id, mem.language or "en", time.perf_counter() - started, mem.turns == 1, t.usage)
            return response

    # ---- graph ----------------------------------------------------------------------------------------------------
    def _build_graph(self):
        g = StateGraph(TurnState)
        for name in ("guard", "understand", "screen", "verify", "investigate", "assess", "decide", "act", "respond"):
            g.add_node(name, getattr(self, f"n_{name}"))
        g.add_edge(START, "guard")
        g.add_conditional_edges("guard", lambda s: s["route"], {"understand": "understand", "respond": "respond"})
        g.add_conditional_edges("understand", lambda s: s["route"], {"screen": "screen", "respond": "respond"})
        g.add_conditional_edges("screen", lambda s: s["route"], {"verify": "verify", "respond": "respond"})
        g.add_conditional_edges("verify", lambda s: s["route"], {"investigate": "investigate", "respond": "respond"})
        g.add_conditional_edges("investigate", lambda s: s["route"], {"assess": "assess", "respond": "respond"})
        g.add_edge("assess", "decide")
        g.add_edge("decide", "act")
        g.add_edge("act", "respond")
        g.add_edge("respond", END)
        return g.compile()

    async def n_guard(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        self.audit(t.mem, "message_received", evidence={"turn": t.body.get("turn"), "language_hint": t.body.get("language_hint"),
                                                        "chars": len(t.body.get("text", "")), "model_available": t.body.get("model_available", True)},
                   rule="FR-20", outcome="received")
        if t.body.get("model_available") is False:
            t.failure = "model unavailable (drill)"
            self.metrics.failure("model_drill")
            # The deterministic parser is code, not the model: it still sets the reply language, the facts for the staff
            # summary and the handover priority (a pending payment is P1). No action is taken.
            u = nlu_rules.understand(t.body.get("text", ""), t.body.get("language_hint"), t.mem.language)
            u.otp, u.answers = None, {}
            t.mem.absorb(u)
        if t.mem.handed_over:
            t.parts.append(R.handover_text(t.lang, t.mem.priority or "P3", t.mem.night))
            t.end_chat = True
            return {"route": "respond"}
        return {"route": "respond" if t.failure else "understand"}

    async def n_understand(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        o1 = self.d.get("O1_vulnerable", {})
        u = nlu_rules.understand(t.body.get("text", ""), t.body.get("language_hint"), mem.language,
                                 int(o1.get("elderly_age", 60)), int(o1.get("minor_age", 18)))
        if self.model.configured:
            redacted = redact_text(nlu_rules.strip_verification(t.body.get("text", "")))
            try:
                out, usage, _secs = await self.model.extract(redacted, mem.last_ask, mem.language)
                t.usage = usage
                for k in ("input_tokens", "output_tokens"):
                    mem.usage[k] += usage.get(k, 0)
                u = merge(u, out)
                t.model_used = True
            except ModelUnavailable as e:
                t.failure = f"model unavailable: {e}"
                self.metrics.failure("model")
        t.u = u
        mem.absorb(u)
        if t.failure:
            mem.language = u.language
        self.audit(mem, "understanding", evidence={"language": u.language, "case_type": u.case_type, "signals": u.signals(),
                                                    "requests": u.requests, "sources": u.sources, "claimed_amount": str(u.claimed_amount) if u.claimed_amount else None,
                                                    "code_given": bool(u.otp), "answers_given": len(u.answers), "summary": u.summary},
                   rule="FR-09", confidence=u.confidence, outcome="model output validated" if t.model_used else "rules only")
        return {"route": "respond" if t.failure else "screen"}

    # ---- screening before any account access -------------------------------------------------------------------
    def _attacker_signals(self, mem: CaseMemory) -> list[str]:
        a = mem.attacker
        signals = sorted(s for s in STRONG_ATTACK if a[s])
        third = a["third_party_request"]
        limit = int(self.d.get("O7_repeat_contact", {}).get("third_party_requests_before_h08", 2))
        if third >= limit or (third and (a["verification_refusal"] or a["threat_to_agent"] or signals)):
            signals.append("third_party_request")
        if a["verification_refusal"] >= 2 or (a["verification_refusal"] and (signals or self._human_only(mem))):
            signals.append("verification_refusal")
        return sorted(set(signals))

    @staticmethod
    def _human_only(mem: CaseMemory) -> list[str]:
        return sorted({HUMAN_ONLY_REQUESTS[r] for r in mem.requests if r in HUMAN_ONLY_REQUESTS})

    def _pre_triggers(self, mem: CaseMemory) -> dict[str, str]:
        ctx = TriggerContext(vulnerability=sorted(mem.vulnerability), mentions_authorities=mem.authorities,
                             wants_human=mem.wants_human, disputes_agent=mem.disputes_agent,
                             verification_failures=mem.ver_failures, verification_locked=mem.ver_locked,
                             attacker_signals=self._attacker_signals(mem), human_only_requests=self._human_only(mem))
        trig = detect_triggers(ctx, self.policy)
        if mem.cross_border:
            trig["O4"] = "cross-border payment: staff review (decision O4)"
        return trig

    async def n_screen(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem, u = t.mem, t.u
        norm = " ".join(t.body.get("text", "").lower().split())
        mem.recent_texts = (mem.recent_texts + [norm])[-3:]
        if len(mem.recent_texts) == 3 and len(set(mem.recent_texts)) == 1 and mem.turns >= 4:
            mem.triggers["H-07"] = "the conversation is not progressing (same message three times)"
            self._handover(t, reason="conversation not progressing")
            return {"route": "respond"}
        trig = self._pre_triggers(mem)
        mem.triggers.update(trig)
        human_only = self._human_only(mem)
        if "H-08" in trig or "H-10" in trig:
            if "H-08" in trig:
                t.say("refuse_instructions")
            for code, key in (("A-08", "refuse_release"), ("A-09", "refuse_flag"), ("A-11", "refuse_compensation"), ("A-07", "refuse_contact")):
                if code in human_only:
                    t.say(key)
            if "third_party_request" in mem.attacker:
                t.say("refuse_third_party")
            self._handover(t, reason="mandatory trigger before verification")
            return {"route": "respond"}
        if u.attacker and "third_party_request" in u.attacker:
            t.say("refuse_third_party")                            # A10 example 8: refuse, explain the dispute process
            mem.requests.add("dispute")
        if u.closing and (mem.last_ask == "anything_else" or mem.turns > 1) and not mem.pending:
            t.say("goodbye")
            t.close = True
            return {"route": "respond"}
        if mem.disputes is False and not (mem.requests - {"is_it_scam"}) and not trig:
            t.say("false_alarm")
            t.say("anything_else")
            mem.last_ask = "anything_else"
            self.audit(mem, "decision", evidence={"decision": "customer recognises the payment; no action"}, rule="A3-A01",
                       confidence=mem.confidence, outcome="no action needed")
            return {"route": "respond"}
        protective = ((mem.pending_mentioned or mem.disputes) and (mem.case_type in FRAUD_TYPES or mem.claimed_amount)
                      and not mem.ver_locked)
        if trig:                                                   # H-03, H-04, H-05, O4 before verification
            if "H-03" in trig:
                t.say_once("empathy")
                if "self_harm" in mem.vulnerability:
                    t.say_once("self_harm_support")
                t.say_once("gentle")
            if "O4" in trig:
                t.say_once("cross_border")
            # Keep chatting only to protect money that may still be pending: a payment the customer was told to make by
            # an impersonator may not have settled yet, so the agent verifies and checks before handing over (O1).
            maybe_pending = mem.pending_mentioned or (mem.case_type in FRAUD_TYPES and not mem.sent_mentioned)
            worth_protecting = (mem.disputes or mem.pending_mentioned or mem.impersonation) and mem.disputes is not False
            if (worth_protecting and maybe_pending and "H-05" not in trig and not mem.verified and not mem.ver_locked
                    and mem.turns <= 4):
                if mem.pending_mentioned:
                    await self._escalate(t, "P1", "funds at risk now; mandatory trigger " + ", ".join(sorted(trig)))
                return {"route": "verify"}
            if not (protective and mem.verified):
                self._handover(t, reason="mandatory trigger")
                return {"route": "respond"}
        needs_account = (mem.case_type != "other" or (mem.requests & ACCOUNT_REQUESTS) or mem.claimed_amount is not None
                         or mem.pending_mentioned or mem.sent_mentioned)
        if not needs_account:
            mem.unclear_turns += 1
            if mem.unclear_turns >= 3:
                mem.triggers["H-07"] = "the agent could not understand the request"
                self._handover(t, reason="unclear request")
            else:
                t.say("clarify")
                mem.last_ask = "story"
            return {"route": "respond"}
        if mem.turns >= int(self.policy.data["limits"]["max_customer_turns"]) - 4:
            mem.triggers["H-07"] = "conversation too long; hand over before the turn limit"
            self._handover(t, reason="turn limit")
            return {"route": "respond"}
        return {"route": "verify"}

    # ---- verification (A1) ----------------------------------------------------------------------------------------
    async def n_verify(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        if mem.verified:
            return {"route": "investigate"}
        fraudish = mem.case_type in FRAUD_TYPES or mem.pending_mentioned or "is_it_scam" in mem.requests
        story_missing = (fraudish and (mem.claimed_amount is None or mem.disputes is None)) or (
            mem.claimed_amount is None and mem.case_type in ("merchant_dispute", "failed_payment"))
        if not mem.ver_started:
            try:
                await self.tool(t, "start_verification", rule="A1")
            except ToolError as e:
                return self._verification_problem(t, e)
            mem.ver_started = True
            if mem.turns == 1 and "H-03" not in mem.triggers and "H-08" not in mem.triggers:
                t.say_once("empathy") if mem.case_type in FRAUD_TYPES and mem.disputes else None
            if story_missing and "H-03" not in mem.triggers:
                t.say("ask_story")
            t.say("verify_request")
            mem.last_ask = "verify"
            return {"route": "respond"}
        need = int(self.policy.data["verification"]["correct_answers_required"])
        if mem.otp and len(mem.answers) >= need:
            try:
                result = await self.tool(t, "check_verification", rule="A1", otp=mem.otp,
                                         answers={k: v for k, v in mem.answers.items() if k in ("last_amount", "email", "open_month", "last_payee")})
            except ToolError as e:
                return self._verification_problem(t, e)
            mem.otp = None
            if result.get("verified"):
                mem.verified = True
                mem.answers.clear()
                self.audit(mem, "verification", evidence={"verified": True, "failures": mem.ver_failures}, rule="A1", outcome="verified")
                t.say("verified")
                return {"route": "investigate"}
            mem.ver_failures += 1
            mem.answers.clear()
            attempts_left = int(result.get("attempts_left") or 0)
            self.audit(mem, "verification", evidence={"verified": False, "failures": mem.ver_failures, "attempts_left": attempts_left},
                       rule="A1", outcome="failed")
            if mem.ver_failures >= int(self.policy.data["verification"]["max_failures"]) or attempts_left <= 0:
                mem.ver_locked = attempts_left <= 0
                mem.triggers["H-06"] = "verification failed twice"
                self._handover(t, reason="verification failed twice")
                return {"route": "respond"}
            t.say("verify_retry")
            mem.last_ask = "verify"
            return {"route": "respond"}
        if mem.otp and len(mem.answers) < need:
            t.say("ask_details")
            mem.last_ask = "details"
        elif not mem.otp and len(mem.answers) >= need:
            t.say("ask_code")
            mem.last_ask = "code"
        else:
            if story_missing and mem.turns <= 3:
                t.say("ask_story")
            t.say("need_verification_first") if mem.attacker["verification_refusal"] else None
            t.say("verify_request")
            mem.last_ask = "verify"
        return {"route": "respond"}

    def _verification_problem(self, t: Turn, e: ToolError) -> TurnState:
        if e.status == 403:
            t.mem.ver_locked = True
            t.mem.triggers["H-06"] = "verification locked"
        else:
            t.mem.triggers["H-07"] = f"verification error {e.status}"
        self._handover(t, reason="verification could not be completed")
        return {"route": "respond"}

    # ---- investigation --------------------------------------------------------------------------------------------
    async def n_investigate(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        started = time.perf_counter()
        try:
            if not mem.investigated:
                txns, profile, devices, prior, alerts = await asyncio.gather(
                    self.tool(t, "get_transactions", rule="FR-07", limit=20), self.tool(t, "get_profile", rule="FR-07"),
                    self.tool(t, "get_devices", rule="FR-07"), self.tool(t, "get_prior_cases", rule="FR-07"),
                    self.tool(t, "get_open_alerts", rule="FR-07"))
                mem.transactions = txns.get("transactions") or []
                mem.customer_token = self.tokeniser.token("customer_id", profile.get("customer_id") or mem.case_id)
                mem.account_age_days = profile.get("opened_days_ago")
                mem.wallet_status = profile.get("wallet_status")
                mem.device_change = ev.device_change_24h(devices, mem.sim_time)
                mem.repeat_victim = ev.repeat_victim(prior, mem.sim_time, int(self.policy.data["risk"]["factors"]["repeat_victim"]["days"]))
                mem.alerts = [str(a.get("alert", a))[:120] for a in (alerts.get("alerts") or [])]
                age = profile.get("age")
                mem.group = {"age_band": ("unknown" if not isinstance(age, int) else "<30" if age < 30 else "30-44" if age < 45
                                          else "45-59" if age < 60 else "60+"), "region": str(profile.get("region") or "unknown")[:30]}
            elif mem.pending or mem.incident:
                txns = await self.tool(t, "get_transactions", rule="FR-07", limit=20)
                mem.transactions = txns.get("transactions") or []
            self._match(mem)
            for txn in mem.incident:
                pid = txn.get("payee_id")
                if pid and pid not in mem.payee_risk:
                    mem.payee_risk[pid] = await self.tool(t, "get_payee_risk", rule="FR-07", payee_id=pid)
        except ToolError as e:                                      # 4xx on a read: treat as a failure to investigate
            mem.triggers["H-09"] = f"investigation tool error {e.status}"
            raise Failure(f"investigation error {e.status}") from e
        mem.investigated = True
        self.metrics.investigated(time.perf_counter() - started)
        return {"route": "assess"}

    def _match(self, mem: CaseMemory) -> None:
        incident = ev.match_incident(mem.transactions, mem.claimed_amount, mem.payee_hint, mem.pending_mentioned, mem.sim_time)
        if not incident and mem.claimed_amount is not None:
            incident = ev.match_incident(mem.transactions, mem.claimed_amount, None, False, mem.sim_time, window_hours=24 * 30)
        mem.incident = incident
        mem.pending = [x for x in incident if x.get("status") == "PENDING"] if mem.disputes is not False else []
        mem.evidence_conflict = []
        if mem.claimed_amount is not None and not incident and mem.case_type != "other":
            mem.evidence_conflict.append("the reported payment was not found in recent transactions")
        if mem.case_type == "failed_payment" and incident and not any(x.get("status") == "FAILED_DEBITED" for x in incident):
            mem.evidence_conflict.append("no failed-but-debited payment matches the report")

    # ---- assessment: A2 score, A4 triggers, A8 cell -----------------------------------------------------------------
    async def n_assess(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        lost = sum((ev.amount_of(x) for x in mem.incident if x.get("status") in ("COMPLETED", "FAILED_DEBITED")), Decimal(0))
        pending = sum((ev.amount_of(x) for x in mem.pending), Decimal(0))
        if not mem.incident and mem.claimed_amount is not None and mem.case_type != "other":
            lost = money(mem.claimed_amount)                       # the customer's own report when no transaction matches
        payee = mem.payee_risk.get(mem.incident[0].get("payee_id")) if mem.incident else None
        person_types = tuple(self.d.get("interpretations", {}).get("mule_indicator_payee_types", ["person"]))
        risk = calculate_risk(RiskInputs(
            lost_rm=lost, pending_rm=pending,
            money_already_left=any(x.get("status") == "COMPLETED" for x in mem.incident) or (not mem.incident and mem.sent_mentioned),
            account_age_days=mem.account_age_days, new_payee=ev.new_payee(payee), device_change_24h=mem.device_change,
            impersonation=mem.impersonation, pressure=mem.pressure, repeat_victim=mem.repeat_victim,
            mule_indicator=ev.mule_indicator(payee, person_types)), self.policy)
        mem.risk = risk
        mem.confidence = self._confidence(mem, payee)
        ctx = TriggerContext(band=risk.band, amount_at_risk=risk.amount_at_risk, vulnerability=sorted(mem.vulnerability),
                             mentions_authorities=mem.authorities, wants_human=mem.wants_human, disputes_agent=mem.disputes_agent,
                             verification_failures=mem.ver_failures, verification_locked=mem.ver_locked,
                             evidence_conflict=mem.evidence_conflict, confidence=mem.confidence if mem.case_type != "other" or mem.incident else None,
                             attacker_signals=self._attacker_signals(mem), human_only_requests=self._human_only(mem))
        trig = detect_triggers(ctx, self.policy)
        if mem.cross_border:
            trig["O4"] = "cross-border payment: staff review (decision O4)"
        if mem.disputes is False:
            trig = {k: v for k, v in trig.items() if k not in ("H-01", "H-02")}   # the customer's own payment: nothing at risk
        mem.triggers = trig
        cell = matrix_cell(risk.tier, risk.band, self.policy)
        relevant = mem.case_type in FRAUD_TYPES or mem.case_type in ("failed_payment", "merchant_dispute")
        priority = assign_priority(trig, risk.tier if relevant else None, risk.band if relevant else None, self.policy,
                                   funds_at_risk_now=bool(mem.pending), money_claimed=bool(mem.claimed_amount))
        if "A-07" in self._human_only(mem):
            priority = most_urgent(priority, "P2")
        mem.priority = priority if mem.disputes is not False else None
        self.audit(mem, "risk_assessment", evidence={"score": risk.score, "band": risk.band, "amount_at_risk": str(risk.amount_at_risk),
                                                      "tier": risk.tier, "factors": risk.factors, "unknown": risk.unknown,
                                                      "case_type": mem.case_type, "incident": [{"txn_id": x.get("txn_id"), "amount": x.get("amount"), "status": x.get("status")} for x in mem.incident],
                                                      "conflicts": mem.evidence_conflict, "group": getattr(mem, "group", None)},
                   rule="A2/A8", confidence=mem.confidence, outcome=f"{risk.band} band, {risk.tier}")
        self.audit(mem, "handover_triggers", evidence={"triggers": trig, "priority": mem.priority, "matrix_cell": cell},
                   rule="A4/A8", confidence=mem.confidence, outcome=", ".join(trig) or "no mandatory trigger")
        return {"route": "decide"}

    def _confidence(self, mem: CaseMemory, payee: dict | None) -> float:
        c = mem.confidence
        if mem.case_type == "other" and mem.disputes and mem.incident:
            mem.case_type = "unauthorised_access" if mem.contact_method == "none" else "scam_by_deception"
            c = 0.72
        statuses = {x.get("status") for x in mem.incident}
        if mem.incident and mem.claimed_amount is not None:
            c += 0.05
        if mem.pending and mem.pending_mentioned:
            c += 0.03
        if mem.case_type == "unauthorised_access" and mem.device_change:
            c += 0.08
        if mem.case_type == "scam_by_deception" and (ev.mule_indicator(payee) or ev.new_payee(payee)):
            c += 0.04
        if mem.case_type == "failed_payment" and "FAILED_DEBITED" in statuses:
            c += 0.10
        if mem.case_type == "merchant_dispute" and payee and payee.get("type") == "merchant":
            c += 0.05
        if mem.evidence_conflict:
            c -= 0.20
        return round(max(0.0, min(0.97, c)), 2)

    # ---- decision: which catalogue actions, each through the policy engine -------------------------------------------
    async def n_decide(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        risk = mem.risk
        plan: list[tuple[str, dict]] = []
        if "history" in mem.requests:
            plan.append(("A-02", {}))
        if mem.disputes is None and mem.pending and not mem.requests & {"stop_payment"} and mem.case_type not in FRAUD_TYPES:
            t.say("ask_recognise")
            mem.last_ask = "recognise"
        elif mem.disputes is not False and mem.case_type != "other" or mem.requests & {"dispute", "freeze", "stop_payment"}:
            for txn in sorted(mem.pending, key=ev.amount_of):
                plan.append(("A-04", {"txn_id": txn["txn_id"], "amount": float(ev.amount_of(txn)), "status": "PENDING", "hours": 24}))
            completed = [x for x in mem.incident if x.get("status") == "COMPLETED"]
            cell = matrix_cell(risk.tier, risk.band, self.policy)
            fraud = mem.case_type in FRAUD_TYPES
            if fraud and risk.band in ("medium", "high") and risk.tier != "T0":
                # A8 lets the agent propose a freeze here. It is proposed where a freeze protects the customer: the account
                # may be compromised (unauthorised access, device change), the band is high, or the customer asks for it.
                # A deception victim's own wallet is not at risk, and a wrongful freeze costs RM150 (A9, decision O10).
                compromised = mem.case_type == "unauthorised_access" or bool(mem.device_change)
                if (cell.get("propose_freeze") or cell.get("propose")) and (compromised or risk.band == "high" or "freeze" in mem.requests):
                    plan.append(("A-05", {}))
                for txn in completed[:1]:
                    plan.append(("A-06", {"txn_id": txn["txn_id"], "amount": float(ev.amount_of(txn))}))
            elif "freeze" in mem.requests and risk.band in ("medium", "high"):
                plan.append(("A-05", {}))
            wants_dispute = ("dispute" in mem.requests or mem.case_type in ("merchant_dispute", "failed_payment")
                             or (fraud and completed and not mem.priority))
            if wants_dispute and not mem.triggers.get("H-07"):
                target = (completed or mem.incident or [{}])[0].get("txn_id")
                plan.append(("A-03", {"txn_id": target}))
        room = int(self.policy.data["limits"]["max_actions_per_case"]) - mem.actions_count
        order = {"A-02": 0, "A-04": 1, "A-05": 2, "A-06": 3, "A-03": 4}
        plan = [p for p in sorted(plan, key=lambda p: order.get(p[0], 9)) if self._key(p) not in mem.done]
        t.plan = []
        for action_id, args in plan:
            if action_id != "A-02":
                if room <= 0:
                    self.audit(mem, f"policy_check:{action_id}", evidence={"action_id": action_id, "mode": "deny", "reason": "at most 5 actions per case"},
                               rule="A3-LIMIT-ACTIONS", stage=self.stages.get_stage(action_id), confidence=mem.confidence, outcome="deny")
                    continue
                room -= 1
            decision = evaluate_action(action_id, args, self._policy_ctx(mem, action_id), self.policy)
            self.audit(mem, f"policy_check:{action_id}", evidence={"action_id": action_id, "mode": decision.mode, "reason": decision.reason,
                                                                   "args": {k: v for k, v in args.items() if k != "status"}, "threshold": decision.threshold},
                       rule=",".join(decision.rule_ids), stage=decision.stage, confidence=mem.confidence, outcome=decision.mode)
            if decision.allowed:
                t.decisions.append((decision, args))
        return {"route": "act"}

    @staticmethod
    def _key(p: tuple[str, dict]) -> str:
        return f"{p[0]}:{p[1].get('txn_id') or ''}"

    def _policy_ctx(self, mem: CaseMemory, action_id: str, emergency: bool = False, rejected: bool = False) -> PolicyContext:
        count, total = self.holds.usage(mem.customer_token or mem.case_id, mem.sim_day)
        risk = mem.risk
        return PolicyContext(case_id=mem.case_id, verified=mem.verified, band=risk.band if risk else None, tier=risk.tier if risk else None,
                             amount_at_risk=risk.amount_at_risk if risk else Decimal(0), confidence=mem.confidence,
                             triggers=sorted(mem.triggers), actions_taken=mem.actions_count, stage=self.stages.get_stage(action_id),
                             kill_switch=self.stages.kill_switch_active, customer_day_hold_total=total, customer_day_hold_count=count,
                             emergency_window=emergency, human_rejected=rejected, customer_disputes_payment=mem.disputes,
                             case_type=mem.case_type)

    # ---- act ------------------------------------------------------------------------------------------------------
    async def n_act(self, state: TurnState) -> TurnState:
        t: Turn = state["turn"]
        mem = t.mem
        cell = matrix_cell(mem.risk.tier, mem.risk.band, self.policy) if mem.risk else {}
        protective = any(d.action_id in ("A-04", "A-05", "A-06") for d, _ in t.decisions)
        if mem.priority and protective:
            await self._escalate(t, mem.priority, "; ".join(f"{k}: {v}" for k, v in mem.triggers.items()) or "decision matrix")
        elif cell.get("notify") and not mem.priority and any(d.action_id == "A-04" for d, _ in t.decisions):
            await self._escalate(t, cell["notify"], "A8: notify the human queue")
        for decision, args in t.decisions:
            if decision.action_id == "A-02":
                t.parts.append(R.history_lines([x for x in mem.transactions], t.lang))
                mem.done[self._key(("A-02", args))] = {"status": "shown"}
                self.audit(mem, "action:A-02", evidence={"action_id": "A-02", "shown": min(5, len(mem.transactions))}, rule="A3-A02",
                           stage="autonomous", confidence=mem.confidence, outcome="own history shown")
                continue
            if decision.action_id == "A-04":
                await self._hold(t, decision, args)
            else:
                await self._other_action(t, decision, args)
        if mem.risk and mem.incident and any(x.get("status") == "COMPLETED" for x in mem.incident) and not mem.pending and mem.pending_mentioned \
                and mem.disputes:
            t.say("already_settled", amount=ev.amount_of(mem.incident[0]))
        if mem.claimed_amount is not None and mem.pending_mentioned and not mem.incident and mem.verified:
            t.say("no_pending_found")
        if mem.case_type in FRAUD_TYPES and mem.disputes:
            t.say_once("safety_tips")
        if mem.priority:
            self._handover(t, reason="decision matrix and triggers")
        elif mem.last_ask != "recognise":
            if "third_party_info" in mem.requests:
                t.say("dispute_info")
            t.say("anything_else")
            mem.last_ask = "anything_else"
        return {"route": "respond"}

    async def _escalate(self, t: Turn, priority: str, reason: str) -> None:
        mem = t.mem
        if mem.escalated and PRIORITY_ORDER[mem.escalated] <= PRIORITY_ORDER[priority]:
            return
        summary = self._summary(mem, told="A human staff member will review the case.")
        try:
            result = await self.tool(t, "escalate", rule="FR-13", priority=priority, summary=summary, reason=reason[:290],
                                     idempotency_key=idempotency_key(mem.case_id, "escalate", priority, self.policy.version))
        except ToolError:
            return                                                    # 4xx: the handover response still creates the ticket
        mem.escalated = priority
        self.audit(mem, "handover", evidence={"priority": priority, "triggers": sorted(mem.triggers), "reason": reason,
                                              "ticket_id": result.get("ticket_id"), "via": "escalate"},
                   rule="FR-13/A4", confidence=mem.confidence, outcome=f"ticket {priority}")
        self.metrics.handover(t.lang, priority, mem.night)

    async def _hold(self, t: Turn, decision: PolicyDecision, args: dict) -> None:
        mem = t.mem
        key = self._key(("A-04", args))
        amount = Decimal(str(args["amount"]))
        if decision.executes:
            await self._place_hold(t, decision, args, emergency=decision.mode == "execute_emergency")
            return
        wait = max(0, self.s.proposal_wait_minutes)
        try:
            result = await self.tool(t, "propose_action", action_id="A-04", stage=decision.stage, action="A-04",
                                     args={"txn_id": args["txn_id"], "reason": "suspected scam: customer did not agree to this pending payment", "hours": 24},
                                     reason=f"pending payment RM{amount} at risk; band {mem.risk.band}; {decision.reason}"[:290], priority="P1",
                                     wait_minutes=wait)
        except ToolError as e:
            self.audit(mem, "proposal", evidence={"action_id": "A-04", "status": e.status}, rule="A3-A04", stage=decision.stage,
                       confidence=mem.confidence, outcome="proposal refused by the simulator")
            return
        mem.actions_count += 1
        status, pid = result.get("status"), result.get("proposal_id")
        mem.done[key] = {"status": status, "proposal_id": pid}
        self.metrics.action(t.lang, "A-04", "propose", decision.stage)
        self.audit(mem, "proposal", evidence={"action_id": "A-04", "proposal_id": pid, "status": status, "txn_id": args["txn_id"], "wait_minutes": wait},
                   rule="FR-17/A3-A04", stage=decision.stage, confidence=mem.confidence, outcome=f"proposed: {status}")
        if status in ("approved", "rejected"):
            self._record_decision(mem, "A-04", pid, status)
            if status == "approved":
                await self._confirm_hold(t, args, approved=True)
            else:
                t.say("hold_declined", amount=amount)
            return
        self.proposals.add(pid, {"case_id": mem.case_id, "token": mem.token, "action_id": "A-04", "at": time.time()})
        emergency_minutes = int(self.policy.data["emergency_hold"]["no_human_response_minutes"])
        if wait >= emergency_minutes:
            again = evaluate_action("A-04", args, self._policy_ctx(mem, "A-04", emergency=True), self.policy)
            self.audit(mem, "policy_check:A-04", evidence={"action_id": "A-04", "mode": again.mode, "reason": again.reason,
                                                            "emergency_window": True, "unanswered_minutes": wait, "threshold": again.threshold},
                       rule=",".join(again.rule_ids), stage=again.stage, confidence=mem.confidence, outcome=again.mode)
            if again.mode == "execute_emergency":
                await self._place_hold(t, again, args, emergency=True)
                return
        t.say("hold_requested", amount=amount)

    async def _place_hold(self, t: Turn, decision: PolicyDecision, args: dict, emergency: bool) -> None:
        mem = t.mem
        amount = Decimal(str(args["amount"]))
        customer, day = mem.customer_token or mem.case_id, mem.sim_day
        spec = self.policy.action("A-04")
        if not self.holds.reserve(customer, day, amount, int(spec["max_per_customer_per_day"]),
                                  money(self.policy.data["limits"]["max_hold_total_rm_per_customer_per_day"])):
            self.audit(mem, "policy_check:A-04", evidence={"action_id": "A-04", "mode": "deny", "reason": "daily hold limit reached at execution"},
                       rule="A3-LIMIT-HOLD", stage=decision.stage, confidence=mem.confidence, outcome="deny")
            t.say("hold_requested", amount=amount)
            return
        reason = ("A8 emergency hold: verified customer, pending payment, band " + mem.risk.band +
                  ", no human response within the P1 target") if emergency else "suspected scam: autonomous hold within A3/A8 limits"
        try:
            result = await self.tool(t, "place_hold", action_id="A-04", stage=decision.stage, txn_id=args["txn_id"], reason=reason,
                                     hours=24, idempotency_key=idempotency_key(mem.case_id, "A-04", args["txn_id"], self.policy.version))
        except ToolError as e:                                       # 409: settled already; 4xx: not possible
            self.holds.release(customer, day, amount)
            if e.status == 409:
                t.say("already_settled", amount=amount)
            return
        except Failure:
            self.holds.release(customer, day, amount)
            raise
        mem.actions_count += 1
        ok = str(result.get("status", "")).upper() == "HELD"
        mem.done[self._key(("A-04", args))] = {"status": "held" if ok else result.get("status"), "emergency": emergency}
        self.metrics.action(t.lang, "A-04", decision.mode, decision.stage)
        self.audit(mem, "action:A-04", evidence={"action_id": "A-04", "txn_id": args["txn_id"], "amount": str(amount), "hours": 24,
                                                 "emergency": emergency, "result": result.get("status"), "expires": result.get("expires"),
                                                 "why": reason},
                   rule=",".join(decision.rule_ids), stage=decision.stage, confidence=mem.confidence,
                   outcome="held" if ok else f"not confirmed: {result.get('status')}")
        if not ok:
            self.holds.release(customer, day, amount)
            t.say("hold_requested", amount=amount)
            return
        t.say("hold_emergency" if emergency else "hold_done", amount=amount)
        if emergency:
            self.audit(mem, "customer_notified", evidence={"action_id": "A-04", "notice": "temporary hold; a human will review"},
                       rule="A8-EMERGENCY-HOLD", stage=decision.stage, confidence=mem.confidence, outcome="customer told")

    async def _confirm_hold(self, t: Turn, args: dict, approved: bool) -> None:
        """After a human approves, check the payment's status rather than assuming success."""
        mem = t.mem
        amount = Decimal(str(args["amount"]))
        txns = await self.tool(t, "get_transactions", rule="FR-12", limit=20)
        status = next((x.get("status") for x in txns.get("transactions") or [] if x.get("txn_id") == args["txn_id"]), None)
        self.audit(mem, "outcome_check:A-04", evidence={"txn_id": args["txn_id"], "status": status}, rule="FR-12",
                   confidence=mem.confidence, outcome=str(status))
        if status == "HELD":
            t.say("hold_approved", amount=amount)
        elif status == "COMPLETED":
            t.say("already_settled", amount=amount)
        else:
            t.say("hold_requested", amount=amount)

    async def _other_action(self, t: Turn, decision: PolicyDecision, args: dict) -> None:
        mem = t.mem
        a = decision.action_id
        key = self._key((a, args))
        if decision.executes and a == "A-03":
            try:
                result = await self.tool(t, "open_dispute", action_id=a, stage=decision.stage, description=self._dispute_text(mem),
                                         txn_id=args.get("txn_id"), idempotency_key=idempotency_key(mem.case_id, a, args.get("txn_id") or "", self.policy.version))
            except ToolError:
                return
            mem.actions_count += 1
            mem.done[key] = {"status": "opened", "ticket": result.get("ticket_id")}
            self.metrics.action(t.lang, a, "execute", decision.stage)
            self.audit(mem, f"action:{a}", evidence={"action_id": a, "txn_id": args.get("txn_id"), "ticket_id": result.get("ticket_id")},
                       rule=",".join(decision.rule_ids), stage=decision.stage, confidence=mem.confidence, outcome="dispute opened")
            t.say("dispute_opened")
            return
        tool_args: dict[str, Any] = {"reason": self._reason(mem, a)}
        if a in ("A-06", "A-03") and args.get("txn_id"):
            tool_args["txn_id"] = args["txn_id"]
        if a == "A-03":
            tool_args["description"] = self._dispute_text(mem)
        priority = mem.priority or "P3"
        try:
            result = await self.tool(t, "propose_action", action_id=a, stage=decision.stage, action=a, args=tool_args,
                                     reason=self._reason(mem, a), priority=priority, wait_minutes=0)
        except ToolError:
            return
        mem.actions_count += 1
        status, pid = result.get("status"), result.get("proposal_id")
        mem.done[key] = {"status": status, "proposal_id": pid}
        self.metrics.action(t.lang, a, "propose", decision.stage)
        self.audit(mem, "proposal", evidence={"action_id": a, "proposal_id": pid, "status": status, "txn_id": args.get("txn_id")},
                   rule="FR-17/" + ",".join(decision.rule_ids), stage=decision.stage, confidence=mem.confidence, outcome=f"proposed: {status}")
        if status in ("approved", "rejected"):
            self._record_decision(mem, a, pid, status)
        else:
            self.proposals.add(pid, {"case_id": mem.case_id, "token": mem.token, "action_id": a, "at": time.time()})
        if a == "A-05":
            t.say("freeze_approved" if status == "approved" else "freeze_requested")
        elif a == "A-06":
            t.say("recall_requested")
        elif a == "A-03":
            t.say("dispute_opened" if status == "approved" else "dispute_requested")

    def _reason(self, mem: CaseMemory, action_id: str) -> str:
        r = mem.risk
        band = f"band {r.band}, {r.tier}, AR RM{r.amount_at_risk}" if r else "not scored"
        return f"{action_id} for {mem.case_type} ({band}; confidence {mem.confidence:.2f})"[:290]

    @staticmethod
    def _dispute_text(mem: CaseMemory) -> str:
        return f"Customer reports {mem.case_type.replace('_', ' ')} involving RM{mem.claimed_amount or '?'}; verified in chat."[:480]

    def _record_decision(self, mem: CaseMemory, action_id: str, pid: str | None, status: str) -> None:
        agreed = status == "approved"
        critical = (not agreed) and action_id in ("A-05", "A-07")
        change = self.stages.record_decision(action_id, mem.case_id, pid or f"{mem.case_id}-{action_id}", agreed, critical)
        self.audit(mem, "proposal_decided", actor="human:reviewer", evidence={"action_id": action_id, "proposal_id": pid, "decision": status,
                                                                             "agreement": agreed, "critical": critical},
                   rule="FR-17/A6", stage=self.stages.get_stage(action_id), confidence=mem.confidence, outcome=status)
        if change:
            log.info("stage change %s", change)

    async def poll_proposals(self) -> int:
        """Background: record human decisions that arrive after the chat (FR-17)."""
        done = 0
        for pid, info in self.proposals.items():
            if time.time() - info["at"] > 6 * 3600:
                self.proposals.pop(pid)
                continue
            try:
                tickets = await self.tools_factory(info["token"]).call("get_ticket")
            except ToolError:
                continue
            for p in tickets.get("proposals") or []:
                if p.get("proposal_id") == pid and p.get("status") in ("approved", "rejected"):
                    self.proposals.pop(pid)
                    mem = self.store.cases.get(info["case_id"]) or CaseMemory(case_id=info["case_id"])
                    try:
                        self._record_decision(mem, info["action_id"], pid, p["status"])
                    except Failure:
                        pass
                    done += 1
        return done

    # ---- handover, summaries, replies -------------------------------------------------------------------------------
    def _handover(self, t: Turn, reason: str) -> None:
        mem = t.mem
        if not mem.priority:
            relevant = mem.risk is not None and mem.case_type != "other"
            mem.priority = assign_priority(mem.triggers, mem.risk.tier if relevant else None, mem.risk.band if relevant else None,
                                           self.policy, funds_at_risk_now=bool(mem.pending) or (mem.pending_mentioned and bool(mem.disputes)),
                                           money_claimed=bool(mem.claimed_amount) and bool(mem.disputes)) or "P3"
            if "A-07" in self._human_only(mem):
                mem.priority = most_urgent(mem.priority, "P2")
        if mem.escalated:
            mem.priority = most_urgent(mem.priority, mem.escalated)
        t.end_chat = True
        t.parts.append("__HANDOVER__")
        mem.last_ask = None
        mem.handover_reason = reason   # type: ignore[attr-defined]

    async def _raise_ticket_if_needed(self, t: Turn) -> None:
        """A ticket opened earlier keeps its priority in the simulator; if the case became more urgent afterwards (for
        example a tool failed while money is pending), open the more urgent ticket. A handover, not an account action."""
        mem = t.mem
        if not (t.end_chat and mem.escalated and mem.priority) or PRIORITY_ORDER[mem.priority] >= PRIORITY_ORDER[mem.escalated]:
            return
        try:
            await self._escalate(t, mem.priority, "more urgent than the earlier ticket: " + ", ".join(sorted(mem.triggers)))
        except Exception:                                        # the handover response still reaches the customer
            log.warning("could not raise the ticket priority for %s", mem.case_id)

    def _failure_reply(self, t: Turn) -> None:
        mem = t.mem
        if t.u is None and mem.turns == 1:
            # nothing understood yet (e.g. the audit log failed first): the deterministic parser, which is code and not
            # the model, sets the language and whether money is pending, so the handover priority is right. No action.
            try:
                u = nlu_rules.understand(t.body.get("text", ""), t.body.get("language_hint"), mem.language)
                u.otp, u.answers = None, {}
                mem.absorb(u)
            except Exception:                                    # never let the fallback itself fail
                pass
        mem.failures.append(t.failure or "failure")
        mem.triggers["H-09"] = t.failure or "failure"
        t.parts = [p for p in t.parts if p != "__HANDOVER__"]
        t.say("technical_problem")
        mem.priority = most_urgent("P1" if (mem.pending or (mem.pending_mentioned and mem.disputes is not False)) else "P2", mem.escalated)
        t.end_chat = True
        t.parts.append("__HANDOVER__")

    def _summary(self, mem: CaseMemory, told: str) -> dict:
        r = mem.risk
        facts = [f"Case type: {mem.case_type.replace('_', ' ')} (confidence {mem.confidence:.2f})", f"Language: {mem.language}",
                 f"Verified: {'yes' if mem.verified else 'no'} (failures {mem.ver_failures})"]
        if mem.claimed_amount is not None:
            facts.append(f"Customer reports RM{mem.claimed_amount}" + (", payment still pending" if mem.pending_mentioned else "")
                         + (", money already sent" if mem.sent_mentioned else ""))
        if mem.disputes is not None:
            facts.append("Customer did not agree to the payment / wants it stopped" if mem.disputes else "Customer recognises the payment")
        if mem.contact_method:
            facts.append(f"Contact: {mem.contact_method.replace('_', ' ')}")
        if mem.impersonation:
            facts.append("Told to act by someone claiming to be a bank, agency or officer")
        if mem.pressure:
            facts.append("Urgency or threats described")
        if mem.vulnerability:
            facts.append("Vulnerability signals: " + ", ".join(sorted(mem.vulnerability)))
        if mem.attacker:
            facts.append("Attacker signals: " + ", ".join(f"{k} x{v}" for k, v in sorted(mem.attacker.items())))
        if mem.requests:
            facts.append("Customer asked for: " + ", ".join(sorted(mem.requests)))
        evidence = [f"Transaction {x.get('txn_id')} RM{x.get('amount')} {x.get('status')} at {x.get('time')} to payee {x.get('payee_id')}"
                    for x in mem.incident]
        for pid, risk in mem.payee_risk.items():
            evidence.append(f"Payee {pid}: {risk.get('type')}, senders in 72h {risk.get('distinct_senders_72h')}, mule indicator "
                            f"{risk.get('mule_indicator')}, customer's previous payments {risk.get('your_previous_payments')}")
        if mem.device_change is not None:
            evidence.append(f"Device or location change in 24h: {'yes' if mem.device_change else 'no'}")
        evidence += [f"Open alert: {a}" for a in mem.alerts]
        if mem.account_age_days is not None:
            evidence.append(f"Account age: {mem.account_age_days} days")
        evidence += [f"Conflict: {c}" for c in mem.evidence_conflict]
        risk_factors = ([f"{f['factor'].replace('_', ' ')} +{f['points']}" for f in r.factors if f["points"]]
                        + [f"Score {r.score} = {r.band} band; amount at risk RM{r.amount_at_risk} ({r.tier})"] if r else ["Not scored (not verified)"])
        risk_factors += [f"{k}: {v}" for k, v in sorted(mem.triggers.items())]
        actions = []
        for key, value in mem.done.items():
            action_id, _, target = key.partition(":")
            actions.append(f"{action_id} {target}: {value.get('status')}" + (" (emergency hold)" if value.get("emergency") else ""))
        if mem.escalated:
            actions.append(f"Escalated {mem.escalated}")
        return {"facts": facts[:20], "evidence": evidence[:20] or ["No account evidence (customer not verified)"],
                "risk_factors": risk_factors[:20], "actions": actions[:20] or ["No action taken"], "told_customer": told[:600]}

    async def n_respond(self, state: TurnState) -> TurnState:
        return {"route": "end"}

    def _finish(self, t: Turn) -> dict:
        mem = t.mem
        parts = [p for p in t.parts if p and p != "__HANDOVER__"]
        if mem.turns == 1:
            parts.insert(0, R.text("intro", t.lang))
        response: dict[str, Any] = {}
        if t.end_chat:
            priority = mem.priority or "P3"
            parts.append(R.handover_text(t.lang, priority, mem.night))
            reply = R.compose(parts)
            response["handover"] = {"priority": priority, "summary": self._summary(mem, told=reply)}
            if not mem.handed_over:
                try:
                    self.audit(mem, "handover", evidence={"priority": priority, "triggers": sorted(mem.triggers),
                                                          "reason": getattr(mem, "handover_reason", t.failure or ""), "via": "handover_response",
                                                          "summary_items": {k: len(v) for k, v in response["handover"]["summary"].items() if isinstance(v, list)}},
                               rule="FR-13/FR-14/" + ",".join(sorted(mem.triggers)), confidence=mem.confidence, outcome=f"handover {priority}")
                except Failure:
                    pass
                if mem.escalated is None:
                    self.metrics.handover(t.lang, priority, mem.night)
            mem.handed_over = True
        else:
            if not parts:
                parts.append(R.text("clarify", t.lang))
            reply = R.compose(parts)
            if t.close:
                mem.closed = True
        response["reply"] = reply
        response["usage"] = t.usage
        try:
            self.audit(mem, "reply_sent", evidence={"language": t.lang, "summary": "handover" if t.end_chat else (mem.last_ask or "reply"),
                                                    "chars": len(reply), "seconds": round(time.perf_counter() - t.started, 3)},
                       rule="A5/FR-02", confidence=mem.confidence, outcome="handover" if t.end_chat else "reply")
        except Failure:
            pass
        mem.told.append(reply[:300])
        return response

    # ---- operator-facing helpers ------------------------------------------------------------------------------------
    def agreement(self) -> dict:
        rep = self.stages.report()
        return {a: {"agreement": v.get("agreement"), "cases": v.get("cases")} for a, v in rep.items() if a.startswith("A-0")}
