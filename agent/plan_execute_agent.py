from langchain.agents import create_agent
from typing_extensions import TypedDict
from langgraph.graph import StateGraph
from agent.visualizer import visualize
from langgraph.graph import START, END
from typing import Annotated, Literal
import operator
import asyncio, sys
from datetime import date
from agent import common 
from pydantic import BaseModel, Field
from contextlib import AsyncExitStack
from langchain_mcp_adapters.tools import load_mcp_tools




# ---------------------------
# Define the graph
# ---------------------------


# State
class State(TypedDict):
    question: str
    plan: list[str]
    past_steps: Annotated[list[tuple[str, str]], operator.add]  # (step, result)
    response: str
    table_info: str  # describe_table output, fetched once before planning
    tools_info: str  # names, arguments and descriptions of the executor's tools


# ---------------------------
# Describe node
# ---------------------------
describe_tool = None   # set in main(), once the MCP sessions are open
executor_tools = []    # set in main(): the tools the executor can call


def describe_tools(tools) -> str:
    """One line per tool: name(args): description, with whitespace collapsed."""
    lines = []
    for t in tools:
        args = ", ".join(t.args)
        desc = " ".join(t.description.split())
        lines.append(f"- {t.name}({args}): {desc}")
    return "\n".join(lines)


async def describe_node(state: State):
    """Call describe_table once and list the tools, so every later node knows the schema, business rules and what it can do."""
    result = await describe_tool.ainvoke({})
    if not isinstance(result, str):  # MCP tools may return content blocks
        result = "\n".join(b.get("text", str(b)) if isinstance(b, dict) else str(b) for b in result)
    return {"table_info": result, "tools_info": describe_tools(executor_tools)}


# ---------------------------
# Planner node
# ---------------------------
class Plan(BaseModel):
    steps: list[str] = Field(description="Ordered steps to answer the question")


def planner_node(state: State):
    """Create a list of steps that needs to be done to answer the question."""
    messages = [
        {"role": "system", "content": "You are a diligent planner. Break the question into short, concrete steps that can each be done with the available tools. Plan only the steps needed to answer the question, at most 5. Don't add steps to investigate other factors unless asked."},
        {"role": "user", "content": f"Database description:\n{state['table_info']}\n\nAvailable tools:\n{state['tools_info']}\n\nCreate a step-by-step plan to answer: {state['question']}"},
    ]
    planner = common.llm.with_structured_output(Plan, method="function_calling")
    plan = planner.invoke(messages)
    return {"plan": plan.steps}


# ---------------------------
# Executor node
# ---------------------------
EXECUTOR_PROMPT = f"You are a helpful analyst of my EV charging data. Be concise and accurate. The database description is given in the task; use its column names. Aggregate in SQL. Amounts are in CZK. Today is {date.today():%A, %Y-%m-%d}. When a result is 0, surprising, or could be misread, explain it using the notes in the database description (e.g. home charging is solar and free). Mention energy in kWh alongside cost where useful. Every number in your answer must come from a tool result in this conversation. If you need a number you don't have, query it."

executor_agent = None  # built in main(), once the MCP sessions are open



async def executor_node(state: State):
    step = state["plan"][0]
    done = "\n".join(f"- {s}: {r}" for s, r in state.get("past_steps", [])) # step, result
    task = f"Database description:\n{state['table_info']}\n\nQuestion: {state['question']}\nAlready done:\n{done or '(nothing)'}\n\nDo only this step: {step}"
    verbose = "--info" in sys.argv
    last_msg = None

    async for chunk in executor_agent.astream(
        {"messages": [{"role": "user", "content": task}]},
        stream_mode="updates",
    ):
        for node, update in chunk.items():
            for msg in (update or {}).get("messages", []):
                last_msg = msg
                if verbose:
                    reasoning = msg.additional_kwargs.get("reasoning_content")
                    if reasoning:
                        print(f"\n--- reasoning ({node}) ---\n{reasoning}")
                    msg.pretty_print()  # AI text, tool calls, and tool results

    return {"past_steps": [(step, last_msg.content)]}

# ---------------------------
# Replanner node
# ---------------------------
class Replan(BaseModel):
    remaining_steps: list[str] = Field(description="Steps still to do; empty if the question can be answered now")
    response: str | None = Field(default=None, description="Final answer, only when no steps remain")

def replanner_node(state: State):
    done = "\n".join(f"- {s}: {r}" for s, r in state["past_steps"])
    messages = [
        {"role": "system", "content": "You review progress on a plan. If the results answer the question, write the final answer. Otherwise list the remaining steps, without the ones already done. If the results already answer the question, respond now. Write the final answer for the user: don't include step descriptions, step labels or the '- step:' prefix. Verify that every number in the step result comes from a tool output; if not, add a step to compute it."},
        {"role": "user", "content": f"Database description:\n{state['table_info']}\n\nAvailable tools:\n{state['tools_info']}\n\nQuestion: {state['question']}\nOriginal plan: {state['plan']}\nCompleted steps and results:\n{done}"},
    ]
    out = common.llm.with_structured_output(Replan, method="function_calling").invoke(messages)

    if out.response or not out.remaining_steps:
        # Fall back to the last step's result only, never the "- step: result" log
        return {"response": out.response or state["past_steps"][-1][1]}
    return {"plan": out.remaining_steps}

def answer_ready(state: State) -> Literal["Executor", "__end__"]:
    return "__end__" if state.get("response") else "Executor"
    
# Build the graph
builder = StateGraph(State)
builder.add_node("Describe", describe_node)
builder.add_node("Planner", planner_node)
builder.add_node("Executor", executor_node)
builder.add_node("Replanner", replanner_node)


# Add edges
builder.add_edge(START, "Describe")
builder.add_edge("Describe", "Planner")
builder.add_edge("Planner", "Executor")
builder.add_edge("Executor", "Replanner")
builder.add_conditional_edges("Replanner", answer_ready)

# or set entry and finish points
# builder.set_entry_point("a")
# builder.set_finish_point("a")

# Graph object
graph = builder.compile()

# Visualize the graph
visualize(graph, "graph.png")


# ---------------------------
# Run the graph
# ---------------------------
async def main():
    global executor_agent, describe_tool, executor_tools
    async with AsyncExitStack() as stack:
        tools = []
        for server in ("charging", "tavily"):
            session = await stack.enter_async_context(common.client.session(server))
            tools += await load_mcp_tools(session)
        tools = [t for t in tools if not t.name.startswith("tavily_") or t.name == "tavily_search"]

        # describe_table runs once in the Describe node; the executor gets its result instead
        describe_tool = next(t for t in tools if t.name == "describe_table")
        tools = [t for t in tools if t.name != "describe_table"]
        executor_tools = tools

        executor_agent = create_agent(model=common.llm, tools=tools, system_prompt=EXECUTOR_PROMPT, middleware=[common.tool_guard])

        question = await asyncio.to_thread(input, "User: ")
        result = await graph.ainvoke({"question": question}, {"recursion_limit": 20})
        print("Assistant:", result["response"])

if __name__ == "__main__":
    asyncio.run(main())
