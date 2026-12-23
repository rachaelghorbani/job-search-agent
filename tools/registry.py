from tools.database import (
    add_application,
    add_note,
    describe_tables,
    read_definitions,
    run_sql,
    update_application,
)
from tools.fit_analyzer import analyze_fit
from tools.job_finder import find_jobs
from tools.postings import list_postings, read_posting, read_resume, save_posting
from tools.writer import draft_message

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
        "description": "Add a new job application to the tracker. Sets applied_on to today, unless the status is saved. Returns the saved row, including its new id.",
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
        "description": "Change the status, next step, or next step due date of an existing application. Only the fields you pass are changed, except that applied_on is filled in with today if it's empty when the status becomes applied. Find the application's id with run_sql first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "The application's id."},
                "status": {"type": "string", "enum": ["saved", "applied", "recruiter screen", "interviewing", "rejected", "offer"]},
                "next_step": {"type": "string"},
                "next_step_due": {"type": "string", "description": "As YYYY-MM-DD."},
                "clear_next_step": {"type": "boolean", "description": "Set to true to remove the next step and its due date, when it's no longer needed."},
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
        "description": "Read my full resume. Use it to answer a question about my experience. To write something for me, use draft_message instead.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "analyze_fit",
        "description": "Compare a job with my resume and return my strengths, gaps, and what to highlight. Works on a saved posting, or on text I pasted, like a recruiter's message or a job description. Use this for any question about how well I fit a job, even if the text gives few details. Pass exactly one of the two inputs. Pass its points on as written: don't combine them or add details about my experience.",
        "input_schema": {
            "type": "object",
            "properties": {
                "posting_filename": {"type": "string", "description": "A name from list_postings."},
                "pasted_text": {"type": "string", "description": "The recruiter's message or job description, copied word for word from what I pasted."},
            },
        },
    },
    {
        "name": "draft_message",
        "description": "Write something for me to send, like an intro, a reply to a recruiter or a cover letter. It reads my resume itself. Use this every time I ask you to write or draft a message about me or a job. Show me the draft word for word, with anything it says it left out. Don't rewrite it or add claims. It only writes: I send messages myself.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request": {"type": "string", "description": "What I asked for, in my own words, including length and tone."},
                "posting_filename": {"type": "string", "description": "A name from list_postings, if the message is about a saved posting."},
                "pasted_text": {"type": "string", "description": "The recruiter's message or job description I pasted, word for word, if there is one."},
            },
            "required": ["request"],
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
    {
        "name": "find_jobs",
        "description": "Find new job openings that fit my resume and preferences, from the latest monthly 'Who is hiring?' thread on Hacker News. Returns up to 5 picks, best first, each with why it fits, the biggest concern, a contact if the post gives one, links, and whether the job page is still open. Closed jobs are left out and listed separately. Takes about a minute. Use this when I ask you to find me jobs. Show every pick with its concern, contact, job_url if there is one, post_url, job_link status, and the find_recruiter and find_manager links, which are LinkedIn searches for me to click. Never say who those searches will find. Don't add anything to the tracker unless I ask.",
        "input_schema": {"type": "object", "properties": {}},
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
    "draft_message": draft_message,
    "save_posting": save_posting,
    "find_jobs": find_jobs,
}

WRITE_TOOLS = {"add_application", "update_application", "add_note"}
