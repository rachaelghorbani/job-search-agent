import json
import os

import psycopg
from psycopg.rows import dict_row

from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=job_search_test")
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
        with connect() as conn:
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


def add_application(company, role, status, next_step=None, next_step_due=None):
    return write_one(
        """
        insert into applications (company, role, status, applied_on, next_step, next_step_due)
        values (%s, %s, %s, current_date, %s, %s)
        returning *
        """,
        (company, role, status, next_step, next_step_due),
    )


def update_application(id, status=None, next_step=None, next_step_due=None):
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