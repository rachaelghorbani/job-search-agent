import json
import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=job_search_test")
READER_DATABASE_URL = os.environ.get("READER_DATABASE_URL", "dbname=job_search_test user=agent_reader")
QUERY_TIMEOUT_MS = 5000
MAX_ROWS = 100
DEFINITIONS_PATH = Path(__file__).parent.parent / "data" / "definitions.md"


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


def read_definitions():
    return DEFINITIONS_PATH.read_text()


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


def write_one(query, params):
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            row = conn.execute(query, params).fetchone()
    except psycopg.Error as error:
        return json.dumps({"error": str(error)})
    if row is None:
        return json.dumps({"error": "No application with that id."})
    return json.dumps(row, default=str)


# The company and role for an id, or None if there's no such application.
def application_name(id):
    with connect() as conn:
        row = conn.execute("select company, role from applications where id = %s", (id,)).fetchone()
    return f"{row[0]}, {row[1]}" if row else None


def bad_date(value):
    if value is None:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return True
    return False


def add_application(company, role, status, next_step=None, next_step_due=None, company_summary=None, contact=None):
    if bad_date(next_step_due):
        return json.dumps({"error": "next_step_due must be a real date written as YYYY-MM-DD, like 2026-12-26."})
    return write_one(
        """
        insert into applications (company, role, status, applied_on, next_step, next_step_due, company_summary, contact)
        values (%s, %s, %s, case when %s = 'applied' then current_date end, %s, %s, %s, %s)
        returning *
        """,
        (company, role, status, status, next_step, next_step_due, company_summary, contact),
    )


def update_application(id, status=None, next_step=None, next_step_due=None, clear_next_step=False, company_summary=None, last_contact_on=None, contact=None):
    if bad_date(next_step_due) or bad_date(last_contact_on):
        return json.dumps({"error": "Dates must be real and written as YYYY-MM-DD, like 2026-12-26."})
    return write_one(
        """
        update applications
        set status = coalesce(%s, status),
            applied_on = case when %s = 'applied' then coalesce(applied_on, current_date) else applied_on end,
            next_step = case when %s then null else coalesce(%s, next_step) end,
            next_step_due = case when %s then null else coalesce(%s, next_step_due) end,
            company_summary = coalesce(%s, company_summary),
            last_contact_on = coalesce(%s, last_contact_on),
            contact = coalesce(%s, contact)
        where id = %s
        returning *
        """,
        (status, status, clear_next_step, next_step, clear_next_step, next_step_due, company_summary, last_contact_on, contact, id),
    )


def add_note(application_id, body):
    return write_one(
        "insert into notes (application_id, body) values (%s, %s) returning *",
        (application_id, body),
    )
