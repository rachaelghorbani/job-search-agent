import json
import anthropic
from datetime import date

from tools import add_application, add_note, describe_tables, list_postings, read_definitions, read_posting, read_resume, run_sql, update_application, save_posting

from fit_analyzer import analyze_fit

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
    {
        "name": "add_application",
        "description": "Add a new job application to the tracker. Sets applied_on to today. Returns the saved row, including its new id.",
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "role": {"type": "string", "description": "The job title."},
                "status": {"type": "string", "enum": ["saved", "applied", "recruiter screen", "interviewing", "rejected", "offer"]},
                "next_step": {"type": "string", "description": "What I need to do next, like 'Follow up with recruiter'."},
                "next_step_due": {"type": "string", "description": "When the next step is due, as YYYY-MM-DD."},
            },
            "required": ["company", "role", "status"],
        },
    },
    {
        "name": "update_application",
        "description": "Change the status, next step, or next step due date of an existing application. Only the fields you pass are changed. Find the application's id with run_sql first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "The application's id."},
                "status": {"type": "string", "enum": ["saved", "applied", "recruiter screen", "interviewing", "rejected", "offer"]},
                "next_step": {"type": "string"},
                "next_step_due": {"type": "string", "description": "As YYYY-MM-DD."},
            },
            "required": ["id"],
        },
    },
    {
        "name": "add_note",
        "description": "Save a note about an application, like something a recruiter said. Find the application's id with run_sql first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "application_id": {"type": "integer"},
                "body": {"type": "string", "description": "The note text."},
            },
            "required": ["application_id", "body"],
        },
    },
    {
        "name": "list_postings",
        "description": "List the file names of saved job postings.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "read_posting",
        "description": "Read the full text of one saved job posting. Call list_postings first if you don't know the file name.",
        "input_schema": {
            "type": "object",
            "properties": {"filename": {"type": "string", "description": "A name from list_postings, like lumen-labs.md"}},
            "required": ["filename"],
        },
    },
    {
        "name": "read_resume",
        "description": "Read my full resume. Use it when drafting something that needs my experience, like a cover letter.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "analyze_fit",
        "description": "Compare one saved posting with my resume and return my strengths, gaps, and what to highlight. Use this for any question about how well I fit a job.",
        "input_schema": {
            "type": "object",
            "properties": {"posting_filename": {"type": "string", "description": "A name from list_postings."}},
            "required": ["posting_filename"],
        },
    },
    {
        "name": "save_posting",
        "description": "Download a job posting from a link and save it, so analyze_fit and read_posting can use it. Use this whenever I share a job posting link.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The posting's https link."},
                "name": {"type": "string", "description": "A short file name: lowercase letters, numbers and dashes, like acme-robotics."},
            },
            "required": ["url", "name"],
        },
    },
]

TOOL_FUNCTIONS = {
    "describe_tables": describe_tables,
    "run_sql": run_sql,
    "read_definitions": read_definitions,
    "add_application": add_application,
    "update_application": update_application,
    "add_note": add_note,
    "list_postings": list_postings,
    "read_posting": read_posting,
    "read_resume": read_resume,
    "analyze_fit": analyze_fit,
    "save_posting": save_posting,
}

client = anthropic.Anthropic()

WRITE_TOOLS = {"add_application", "update_application", "add_note"}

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
    messages = []
    while True:
        text = input("You: ")
        if text == "quit":
            break
        if not text.strip():
            continue
        messages.append({"role": "user", "content": text})
        run_turn(messages)


if __name__ == "__main__":
    main()