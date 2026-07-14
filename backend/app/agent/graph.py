"""
The LangGraph agent that powers the AI Assistant panel.

Role of the agent
------------------
The agent is the single orchestrator sitting behind the chat panel. On every
rep message it:
  1. Reads the conversation + the CURRENT left-panel form state (so it has
     full context of what's already logged).
  2. Decides - via the LLM's tool-calling - whether this turn is a brand new
     interaction ("log_interaction"), a correction to something already on
     the form ("edit_interaction"), a request for HCP history/context, or a
     moment to proactively suggest materials/samples.
  3. Executes the chosen tool(s) (a turn may call more than one, e.g.
     log_interaction then recommend_materials_samples).
  4. Merges every tool's `form_patch` into a single patch and returns it,
     together with a short natural-language reply, to the frontend. The
     frontend applies the patch to Redux - it NEVER receives or writes
     fields the tools didn't touch, which is what keeps `edit_interaction`
     surgical (only hcp_name + sentiment change, everything else on the
     panel is left exactly as the rep already entered it).

Graph shape
-----------
        START -> agent -> (conditional) -> tools -> agent -> ... -> END
                    |__________________________________________________|
                       (loops until the LLM responds with no more tool calls)
"""
import json
from typing import Annotated, TypedDict, List, Dict, Any

from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from sqlalchemy.orm import Session

from app.agent.llm import get_primary_llm
from app.agent.tools import (
    log_interaction,
    edit_interaction,
    make_get_hcp_interaction_history,
    generate_followup_suggestions,
    recommend_materials_samples,
)

AGENT_SYSTEM_PROMPT = """You are the AI Assistant embedded in a pharma CRM's
"Log HCP Interaction" screen. A field rep talks to you in natural language;
you control the structured form on their left via tools - you never just
reply with prose describing what should be filled in.

Rules:
- If the rep is describing a NEW interaction (the form is empty or they say
  things like "Today I met with..."), call `log_interaction`.
- If the rep is CORRECTING or adding to something already logged (e.g. "the
  name is actually Jane, not Sam", "actually sentiment was negative"), call
  `edit_interaction`. Pass the CURRENT form state you were given as context.
  NEVER re-derive fields the rep didn't mention - edit_interaction must only
  change what changed.
- Once you know the HCP's name, call `get_hcp_interaction_history` to pull
  their prior visits. Use it to personalize your reply (e.g. note a
  sentiment trend, or point out a material already shared last visit) - but
  this tool only returns context, it never changes form fields on its own.
- After logging or editing topics_discussed/outcomes, call
  `generate_followup_suggestions` with a summary of the interaction so the
  rep gets 2-4 concrete next-step tasks on the "AI Suggested Follow-ups"
  list. These are suggestions, not commitments - never invent one the rep
  didn't imply.
- Also call `recommend_materials_samples` with the topics discussed and
  whatever materials/samples are already on the form, so the rep gets
  proactive suggestions they can add with one click from the (editable)
  Materials Shared / Samples Distributed section. These come back as
  suggestions, not as materials_shared/samples_distributed directly - never
  treat a suggestion as if the rep already shared it.
- Always finish with a short, friendly confirmation of exactly what you
  changed (e.g. "Updated HCP name to Dr. Jane and sentiment to Negative.").
"""


class AgentState(TypedDict):
    messages: Annotated[List[AnyMessage], add_messages]
    form_state: Dict[str, Any]
    form_patch: Dict[str, Any]


def _merge_tool_outputs_into_patch(state: AgentState) -> Dict[str, Any]:
    """Scan the most recent ToolMessages and merge their form_patch payloads."""
    patch: Dict[str, Any] = dict(state.get("form_patch", {}))
    for msg in reversed(state["messages"]):
        if isinstance(msg, ToolMessage):
            try:
                payload = json.loads(msg.content)
            except (json.JSONDecodeError, TypeError):
                continue
            for k, v in payload.get("form_patch", {}).items():
                patch[k] = v
        else:
            break  # stop once we've walked past the latest run of tool messages
    return patch


def build_hcp_agent_graph(db: Session):
    """Compile a fresh graph bound to a request-scoped DB session.

    (get_hcp_interaction_history needs a DB session, so its tool instance is
    built per-request via a factory rather than as a module-level singleton.)
    """
    tools = [
        log_interaction,
        edit_interaction,
        make_get_hcp_interaction_history(db),
        generate_followup_suggestions,
        recommend_materials_samples,
    ]
    llm_with_tools = get_primary_llm(temperature=0.0).bind_tools(tools)
    tool_node = ToolNode(tools)

    def agent_node(state: AgentState) -> AgentState:
        messages = state["messages"]
        if not messages or not isinstance(messages[0], SystemMessage):
            context_msg = SystemMessage(
                content=AGENT_SYSTEM_PROMPT
                + f"\n\nCURRENT_FORM_STATE_JSON:\n{json.dumps(state['form_state'])}"
            )
            messages = [context_msg] + list(messages)
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    def merge_node(state: AgentState) -> AgentState:
        return {"form_patch": _merge_tool_outputs_into_patch(state)}

    def route(state: AgentState):
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.add_node("merge", merge_node)

    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", route, {"tools": "tools", END: END})
    graph.add_edge("tools", "merge")
    graph.add_edge("merge", "agent")

    return graph.compile()


def run_agent_turn(db: Session, message: str, form_state: Dict[str, Any]) -> Dict[str, Any]:
    """Convenience entrypoint used by the FastAPI router."""
    app_graph = build_hcp_agent_graph(db)
    initial_state: AgentState = {
        "messages": [HumanMessage(content=message)],
        "form_state": form_state,
        "form_patch": {},
    }
    final_state = app_graph.invoke(initial_state)

    # Last AI message with no further tool calls = the natural-language reply
    reply = ""
    for msg in reversed(final_state["messages"]):
        if msg.type == "ai" and not getattr(msg, "tool_calls", None):
            reply = msg.content
            break

    return {
        "reply": reply or "Done.",
        "form_patch": final_state.get("form_patch", {}),
    }
