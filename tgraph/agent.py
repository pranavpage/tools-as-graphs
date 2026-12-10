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
    UserMessage,
    MultiToolMessage,
    ToolCall,
    ToolMessage,
)
from tau2.data_model.tasks import Task
from tau2.domains.airline.environment import get_environment as airline_env
from tau2.domains.retail.environment import get_environment as retail_env
from tau2.domains.telecom.environment import get_environment as telecom_env
from tau2.environment.tool import BaseTool
from tau2.registry import registry
from tau2.utils.llm_utils import generate

DOMAIN_ENVS = {"airline": airline_env, "retail": retail_env, "telecom": telecom_env}
MERGED_DOMAINS = ["airline", "retail", "telecom"]
END_TOOLS = {"transfer_to_human_agents"}
MAX_HIDDEN_ROUNDS = 8  # cap on consecutive foreign-only tool rounds per turn

CONDITIONS = {"A": "own", "B": "merged", "C": "right", "D": "trace_oracle",
              "T": "text_shortlist", "G": "graph_shortlist", "GF": "graph_shortlist+find_tools",
              "GFn": "graph_shortlist+find_tools+nudge"}
ROUTED = ("T", "G", "GF", "GFn")
FIND = ("GF", "GFn")
FIND_NUDGE = (
    "Your tool list is a shortlist picked for this conversation, not the full catalog. "
    "If you need a capability that none of your listed tools provides, call find_tools "
    "to get it before telling the user you cannot help or transferring them.")
# v0.3: extra synthetic tools (aliases, decoys, unrelated systems) added to the
# merged pool; see tgraph/toolbox.py. Set by the runner via set_toolbox().
TOOLBOX: list[dict] = []


def set_toolbox(tools: list[dict]) -> None:
    global TOOLBOX
    TOOLBOX = [t for t in tools if t["kind"] != "real"]
# T/G/GF pick a fixed shortlist from the merged 43-tool pool on the user's first
# message, using a tgraph.graph.Router set by the runner (set_router).
ROUTER = None


def set_router(router) -> None:
    global ROUTER
    ROUTER = router


def find_tools(need: str) -> str:
    """Search the full tool catalog for tools you do not currently have.

    Use this when none of your current tools can do what you need. The tools it
    returns are added to your toolset for the rest of the conversation.

    Args:
        need: A short description of what you need to do, for example "look up the status of a flight".

    Returns:
        The names and descriptions of the tools that were added.
    """
    raise RuntimeError("find_tools is handled inside ShortlistAgent")
# D: right tools + every own-domain tool used by a successful A/B run of the same
# task (written by tgraph.extract to runs/v0.1/oracle_tools.json).
ORACLE_PATH = Path(__file__).resolve().parent.parent / "runs" / "v0.1" / "oracle_tools.json"


def right_tool_names(task: Task) -> set[str]:
    actions = (task.evaluation_criteria.actions or []) if task.evaluation_criteria else []
    return {a.name for a in actions if a.requestor == "assistant"} | END_TOOLS


def _renamed(tool, name: str):
    return tool.model_copy(update={"name": name})


class SynthTool(BaseTool):
    """A tool that only exists as a schema; calls are resolved inside the agent."""

    schema: dict

    @property
    def openai_schema(self) -> dict:
        return self.schema

    def _call(self, *args, **kwargs):
        raise RuntimeError("SynthTool calls are resolved by ShortlistAgent")


def _synth(name: str, description: str, parameters: dict) -> SynthTool:
    return SynthTool(name=name, schema={"type": "function", "function": {
        "name": name, "description": description, "parameters": parameters}})


