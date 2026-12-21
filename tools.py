import json
import os

import psycopg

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