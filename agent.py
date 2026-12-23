import json
import sys
from datetime import date

import anthropic
from prompt_toolkit import PromptSession

from tools.registry import TOOL_FUNCTIONS, TOOLS, WRITE_TOOLS

MODEL = "claude-haiku-5-5"
MAX_TOOL_ROUNDS = 10

SYSTEM_PROMPT = f"""You help me manage my job search. My applications are tracked in a Postgres database.
To answer questions about them, call describe_tables to learn the schema, then run_sql to query it.
If a query fails, read the error and fix the query. Be practical, honest and brief.
I read your answers in a terminal, so write plain text: no Markdown, no ** or #. Simple dashes for lists are fine.
When a question uses a term like stale, overdue or due this week, call read_definitions first and follow it exactly.
When I tell you something happened, like I applied somewhere or got rejected, update the tracker to match.
Make only that change. If another change might help, like adding a note, suggest it instead of doing it.
Never say or hint that I have experience my resume doesn't show, even in advice about what to highlight.
Today is {date.today():%A, %B %d, %Y}."""

client = anthropic.Anthropic()


def approved(block):
    print(f"  ✋ Claude wants to run {block.name}:")
    for key, value in block.input.items():
        print(f"     {key}: {value}")
    return input("  Save this? (y/n) ").strip().lower() == "y"


def run_tool(block):
    func = TOOL_FUNCTIONS.get(block.name)
    if func is None:
        return {"type": "tool_result", "tool_use_id": block.id, "content": f"Unknown tool: {block.name}", "is_error": True}
    if block.name in WRITE_TOOLS and not approved(block):
        return {"type": "tool_result", "tool_use_id": block.id, "content": "I declined this change. Don't retry it. Ask me what I want instead.", "is_error": True}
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

        if response.stop_reason == "refusal":
            print("Claude: I can't help with that one.")
            return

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
    # input() would send each line of a pasted message separately. PromptSession keeps a paste together.
    ask = PromptSession().prompt if sys.stdin.isatty() else input
    messages = []
    while True:
        try:
            text = ask("You: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().lower() in ("quit", "exit"):
            break
        if not text.strip():
            continue
        messages.append({"role": "user", "content": text})
        run_turn(messages)


if __name__ == "__main__":
    main()