def _with_cache_usage(msg: AssistantMessage) -> AssistantMessage:
    """tau keeps only prompt/completion tokens; copy Anthropic cache counts from raw."""
    u = ((msg.raw_data or {}).get("usage") or {})
    if msg.usage is not None:
        msg.usage = {**msg.usage,
                     "cache_creation_input_tokens": u.get("cache_creation_input_tokens") or 0,
                     "cache_read_input_tokens": u.get("cache_read_input_tokens") or 0}
    return msg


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
        else:  # B, T, G, GF: merged prefixed pool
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
            real_params = {t.name: t.openai_schema["function"]["parameters"] for t in exposed}
            self.synth_errors: dict[str, str] = {}
            for x in TOOLBOX:
                if x["kind"] == "alias":  # another name for a real tool: route to it
                    exposed.append(_synth(x["name"], x["description"], real_params[x["alias_of"]]))
                    self.name_map[x["name"]] = (x["domain"], x["real_name"])
                else:  # decoy / unrelated system: fixed backend error
                    exposed.append(_synth(x["name"], x["description"], x["parameters"]))
                    self.name_map[x["name"]] = ("synthetic", x["name"])
                    self.synth_errors[x["name"]] = x.get("error_message") or "No matching record found."
        self.pool = list(exposed)
        self.shortlist: Optional[list[str]] = None
        self._shortlist_info: Optional[dict] = None
        self._last_tool: Optional[str] = None
        super().__init__(tools=exposed, domain_policy=domain_policy, llm=llm,
                         llm_args=llm_args)
        self._pending_foreign: dict[str, ToolMessage] = {}
        self._pending_order: list[str] = []

    # ---------------------------------------------------------------- routing
    def _route(self, text: str) -> None:
        assert ROUTER is not None, "set_router() before running T/G/GF"
        if self.condition == "T":
            names = ROUTER.shortlist_text(text)
        else:
            names = ROUTER.shortlist_graph(text)
        self.shortlist = names
        by_name = {t.name: t for t in self.pool}
        self.tools = [by_name[n] for n in names if n in by_name]
        if self.condition in FIND:
            from tau2.environment.tool import as_tool
            self.tools.append(as_tool(find_tools))
        own = [n for n in names if self.name_map.get(n, (None,))[0] == self.domain]
        self._shortlist_info = {"router_text": text[:500], "shortlist": names,
                                "n_own_domain": len(own)}

    def _find_tools(self, call: ToolCall) -> ToolMessage:
        need = str(call.arguments.get("need", ""))
        visible = {t.name for t in self.tools}
        found = ROUTER.find_tools(need, self._last_tool, exclude=visible)
        by_name = {t.name: t for t in self.pool}
        added = [by_name[n] for n in found if n in by_name]
        self.tools = self.tools[:-1] + added + self.tools[-1:]  # keep find_tools last
        desc = {d["name"]: d["description"] for d in ROUTER.describe([t.name for t in added])}
        content = json.dumps([{"name": t.name, "description": desc.get(t.name, "")} for t in added])
        return ToolMessage(id=call.id, role="tool", requestor="assistant", content=content)

    def _resolve_private(self, c: ToolCall, kind: str, d, real) -> ToolMessage:
        if kind == "foreign":
            return self._run_foreign(c, d, real)
        if kind == "meta":
            return self._find_tools(c)
        if kind == "synthetic":
            msg = self.synth_errors[c.name]
            return ToolMessage(id=c.id, role="tool", requestor="assistant", error=True,
                               content=msg if msg.lower().startswith("error") else f"Error: {msg}")
        return ToolMessage(id=c.id, role="tool", requestor="assistant", error=True,
                           content=f"Error: Tool '{c.name}' not found.")

    # ------------------------------------------------------------------ helpers
    def _classify(self, call: ToolCall) -> tuple[str, Optional[str], Optional[str]]:
        """-> (kind, domain, real_name); kind in own|foreign|meta|unknown."""
        if self.condition in FIND and call.name == "find_tools":
            return "meta", None, None
        if call.name not in self.name_map or call.name not in {t.name for t in self.tools}:
            return "unknown", None, None
        d, real = self.name_map[call.name]
        if d == "synthetic":
            return "synthetic", "synthetic", call.name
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
        if (self.condition in ROUTED and self.shortlist is None
                and isinstance(message, UserMessage)):
            self._route(message.content or "")
        hidden: list[dict] = []
        extra_cost, extra_usage = 0.0, None
        for _round in range(MAX_HIDDEN_ROUNDS + 1):
            llm_msg = _with_cache_usage(generate(
                model=self.llm, tools=self.tools,
                messages=state.system_messages + state.messages,
                call_name="agent_response", **self.llm_args))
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
                tm = self._resolve_private(c, kind, d, real)
                if kind != "unknown":
                    self._last_tool = c.name if kind != "meta" else self._last_tool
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
                    self._last_tool = c.name
                else:
                    tm = self._resolve_private(c, kind, d, real)
                    if kind == "foreign":
                        self._last_tool = c.name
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
            "call_names": {c.id: c.name for c in calls},
            "hidden_calls": hidden,
            "llm_calls": 1 + len({h["hidden_round"] for h in hidden
                                  if isinstance(h["hidden_round"], int)}),
        }
        if self._shortlist_info is not None:
            raw["shortlist"]["routing"] = self._shortlist_info
            self._shortlist_info = None
        if self.condition in ROUTED:
            raw["shortlist"]["visible_tools"] = [t.name for t in self.tools]
        out.raw_data = raw
        self._last_llm_msg = llm_msg
        return out

    @property
    def system_prompt(self) -> str:
        base = super().system_prompt
        if self.condition == "GFn":
            base = base.replace("</instructions>", FIND_NUDGE + "\n</instructions>", 1)
        return base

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
