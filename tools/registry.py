from tools.company import look_up_company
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
from tools.prep import create_prep_doc
from tools.stories import save_story, start_interview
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
        "name": "look_up_company",
        "description": "Search the web for what a company does, and get one sentence for company_summary. Call this before add_application, unless the posting or I already say what the company does. Also use it when I ask you to fill in a missing company summary, then save it with update_application. Takes a few seconds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "hint": {"type": "string", "description": "Something public that helps find the right company, like its website, industry or the job title. Never anything about me."},
            },
            "required": ["company"],
        },
    },
    {
        "name": "add_application",
        "description": "Add a new job application to the tracker. Sets applied_on to today only if the status is applied. Returns the saved row, including its new id.",
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "role": {"type": "string", "description": "The job title."},
                "status": {"type": "string", "enum": ["saved", "applied", "recruiter screen", "interviewing", "rejected", "offer"]},
                "next_step": {"type": "string", "description": "What I need to do next, like 'Follow up with recruiter'."},
                "next_step_due": {"type": "string", "description": "When the next step is due, as YYYY-MM-DD."},
                "company_summary": {"type": "string", "description": "One plain sentence on what the company does, from the posting, what I told you, or look_up_company. Never write it from memory. Leave it out if none of them says."},
                "contact": {"type": "string", "description": "Who I'm in touch with there, like 'Sam Lee, recruiter'."},
            },
            "required": ["company", "role", "status"],
        },
    },
    {
        "name": "update_application",
        "description": "Change the status, next step, next step due date, last contact date, contact, or company summary of an existing application. Only the fields you pass are changed, except that applied_on is filled in with today if it's empty when the status becomes applied. Find the application's id with run_sql first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "The application's id."},
                "status": {"type": "string", "enum": ["saved", "applied", "recruiter screen", "interviewing", "rejected", "offer"]},
                "next_step": {"type": "string"},
                "next_step_due": {"type": "string", "description": "As YYYY-MM-DD."},
                "clear_next_step": {"type": "boolean", "description": "Set to true to remove the next step and its due date, when it's no longer needed."},
                "last_contact_on": {"type": "string", "description": "The last day the company and I were in touch, as YYYY-MM-DD. Set it when I say we talked, met or emailed. It's the day it happened, not today, unless it was today."},
                "company_summary": {"type": "string", "description": "One plain sentence on what the company does, from the posting, what I told you, or look_up_company. Never write it from memory. Leave it out if none of them says."},
                "contact": {"type": "string", "description": "Who I'm in touch with there, like 'Sam Lee, recruiter'. This replaces the saved contact, so include anyone already there."},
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
        "description": "Compare a job with my resume and return a verdict (strong, possible or weak fit), my strengths, gaps, and what to highlight. Works on a saved posting, or on text I pasted, like a recruiter's message or a job description. Use this for any question about how well I fit a job, even if the text gives few details. Pass exactly one of the two inputs. Start your answer with its verdict and don't soften it. Pass its points on as written: don't combine them or add details about my experience.",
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
        "name": "create_prep_doc",
        "description": "Research a company on the web and save a prep document for an interview or recruiter call: the company, my intro, what the call will cover, examples from my work, and questions to ask. Takes a minute or two. Use this when I ask to prep, or say I have a call coming up and need to get ready. First check list_postings for the company's posting, and use run_sql to find the application and its notes. If the company isn't in the tracker, call add_application before this tool, with status recruiter screen for a recruiter call or interviewing for an interview. If I decline that, still make the document. If there's no posting, still make the document, and tell me a posting would make it better. Afterward, start by telling me exactly where the file is, like data/prep/acme-2026-01-05.md, then the 2 or 3 most important points, without adding claims of your own, then ask me the question from its last section.",
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "posting_filename": {"type": "string", "description": "A name from list_postings, if the posting is saved."},
                "pasted_text": {"type": "string", "description": "The job description or recruiter's message I pasted, word for word, if there is one."},
                "what_i_know": {"type": "string", "description": "What I told you about the call or the recruiter, and any notes in the tracker about this application."},
            },
            "required": ["company"],
        },
    },
    {
        "name": "start_interview",
        "description": "Get the guide for interviewing me about my past work, with what's already known about me. Use this when I ask you to interview me or get to know me, then follow the guide.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_story",
        "description": "Save a detail or story about me that isn't on my resume, so prep documents can use it. Use this when I tell you about something I did at work, like how a project went or what the result was, or what I enjoy or want in a job. Keep my own words and numbers. Don't add, improve or guess anything.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "A short title that names the project."},
                "story": {"type": "string", "description": "What I told you, in my words."},
            },
            "required": ["title", "story"],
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
    "look_up_company": look_up_company,
    "add_application": add_application,
    "update_application": update_application,
    "add_note": add_note,
    "list_postings": list_postings,
    "read_posting": read_posting,
    "read_resume": read_resume,
    "analyze_fit": analyze_fit,
    "draft_message": draft_message,
    "create_prep_doc": create_prep_doc,
    "save_story": save_story,
    "start_interview": start_interview,
    "save_posting": save_posting,
    "find_jobs": find_jobs,
}

WRITE_TOOLS = {"add_application", "update_application", "add_note", "save_story"}
