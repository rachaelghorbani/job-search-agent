import json
import anthropic
from datetime import date

from tools import describe_tables, read_definitions, run_sql

MODEL = "claude-haiku-5-5"
MAX_TOOL_ROUNDS = 10

SYSTEM_PROMPT = f"""You help me manage my job search. My applications are tracked in a Postgres database.
To answer questions about them, call describe_tables to learn the schema, then run_sql to query it.
If a query fails, read the error and fix the query. Be practical, honest and brief.
When a question uses a term like stale, overdue or due this week, call read_definitions first and follow it exactly.
Today is {date.today():%A, %B %d, %Y}."""

TOOLS = [
    {
        "name": "describe_tables",
        "description": "List every table and column in the job search database, with column types. Call this before writing SQL.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "run_sql",
        "description": "Run one read-only Postgres select query on the job search database. Returns the rows as JSON, at most 100; truncated is true if there were more. If the query is invalid, returns the database error.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "One Postgres select statement."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_definitions",
        "description": "Read the exact definitions of job search terms like active, stale, overdue and due this week. Call this before answering any question that uses one of those words.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

TOOL_FUNCTIONS = {
    "describe_tables": describe_tables,
    "run_sql": run_sql,
    "read_definitions": read_definitions,
}

client = anthropic.Anthropic()


def run_tool(block):
    func = TOOL_FUNCTIONS.get(block.name)
    if func is None:
        return {"type": "tool_result", "tool_use_id": block.id, "content": f"Unknown tool: {block.name}", "is_error": True}
    try:
        result = func(**block.input)
    except Exception as error:
        return {"type": "tool_result", "tool_use_id": block.id, "content": f"Tool failed: {error}", "is_error": True}
    return {"type": "tool_result", "tool_use_id": block.id, "content": result}


def run_turn(messages):
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.messages.create(
            model=MODEL,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
            cache_control={"type": "ephemeral"},
        )
        messages.append({"role": "assistant", "content": response.content})

        for block in response.content:
            if block.type == "text":
                print("Claude:", block.text)

        if response.stop_reason != "tool_use":
            return

        results = []
        for block in response.content:
            if block.type == "tool_use":
                print(f"  🔧 {block.name}({json.dumps(block.input)})")
                results.append(run_tool(block))
        messages.append({"role": "user", "content": results})

    print("Stopped: too many tool calls in one turn.")


def main():
    messages = []
    while True:
        text = input("You: ")
        if text == "quit":
            break
        messages.append({"role": "user", "content": text})
        run_turn(messages)


if __name__ == "__main__":
    main()