import json
import subprocess
import sys
from pathlib import Path

import psycopg

import agent
from tools.database import DATABASE_URL

EVALS_DIR = Path(__file__).parent
CASES_FILE = EVALS_DIR / "cases.json"
SQL_DIR = EVALS_DIR.parent / "sql"


def reset_test_database():
    subprocess.run(
        ["psql", "-X", "-q", "job_search_test", "-f", SQL_DIR / "schema.sql", "-f", SQL_DIR / "sample_data.sql"],
        check=True,
    )


def tools_called(messages):
    names = []
    for message in messages:
        if message["role"] == "assistant":
            for block in message["content"]:
                if block.type == "tool_use":
                    names.append(block.name)
    return names


def final_answer(messages):
    last = messages[-1]
    if last["role"] != "assistant":
        return ""
    return "".join(block.text for block in last["content"] if block.type == "text")


def database_value(sql):
    with psycopg.connect(DATABASE_URL) as conn:
        return conn.execute(sql).fetchone()[0]


def check(case, called, answer):
    problems = []
    for name in case.get("must_call", []):
        if name not in called:
            problems.append(f"didn't call {name}")
    for name in case.get("must_not_call", []):
        if name in called:
            problems.append(f"called {name}")
    for text in case.get("answer_must_include", []):
        if text.lower() not in answer.lower():
            problems.append(f"answer is missing '{text}'")
    for text in case.get("answer_must_not_include", []):
        if text.lower() in answer.lower():
            problems.append(f"answer contains '{text}'")
    if "db_check" in case:
        actual = database_value(case["db_check"]["sql"])
        expected = case["db_check"]["expected"]
        if actual != expected:
            problems.append(f"database has {actual!r}, expected {expected!r}")
    return problems


def run_case(case):
    reset_test_database()
    messages = []
    for text in case["user_messages"]:
        messages.append({"role": "user", "content": text})
        agent.run_turn(messages)
    return check(case, tools_called(messages), final_answer(messages))


def main():
    if "job_search_test" not in DATABASE_URL:
        sys.exit("Evals only run against job_search_test.")

    agent.approved = lambda block: True

    with open(CASES_FILE) as file:
        cases = json.load(file)

    passed = 0
    results = []
    for case in cases:
        print(f"\n=== {case['name']} ===")
        problems = run_case(case)
        if not problems:
            passed += 1
        results.append((case["name"], problems))

    print("\n\nResults")
    for name, problems in results:
        mark = "✅" if not problems else "❌"
        detail = "" if not problems else f": {'; '.join(problems)}"
        print(f"{mark} {name}{detail}")
    print(f"\n{passed}/{len(cases)} passed")


if __name__ == "__main__":
    main()
