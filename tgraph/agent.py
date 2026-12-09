"""Tool-shortlist agent for tau2/tau3-bench.

Wraps tau2's LLMAgent and only changes which tools the model sees:

  A  "own"     : the task's own domain tools, unprefixed (default tau3 setup).
  B  "merged"  : airline + retail + telecom agent tools, every name prefixed
                 with its domain (retail_get_user_details, ...). Own-domain
                 policy only.
  C  "right"   : only the tools named in the task's expected assistant actions,
                 plus transfer_to_human_agents (the agent's only way to end a
                 conversation itself).

tau's orchestrator and evaluator are untouched. The model's prefixed calls to
its own domain are renamed back to the real tool before they leave the agent,
so tau records, executes and scores real tool names. Calls to another domain's
tools (only possible in B) never reach tau: the agent runs them against a
private, freshly loaded copy of that domain's environment, feeds the result
back to the model and keeps generating. They are recorded in the returned
message's raw_data["shortlist"] so they end up in tau's results.json, and their
token usage and cost are added to that message so tau's totals stay correct.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from loguru import logger

from tau2.agent.llm_agent import LLMAgent, LLMAgentState
from tau2.data_model.message import (
    AssistantMessage,
    MultiToolMessage,
    ToolCall,
    ToolMessage,
)
from tau2.data_model.tasks import Task
from tau2.domains.airline.environment import get_environment as airline_env
from tau2.domains.retail.environment import get_environment as retail_env
from tau2.domains.telecom.environment import get_environment as telecom_env
from tau2.registry import registry
from tau2.utils.llm_utils import generate

DOMAIN_ENVS = {"airline": airline_env, "retail": retail_env, "telecom": telecom_env}
MERGED_DOMAINS = ["airline", "retail", "telecom"]
END_TOOLS = {"transfer_to_human_agents"}
MAX_HIDDEN_ROUNDS = 8  # cap on consecutive foreign-only tool rounds per turn

CONDITIONS = {"A": "own", "B": "merged", "C": "right", "D": "trace_oracle"}
# D: right tools + every own-domain tool used by a successful A/B run of the same
# task (written by tgraph.extract to runs/v0.1/oracle_tools.json).
ORACLE_PATH = Path(__file__).resolve().parent.parent / "runs" / "v0.1" / "oracle_tools.json"


def right_tool_names(task: Task) -> set[str]:
    actions = (task.evaluation_criteria.actions or []) if task.evaluation_criteria else []
    return {a.name for a in actions if a.requestor == "assistant"} | END_TOOLS


def _renamed(tool, name: str):
    return tool.model_copy(update={"name": name})


def _sum_usage(a: Optional[dict], b: Optional[dict]) -> Optional[dict]:
    if not a:
        return dict(b) if b else b
    if not b:
        return a
    out = dict(a)
    for k, v in b.items():
        if isinstance(v, (int, float)) and isinstance(out.get(k), (int, float)):
            out[k] = out[k] + v
        elif k not in out:
            out[k] = v
    return out


class ShortlistAgent(LLMAgent):
    def __init__(self, tools, domain_policy, *, condition: str, domain: str,
                 task: Task, llm: str, llm_args: Optional[dict] = None):
        assert condition in CONDITIONS, condition
        self.condition = condition
        self.domain = domain
        self.task = task
        # name shown to model -> (domain, real tool name)
        self.name_map: dict[str, tuple[str, str]] = {}
        exposed = []
        if condition == "A":
            for t in tools:
                exposed.append(t)
                self.name_map[t.name] = (domain, t.name)
        elif condition in ("C", "D"):
            keep = right_tool_names(task)
            if condition == "D":
                oracle = json.loads(ORACLE_PATH.read_text())
                keep |= set(oracle.get(f"{domain}/{task.id}", []))
            for t in tools:
                if t.name in keep:
                    exposed.append(t)
                    self.name_map[t.name] = (domain, t.name)
            missing = keep - {t.name for t in exposed}
            if missing:
                logger.warning(f"task {task.id}: right tools not in env: {missing}")
        else:  # B
            self.foreign_envs = {}
            for d in MERGED_DOMAINS:
                if d == domain:
                    dtools = tools
                else:
                    env = DOMAIN_ENVS[d]()
                    self.foreign_envs[d] = env
                    dtools = env.get_tools()
                for t in dtools:
                    pname = f"{d}_{t.name}"
                    exposed.append(_renamed(t, pname))
                    self.name_map[pname] = (d, t.name)
        super().__init__(tools=exposed, domain_policy=domain_policy, llm=llm,
                         llm_args=llm_args)
        self._pending_foreign: dict[str, ToolMessage] = {}
        self._pending_order: list[str] = []

    # ------------------------------------------------------------------ helpers
    def _classify(self, call: ToolCall) -> tuple[str, Optional[str], Optional[str]]:
        """-> (kind, domain, real_name); kind in own|foreign|unknown."""
        if call.name not in self.name_map:
            return "unknown", None, None
        d, real = self.name_map[call.name]
        return ("own" if d == self.domain else "foreign"), d, real

    def _run_foreign(self, call: ToolCall, d: str, real: str) -> ToolMessage:
        tm = self.foreign_envs[d].get_response(
            ToolCall(id=call.id, name=real, arguments=call.arguments,
                     requestor="assistant"))
        return tm

    def _absorb_incoming(self, message, state: LLMAgentState):
        """Append tool results / user message, merging any held foreign results."""
        incoming = (message.tool_messages if isinstance(message, MultiToolMessage)
                    else [message])
        if self._pending_order and all(isinstance(m, ToolMessage) for m in incoming):
            by_id = {m.id: m for m in incoming}
            by_id.update(self._pending_foreign)
            ordered = [by_id[i] for i in self._pending_order if i in by_id]
            ordered += [m for m in incoming if m.id not in self._pending_order]
            state.messages.extend(ordered)
        else:
            state.messages.extend(incoming)
        self._pending_foreign, self._pending_order = {}, []

    # --------------------------------------------------------------- main hook
    def _generate_next_message(self, message, state: LLMAgentState) -> AssistantMessage:
        self._absorb_incoming(message, state)
        hidden: list[dict] = []
        extra_cost, extra_usage = 0.0, None
        for _round in range(MAX_HIDDEN_ROUNDS + 1):
            llm_msg = generate(model=self.llm, tools=self.tools,
                               messages=state.system_messages + state.messages,
                               call_name="agent_response", **self.llm_args)
            calls = llm_msg.tool_calls or []
            kinds = [self._classify(c) for c in calls]
            own_calls = [c for c, k in zip(calls, kinds) if k[0] == "own"]
            if not calls or own_calls or _round == MAX_HIDDEN_ROUNDS:
                break
            # Only foreign/unknown calls: resolve privately and ask the model again.
            state.messages.append(llm_msg)
            extra_cost += llm_msg.cost or 0.0
            extra_usage = _sum_usage(extra_usage, llm_msg.usage)
            for c, (kind, d, real) in zip(calls, kinds):
                tm = (self._run_foreign(c, d, real) if kind == "foreign" else
                      ToolMessage(id=c.id, role="tool", requestor="assistant", error=True,
                                  content=f"Error: Tool '{c.name}' not found."))
                state.messages.append(tm)
                hidden.append({"name": c.name, "domain": d, "real_name": real,
                               "kind": kind, "arguments": c.arguments,
                               "error": tm.error, "result": (tm.content or "")[:500],
                               "hidden_round": _round})

        # llm_msg goes into the model-facing history as generated (prefixed names).
        # The copy returned to tau carries only own-domain calls, with real names.
        out = llm_msg.model_copy(deep=True)
        if calls:
            out_calls, self._pending_order = [], [c.id for c in calls]
            for c, (kind, d, real) in zip(calls, kinds):
                if kind == "own":
                    out_calls.append(ToolCall(id=c.id, name=real, arguments=c.arguments,
                                              requestor=c.requestor))
                else:
                    tm = (self._run_foreign(c, d, real) if kind == "foreign" else
                          ToolMessage(id=c.id, role="tool", requestor="assistant",
                                      error=True,
                                      content=f"Error: Tool '{c.name}' not found."))
                    self._pending_foreign[c.id] = tm
                    hidden.append({"name": c.name, "domain": d, "real_name": real,
                                   "kind": kind, "arguments": c.arguments,
                                   "error": tm.error, "result": (tm.content or "")[:500],
                                   "hidden_round": "mixed"})
            if out_calls:
                out.tool_calls = out_calls
            else:
                # Hit MAX_HIDDEN_ROUNDS with only foreign calls: hand back text.
                out.tool_calls = None
                out.content = out.content or "Sorry, could you repeat that?"
                self._pending_order, self._pending_foreign = [], {}
                llm_msg = out
        out.cost = (out.cost or 0.0) + extra_cost
        out.usage = _sum_usage(out.usage, extra_usage)
        raw = dict(out.raw_data or {})
        raw["shortlist"] = {
            "condition": self.condition,
            "visible_names": [c.name for c in calls],
            "hidden_calls": hidden,
            "llm_calls": 1 + len({h["hidden_round"] for h in hidden
                                  if isinstance(h["hidden_round"], int)}),
        }
        out.raw_data = raw
        self._last_llm_msg = llm_msg
        return out

    def generate_next_message(self, message, state):
        out = self._generate_next_message(message, state)
        state.messages.append(self._last_llm_msg)
        return out, state


def _factory(condition: str):
    def create(tools, domain_policy, **kwargs):
        task = kwargs["task"]
        domain = kwargs.get("domain") or _domain_of(tools)
        return ShortlistAgent(tools, domain_policy, condition=condition,
                              domain=domain, task=task, llm=kwargs.get("llm"),
                              llm_args=kwargs.get("llm_args"))
    return create


def _domain_of(tools) -> str:
    names = {t.name for t in tools}
    for d, f in DOMAIN_ENVS.items():
        if names == {t.name for t in _TOOLSETS[d]}:
            return d
    raise ValueError(f"cannot infer domain from tools {sorted(names)}")


_TOOLSETS = {d: f().get_tools() for d, f in DOMAIN_ENVS.items()}


def register():
    for cond in CONDITIONS:
        name = f"shortlist_{cond}"
        if registry.get_agent_factory(name) is None:
            registry.register_agent_factory(_factory(cond), name)
