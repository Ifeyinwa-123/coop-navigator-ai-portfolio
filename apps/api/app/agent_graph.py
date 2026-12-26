"""Request-local orchestration. No persistent store or model-directed tools."""
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent_types import Context, Interview, Plan, Result, Trace
from app.documents import Report
from app.rag_ai import invalid_output
from app.tracker import invalid_input


class State(TypedDict):
    context: Context
    career: Report | None
    interview: Interview | None
    application: Plan | None
    trace: list[Trace]


async def run_graph(
    context: Context,
    career: Callable[[Context], Awaitable[Report]],
    interview: Callable[[Context, Report | None], Awaitable[Interview]],
    application: Callable[[Context, Report | None, Interview | None], Awaitable[Plan]],
) -> Result:
    def node(name):
        async def execute(state: State):
            start = monotonic()
            if len(state["trace"]) >= 4:
                raise invalid_output()
            ctx = state["context"]
            updates = {}
            status = "ok"
            if name == "coordinator":
                if ctx.mode in ("career", "review") and not ctx.document:
                    raise invalid_input()
            elif name == "career":
                report = Report.model_validate(await career(ctx))
                if not report.recommendations or not (report.matches or report.unverified):
                    raise invalid_output()
                if not report.matches:
                    status = "insufficient_evidence"
                updates[name] = report
            elif name == "interview":
                updates[name] = Interview.model_validate(await interview(ctx, state["career"]))
            else:
                updates[name] = Plan.model_validate(await application(ctx, state["career"], state["interview"]))
            event = Trace(agent=name, status=status, duration_ms=int((monotonic()-start)*1000))
            return {**updates, "trace": [*state["trace"], event]}
        return execute

    def route(state: State):
        mode = state["context"].mode
        last = state["trace"][-1].agent
        if last == "coordinator":
            return "career" if mode == "review" else mode
        if mode == "review":
            return {"career": "interview", "interview": "application"}.get(last, END)
        return END

    graph = StateGraph(State)
    for name in ("coordinator", "career", "interview", "application"):
        graph.add_node(name + "_node", node(name))
    graph.add_edge(START, "coordinator_node")
    for name, targets in {
        "coordinator": ["career", "interview", "application"],
        "career": ["interview"], "interview": ["application"],
    }.items():
        graph.add_conditional_edges(name + "_node", route, {END: END, **{t: t+"_node" for t in targets}})
    graph.add_edge("application_node", END)
    result = await graph.compile().ainvoke(
        State(context=context, career=None, interview=None, application=None, trace=[]),
        # Allow the terminal superstep. The node guard still caps work at four.
        config={"recursion_limit": 5},
    )
    expected = (["coordinator", "career", "interview", "application"]
                if context.mode == "review" else ["coordinator", context.mode])
    if [entry.agent for entry in result["trace"]] != expected:
        raise invalid_output()
    for name in ("career", "interview", "application"):
        if (result.get(name) is not None) != (name in expected):
            raise invalid_output()
    return Result(**{k: result[k] for k in ("career", "interview", "application", "trace")})
