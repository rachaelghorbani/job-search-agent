import json
import os
import ipaddress
import re
import socket
import psycopg
import httpx
from psycopg.rows import dict_row
from pathlib import Path
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=job_search_test")
READER_DATABASE_URL = os.environ.get("READER_DATABASE_URL", "dbname=job_search_test user=agent_reader")
QUERY_TIMEOUT_MS = 5000
MAX_ROWS = 100


def connect():
    return psycopg.connect(DATABASE_URL)


def describe_tables():
    with connect() as conn:
        rows = conn.execute(
            """
            select table_name, column_name, data_type
            from information_schema.columns
            where table_schema = 'public'
            order by table_name, ordinal_position
            """
        ).fetchall()
    lines = [f"{table}.{column}: {data_type}" for table, column, data_type in rows]
    return "\n".join(lines)


def run_sql(query):
    try:
        with psycopg.connect(READER_DATABASE_URL, options=f"-c statement_timeout={QUERY_TIMEOUT_MS}") as conn:
            conn.read_only = True
            cursor = conn.execute(query)
            if cursor.description is None:
                return json.dumps({"error": "Only select queries are allowed."})
            columns = [col.name for col in cursor.description]
            rows = cursor.fetchmany(MAX_ROWS + 1)
    except psycopg.Error as error:
        return json.dumps({"error": str(error)})

    truncated = len(rows) > MAX_ROWS
    result = {
        "rows": [dict(zip(columns, row)) for row in rows[:MAX_ROWS]],
        "truncated": truncated,
    }
    return json.dumps(result, default=str)

DEFINITIONS_PATH = Path(__file__).parent / "definitions.md"

def read_definitions():
    return DEFINITIONS_PATH.read_text()

def write_one(query, params):
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            row = conn.execute(query, params).fetchone()
    except psycopg.Error as error:
        return json.dumps({"error": str(error)})
    if row is None:
        return json.dumps({"error": "No application with that id."})
    return json.dumps(row, default=str)

def bad_date(value):
    if value is None:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return True
    return False


def add_application(company, role, status, next_step=None, next_step_due=None):
    if bad_date(next_step_due):
        return json.dumps({"error": "next_step_due must be a real date written as YYYY-MM-DD, like 2026-12-26."})
    return write_one(
        """
        insert into applications (company, role, status, applied_on, next_step, next_step_due)
        values (%s, %s, %s, current_date, %s, %s)
        returning *
        """,
        (company, role, status, next_step, next_step_due),
    )


def update_application(id, status=None, next_step=None, next_step_due=None):
    if bad_date(next_step_due):
        return json.dumps({"error": "next_step_due must be a real date written as YYYY-MM-DD, like 2026-12-26."})
    return write_one(
        """
        update applications
        set status = coalesce(%s, status),
            next_step = coalesce(%s, next_step),
            next_step_due = coalesce(%s, next_step_due)
        where id = %s
        returning *
        """,
        (status, next_step, next_step_due, id),
    )

def add_note(application_id, body):
    return write_one(
        "insert into notes (application_id, body) values (%s, %s) returning *",
        (application_id, body),
    )

PROJECT_DIR = Path(__file__).parent
POSTINGS_DIR = PROJECT_DIR / "postings"
RESUME_PATH = PROJECT_DIR / "resume.md"


def posting_path(filename):
    path = (POSTINGS_DIR / filename).resolve()
    if path.parent != POSTINGS_DIR.resolve() or not path.is_file():
        return None
    return path


def list_postings():
    return json.dumps(sorted(path.name for path in POSTINGS_DIR.glob("*.md")))


def read_posting(filename):
    path = posting_path(filename)
    if path is None:
        return json.dumps({"error": f"No posting named {filename}. Call list_postings to see the names."})
    return path.read_text()


def read_resume():
    return RESUME_PATH.read_text()

MIN_POSTING_CHARS = 500


def is_public_https_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    try:
        address = ipaddress.ip_address(socket.gethostbyname(parsed.hostname))
    except (socket.gaierror, ValueError):
        return False
    return address.is_global


def fetch_ashby_posting(url):
    _, org, job_id = urlparse(url).path.split("/")[:3]
    board = httpx.get(f"https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=true", timeout=20).json()
    for job in board["jobs"]:
        if job["id"] == job_id:
            pay = (job.get("compensation") or {}).get("compensationTierSummary") or "Not listed"
            return f"# {job['title']}\n\nLocation: {job['location']}\nPay: {pay}\n\n{job['descriptionPlain']}"
    return ""


MAX_REDIRECTS = 5


def fetch_page_text(url):
    for _ in range(MAX_REDIRECTS):
        response = httpx.get(url, timeout=20)
        if not response.is_redirect:
            break
        url = str(response.next_request.url)
        if not is_public_https_url(url):
            raise ValueError("The link redirected to a private address.")
    else:
        raise ValueError("Too many redirects.")
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    return "\n".join(line for line in lines if line)


def save_posting(url, name):
    if not re.fullmatch(r"[a-z0-9-]+", name):
        return json.dumps({"error": "name must be lowercase letters, numbers and dashes, like acme-robotics."})
    if not is_public_https_url(url):
        return json.dumps({"error": "Only public https links can be fetched."})
    try:
        if urlparse(url).hostname == "jobs.ashbyhq.com":
            text = fetch_ashby_posting(url)
        else:
            text = fetch_page_text(url)
    except (httpx.HTTPError, ValueError, KeyError) as error:
        return json.dumps({"error": f"Couldn't fetch the page: {error}"})
    if len(text) < MIN_POSTING_CHARS:
        return json.dumps({"error": "The page had almost no text. It probably needs JavaScript. Ask me to paste the posting instead."})

    filename = f"{name}.md"
    (POSTINGS_DIR / filename).write_text(f"Source: {url}\n\n{text}\n")
    return json.dumps({"saved": filename, "characters": len(text)})