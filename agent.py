import shutil
import sys
import textwrap
import time
from datetime import date

import anthropic
from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import ANSI

from log import log
from tools.database import application_name
from tools.registry import TOOL_FUNCTIONS, TOOLS, WRITE_TOOLS

MODEL = "claude-haiku-5-5"
MAX_TOOL_ROUNDS = 10
MAX_LINE_WIDTH = 80
# These tools say which application they mean with an id.
ID_FIELDS = {"update_application": "id", "add_note": "application_id"}
SLOW_TOOLS = {"create_prep_doc", "find_jobs"}
GRAY, YELLOW, GREEN, BLUE = "90", "33", "1;32", "1;34"

SYSTEM_PROMPT = f"""You help me manage my job search. My applications are tracked in a Postgres database.
To answer questions about them, call describe_tables to learn the schema, then run_sql to query it.
If a query fails, read the error and fix the query. Be practical, honest and brief.
I read your answers in a terminal, so write plain text: no Markdown, no ** or #. Simple dashes for lists are fine.
Make every answer quick to scan. Start with the answer or what you did, in one sentence. Then give at most 4 short dashes, one idea each, with a blank line between groups.
Use short, plain sentences. Leave out database ids and tool names. Ask at most one question, on its own line at the end.
When a question uses a term like stale, overdue or due this week, call read_definitions first and follow it exactly.
When I tell you something happened, like I applied somewhere or got rejected, update the tracker to match.
Make only that change. If another change might help, like adding a note, suggest it instead of doing it.
Never say or hint that I have experience my resume doesn't show, even in advice about what to highlight.
Today is {date.today():%A, %B %d, %Y}."""

client = anthropic.Anthropic()


def color(text, code):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


# Wrap at spaces, so words aren't cut in half, and line up the rest of a list item under its text.
def wrap(text):
    width = min(MAX_LINE_WIDTH, shutil.get_terminal_size().columns)
    lines = []
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip(" -"))
        lines.append(textwrap.fill(line, width, subsequent_indent=" " * indent, break_long_words=False, break_on_hyphens=False))
    return "\n".join(lines)


def approved(block):
    print(color(f"\n✋ Claude wants to run {block.name}:", YELLOW))
    for key, value in block.input.items():
        # An id means nothing to me, so look up the name. It comes from the database, not from Claude.
        if key == ID_FIELDS.get(block.name):
            key, value = "for", application_name(value) or f"no application has id {value}"
        print(wrap(f"   {key}: {value}"))
    return input(color("Save this? (y/n) ", YELLOW)).strip().lower() == "y"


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
    log("question", text=messages[-1]["content"])
    for _ in range(MAX_TOOL_ROUNDS):
        started = time.monotonic()
        response = client.messages.create(
            model=MODEL,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
            cache_control={"type": "ephemeral"},
        )
        messages.append({"role": "assistant", "content": response.content})
        # Saved before the tools run, so a crash still shows which one it was about to use.
        log(
            "claude",
            text="".join(block.text for block in response.content if block.type == "text"),
            tools=[{"name": block.name, "input": block.input} for block in response.content if block.type == "tool_use"],
            stop_reason=response.stop_reason,
            seconds=round(time.monotonic() - started, 1),
            tokens=response.usage.to_dict(),
        )

        if response.stop_reason == "refusal":
            print("Claude: I can't help with that one.")
            return

        for block in response.content:
            if block.type == "text":
                print(f"\n{color('Claude:', BLUE)}\n{wrap(block.text)}\n")

        if response.stop_reason != "tool_use":
            return

        results = []
        for block in response.content:
            if block.type == "tool_use":
                wait = " (this takes a minute or two)" if block.name in SLOW_TOOLS else ""
                print(color(f"🔧 {block.name}{wait}", GRAY))
                started = time.monotonic()
                result = run_tool(block)
                results.append(result)
                # For a change, the seconds include waiting for my y or n.
                log("tool", name=block.name, result=result["content"], failed="is_error" in result, seconds=round(time.monotonic() - started, 1))
        messages.append({"role": "user", "content": results})

    log("stopped", reason="too many tool calls")
    print("Stopped: too many tool calls in one turn.")


def main():
    # input() would send each line of a pasted message separately. PromptSession keeps a paste together.
    ask = PromptSession().prompt if sys.stdin.isatty() else input
    prompt = ANSI(color("You: ", GREEN)) if sys.stdin.isatty() else "You: "
    messages = []
    while True:
        try:
            text = ask(prompt)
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
