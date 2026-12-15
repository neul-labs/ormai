# LangGraph Integration

This guide covers integrating OrmAI with LangGraph to build stateful AI agents that can interact with databases through OrmAI tools.

## Overview

[LangGraph](https://langchain-ai.github.io/langgraph/) enables developers to build stateful, multi-step AI agents. OrmAI provides database tools that can be exposed to LangGraph through its LangChain integration.

The integration supports:

- Converting OrmAI tools into LangChain-compatible tools.
- Using OrmAI tools with LangGraph's `ToolNode`.
- Passing request-specific user and tenant context.
- Restricting which tools are available to individual agents.

## Installation

Install OrmAI with the LangGraph integration:

```bash
pip install "ormai[langgraph]" langgraph langchain-anthropic
```

## Basic Integration

### Setup

First, create an OrmAI toolset using one of the supported database integrations.

```python
from ormai.quickstart import mount_sqlalchemy
from ormai.integrations.langgraph import create_ormai_toolkit

# Create your OrmAI toolset
toolset = mount_sqlalchemy(
    engine=engine,
    base=Base,
    policy=policy,
)

# Convert OrmAI tools into LangChain-compatible tools
toolkit = create_ormai_toolkit(toolset)
tools = toolkit.get_tools()
```

### Create an Agent Graph

LangGraph's `ToolNode` executes the tools supplied to it. The following example creates a basic agent that can call OrmAI tools.

```python
import operator
from typing import Annotated, Sequence, TypedDict

from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import BaseMessage

from ormai.integrations.langgraph import create_ormai_toolkit

# Create LangChain-compatible tools
toolkit = create_ormai_toolkit(toolset)
tools = toolkit.get_tools()

# Bind tools to your language model
llm = ChatAnthropic(
    model="claude-sonnet-4-20250514"
).bind_tools(tools)


class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], operator.add]


def should_continue(state: AgentState) -> str:
    last_message = state["messages"][-1]

    if last_message.tool_calls:
        return "tools"

    return END


async def call_model(state: AgentState):
    response = await llm.ainvoke(state["messages"])
    return {"messages": [response]}


# Build the graph
workflow = StateGraph(AgentState)

workflow.add_node("agent", call_model)
workflow.add_node("tools", ToolNode(tools))

workflow.set_entry_point("agent")

workflow.add_conditional_edges(
    "agent",
    should_continue,
    {
        "tools": "tools",
        END: END,
    },
)

workflow.add_edge("tools", "agent")

agent = workflow.compile()
```

### Run the Agent

```python
from langchain_core.messages import HumanMessage


async def run_agent(query: str):
    result = await agent.ainvoke({
        "messages": [HumanMessage(content=query)],
    })

    return result["messages"][-1].content


response = await run_agent(
    "What are my pending orders and their total value?"
)

print(response)
```

The example above demonstrates the graph structure. For applications that enforce tenant-specific access or user permissions, pass the appropriate `RunContext` to the integration as described in the Context Management section.

## Tool Conversion

### Automatic Conversion

Use `create_ormai_toolkit()` to convert all registered OrmAI tools into LangChain-compatible tools.

```python
from ormai.integrations.langgraph import create_ormai_toolkit

toolkit = create_ormai_toolkit(toolset)
tools = toolkit.get_tools()
```

### Selecting Specific Tools

The toolkit converts the tools registered in a `ToolRegistry`. To expose only selected tools, create a separate registry containing the tools you want to make available.

```python
from ormai.tools.registry import ToolRegistry
from ormai.integrations.langgraph import create_ormai_toolkit

filtered_toolset = ToolRegistry()

for name in ["query", "get", "aggregate"]:
    tool = toolset.get(name)

    if tool:
        filtered_toolset.register(tool)

toolkit = create_ormai_toolkit(filtered_toolset)
tools = toolkit.get_tools()
```

This allows you to control which database operations are available to an agent.

### Manual Tool Definition

You can also define custom LangChain tools when you need functionality outside the registered OrmAI tools.

```python
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


class QueryInput(BaseModel):
    model: str = Field(
        description="The database model to query"
    )
    limit: int = Field(
        default=10,
        description="Maximum number of results",
    )


async def query_database(model: str, limit: int = 10):
    # Implement your database query here.
    return {
        "model": model,
        "limit": limit,
    }


query_tool = StructuredTool.from_function(
    coroutine=query_database,
    name="query_database",
    description="Query records from the database",
    args_schema=QueryInput,
)
```

This example defines an independent LangChain tool. It does not automatically inherit OrmAI's policies or authorization checks. Use OrmAI's registered tools when those controls are required.

## Context Management

OrmAI tools may require a `RunContext` containing the current principal, database session, and other request-specific information.

The LangGraph integration accepts a `get_context` callback. This makes it possible to provide the appropriate context whenever a tool is executed.

### Thread-Safe Context

Use Python's `ContextVar` to maintain request-specific context without sharing one user's context with another request.

```python
from contextvars import ContextVar

from ormai.core import Principal, RunContext


_current_context: ContextVar[RunContext] = ContextVar(
    "ormai_context"
)


def get_current_context() -> RunContext:
    return _current_context.get()
```

Create the toolkit with the context callback:

```python
from ormai.integrations.langgraph import create_ormai_toolkit

toolkit = create_ormai_toolkit(
    toolset,
    get_context=get_current_context,
)

tools = toolkit.get_tools()
```

When running the graph, set the context before invoking the agent and reset it afterward.

```python
async def run_agent(
    query: str,
    tenant_id: str,
    user_id: str,
    session,
):
    ctx = RunContext(
        principal=Principal(
            tenant_id=tenant_id,
            user_id=user_id,
        ),
        db=session,
    )

    token = _current_context.set(ctx)

    try:
        result = await agent.ainvoke({
            "messages": [HumanMessage(content=query)],
        })

        return result["messages"][-1].content

    finally:
        _current_context.reset(token)
```

The database session must be valid for the duration of the graph execution. Manage its lifecycle using your application's normal database session management.

## Multi-Agent Setup

Different agents can receive different sets of tools. This is useful when separating read-only database access from operations that modify records.

### Specialized Agents

Create a separate `ToolRegistry` for each agent.

```python
from ormai.tools.registry import ToolRegistry
from ormai.integrations.langgraph import create_ormai_toolkit

# Query agent - read-only access
query_toolset = ToolRegistry()

for name in ["describe_schema", "query", "get", "aggregate"]:
    tool = toolset.get(name)

    if tool:
        query_toolset.register(tool)

query_tools = create_ormai_toolkit(
    query_toolset,
    get_context=get_current_context,
).get_tools()

query_agent = create_agent(query_tools)


# Admin agent - write access
admin_toolset = ToolRegistry()

for name in ["query", "get", "create", "update", "delete"]:
    tool = toolset.get(name)

    if tool:
        admin_toolset.register(tool)

admin_tools = create_ormai_toolkit(
    admin_toolset,
    get_context=get_current_context,
).get_tools()

admin_agent = create_agent(admin_tools)
```

Here, `create_agent` represents your application's agent-construction function. It should bind the supplied tools to the appropriate language model and return a compiled agent.

The example assumes the named tools are registered in your toolset. Adjust the names to match the tools provided by your database integration.

### Routing Between Agents

A router can direct requests to the appropriate agent.

```python
def route_to_agent(state):
    if requires_write(state["messages"]):
        return "admin"

    return "query"
```

`requires_write()` is application-specific logic. It should determine whether a request requires a database modification.

Use this routing function in a LangGraph workflow after defining the corresponding router node and graph edges.

## Supervisor Pattern

For more complex applications, a supervisor can coordinate multiple specialized agents.

A typical arrangement includes:

- A data analyst agent for read-only queries and analysis.
- A data modifier agent for authorized database changes.
- A supervisor that delegates tasks to the appropriate agent.

Each agent should receive only the tools required for its responsibilities. The supervisor should coordinate the agents rather than bypassing their access restrictions.

## Streaming

LangGraph supports streaming graph execution and tool events.

```python
from langchain_core.messages import HumanMessage


async def stream_agent(query: str):
    async for event in agent.astream_events(
        {
            "messages": [
                HumanMessage(content=query)
            ],
        },
        version="v2",
    ):
        if event["event"] == "on_tool_end":
            yield {
                "type": "tool_result",
                "tool": event["name"],
                "data": event["data"]["output"],
            }

        elif event["event"] == "on_chat_model_stream":
            yield {
                "type": "token",
                "content": event["data"]["chunk"].content,
            }
```

For applications that use request-specific OrmAI context, invoke the streaming function while the appropriate context is set.

## Error Handling

The OrmAI integration executes tools through the OrmAI tool interface. Tool execution results are returned as serialized `ToolResult` objects.

Handle unsuccessful tool results in your application rather than assuming every tool call succeeds.

For example:

```python
result = await tool.ainvoke({
    "model": "Order",
})

if not result["success"]:
    error = result["error"]
    print(f"Tool execution failed: {error}")
else:
    data = result["data"]
    print(data)
```

You can also configure LangGraph's `ToolNode` error-handling behavior to determine how tool errors are returned to the agent.

## Memory and Persistence

LangGraph supports checkpointing to persist graph state between executions.

For example, you can use SQLite checkpointing:

```bash
pip install langgraph-checkpoint-sqlite
```

```python
from langgraph.checkpoint.sqlite import SqliteSaver

# Create a SQLite checkpointer
memory = SqliteSaver.from_conn_string(":memory:")

# Compile the graph with checkpointing
agent = workflow.compile(
    checkpointer=memory
)

# Use a thread ID to identify the conversation
config = {
    "configurable": {
        "thread_id": "user-session-123"
    }
}

result = await agent.ainvoke(
    {
        "messages": [
            HumanMessage(content="Show my orders")
        ],
    },
    config=config,
)
```

For persistent storage, use an appropriate SQLite database path instead of `:memory:` and manage the checkpointer's lifecycle according to the LangGraph documentation.

Checkpointing persists graph state. It does not replace OrmAI's authorization checks or database session management.

## Best Practices

1. **Limit tool access** - Give each agent only the tools it needs.
2. **Use read-only access by default** - Expose write operations only when required and authorized.
3. **Pass request-specific context** - Use the appropriate `RunContext` for every execution.
4. **Handle tool errors** - Check tool results and provide meaningful feedback to the agent.
5. **Manage database sessions** - Keep sessions valid throughout tool execution and close them appropriately.
6. **Test agent behavior** - Test tool permissions, error handling, and database access independently.

## Next Steps

- [FastAPI Integration](fastapi.md) - Build HTTP APIs for agents.
- [Custom Tools](../guides/custom-tools.md) - Build domain-specific tools.
- [Evaluation](../guides/evaluation.md) - Test agent behavior.